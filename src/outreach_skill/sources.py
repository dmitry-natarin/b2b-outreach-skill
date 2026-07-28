"""Safe source-adapter contracts, waterfall execution, caching, and quotas."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import json
from typing import Callable, Protocol

from .capabilities import CapabilitySnapshot


class SourceStatus(str, Enum):
    SUCCESS = "SUCCESS"
    EMPTY = "EMPTY"
    UNAVAILABLE = "UNAVAILABLE"
    AUTH_REQUIRED = "AUTH_REQUIRED"
    FORBIDDEN = "FORBIDDEN"
    NOT_FOUND = "NOT_FOUND"
    RATE_LIMITED = "RATE_LIMITED"
    TIMEOUT = "TIMEOUT"
    QUOTA_EXHAUSTED = "QUOTA_EXHAUSTED"
    INVALID_RESPONSE = "INVALID_RESPONSE"


RETRYABLE_STATUSES = {SourceStatus.UNAVAILABLE, SourceStatus.RATE_LIMITED, SourceStatus.TIMEOUT}


@dataclass(frozen=True)
class SourceDocument:
    locator: str
    excerpt: str
    values: dict[str, object] = field(default_factory=dict)
    published_at: str | None = None


@dataclass(frozen=True)
class AdapterReply:
    status: SourceStatus
    documents: tuple[SourceDocument, ...] = ()
    diagnostic: str = ""


@dataclass(frozen=True)
class SourceRegistration:
    id: str
    capability: str
    enabled: bool = True
    auth_mode: str = "none"
    priority: int = 100
    cost_per_call: float = 0.0
    max_calls: int | None = None
    reliability: float = 0.5
    fallback_ids: tuple[str, ...] = ()
    cache_ttl_seconds: int = 3600


class SourceAdapter(Protocol):
    id: str

    def capabilities(self) -> set[str]: ...

    def healthcheck(self) -> AdapterReply: ...

    def search(self, query: str, context: dict[str, object]) -> AdapterReply: ...

    def fetch(self, locator: str, context: dict[str, object]) -> AdapterReply: ...


class SourceRegistry:
    """Registry that exposes only enabled adapters with real host capabilities."""

    def __init__(self, snapshot: CapabilitySnapshot) -> None:
        self.snapshot = snapshot
        self._entries: dict[str, SourceRegistration] = {}
        self._adapters: dict[str, SourceAdapter] = {}

    def register(self, entry: SourceRegistration, adapter: SourceAdapter) -> None:
        if entry.id != adapter.id:
            raise ValueError("Source registration id must match adapter id.")
        if entry.capability not in adapter.capabilities():
            raise ValueError("Adapter does not declare its registered capability.")
        self._entries[entry.id] = entry
        self._adapters[entry.id] = adapter

    def available(self, capability: str) -> list[tuple[SourceRegistration, SourceAdapter]]:
        available = [
            (entry, self._adapters[entry.id])
            for entry in self._entries.values()
            if entry.enabled and entry.capability == capability and self.snapshot.supports(capability)
        ]
        return sorted(available, key=lambda pair: (pair[0].priority, pair[0].id))

    def describe(self) -> list[dict[str, object]]:
        return [
            {
                "id": entry.id, "capability": entry.capability, "enabled": entry.enabled,
                "available": entry.enabled and self.snapshot.supports(entry.capability),
                "auth_mode": entry.auth_mode, "priority": entry.priority,
                "cost_per_call": entry.cost_per_call, "max_calls": entry.max_calls,
                "reliability": entry.reliability, "fallback_ids": list(entry.fallback_ids),
            }
            for entry in sorted(self._entries.values(), key=lambda item: (item.priority, item.id))
        ]


class SourceRunner:
    """Bounded, cache-aware execution. It never turns a failed lookup into a fact."""

    def __init__(self, registry: SourceRegistry, *, max_attempts: int = 2, max_total_cost: float | None = None,
                 sleeper: Callable[[float], None] | None = None) -> None:
        self.registry = registry
        self.max_attempts = max(1, max_attempts)
        self.max_total_cost = max_total_cost
        self.sleeper = sleeper or (lambda _: None)
        self._cache: dict[tuple[str, str, str, str], AdapterReply] = {}
        self._calls: dict[str, int] = {}
        self._spent = 0.0

    def search_waterfall(self, capability: str, query: str, context: dict[str, object] | None = None) -> tuple[AdapterReply, str | None]:
        context = context or {}
        last = AdapterReply(SourceStatus.UNAVAILABLE, diagnostic=f"No available {capability} source.")
        for entry, adapter in self.registry.available(capability):
            reply = self._call(entry, adapter, "search", query, context)
            if reply.status == SourceStatus.SUCCESS and reply.documents:
                return reply, entry.id
            last = reply
        return last, None

    def _call(self, entry: SourceRegistration, adapter: SourceAdapter, operation: str, value: str, context: dict[str, object]) -> AdapterReply:
        context_key = json.dumps(context, ensure_ascii=False, sort_keys=True, default=str, separators=(",", ":"))
        key = (entry.id, operation, value, context_key)
        if key in self._cache:
            return self._cache[key]
        if entry.max_calls is not None and self._calls.get(entry.id, 0) >= entry.max_calls:
            return AdapterReply(SourceStatus.QUOTA_EXHAUSTED, diagnostic="Configured source quota reached.")
        if self.max_total_cost is not None and self._spent + entry.cost_per_call > self.max_total_cost:
            return AdapterReply(SourceStatus.QUOTA_EXHAUSTED, diagnostic="Configured source cost limit reached.")
        reply = AdapterReply(SourceStatus.UNAVAILABLE, diagnostic="Adapter call was not attempted.")
        for attempt in range(self.max_attempts):
            if entry.max_calls is not None and self._calls.get(entry.id, 0) >= entry.max_calls:
                return AdapterReply(SourceStatus.QUOTA_EXHAUSTED, diagnostic="Configured source quota reached.")
            if self.max_total_cost is not None and self._spent + entry.cost_per_call > self.max_total_cost:
                return AdapterReply(SourceStatus.QUOTA_EXHAUSTED, diagnostic="Configured source cost limit reached.")
            self._calls[entry.id] = self._calls.get(entry.id, 0) + 1
            self._spent += entry.cost_per_call
            reply = adapter.search(value, context) if operation == "search" else adapter.fetch(value, context)
            if reply.status not in RETRYABLE_STATUSES or attempt + 1 >= self.max_attempts:
                break
            self.sleeper(float(2 ** attempt))
        if reply.status in {SourceStatus.SUCCESS, SourceStatus.EMPTY, SourceStatus.NOT_FOUND}:
            self._cache[key] = reply
        return reply


class MockAdapter:
    """Fixture-only adapter; injected documents must be explicit and synthetic in tests."""

    def __init__(self, adapter_id: str, capability: str, replies: dict[str, AdapterReply] | None = None) -> None:
        self.id = adapter_id
        self.capability = capability
        self.replies = replies or {}
        self.calls = 0

    def capabilities(self) -> set[str]:
        return {self.capability}

    def healthcheck(self) -> AdapterReply:
        return AdapterReply(SourceStatus.SUCCESS)

    def search(self, query: str, context: dict[str, object]) -> AdapterReply:
        self.calls += 1
        return self.replies.get(query, self.replies.get("*", AdapterReply(SourceStatus.EMPTY)))

    def fetch(self, locator: str, context: dict[str, object]) -> AdapterReply:
        self.calls += 1
        return self.replies.get(locator, AdapterReply(SourceStatus.NOT_FOUND))
