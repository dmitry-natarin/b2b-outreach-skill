"""Conflict-preserving value merge helpers."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class ProvenancedValue:
    value: str
    source_id: str


@dataclass(frozen=True)
class MergeResult:
    value: str | None
    status: str
    source_ids: tuple[str, ...]


def merge_values(values: list[ProvenancedValue], normalizer: Callable[[str], str]) -> MergeResult:
    """Merge equal values and surface divergent values as a conflict."""
    meaningful = [item for item in values if normalizer(item.value)]
    source_ids = tuple(item.source_id for item in meaningful)
    if not meaningful:
        return MergeResult(None, "NOT_VERIFIED", source_ids)
    normalized_values = {normalizer(item.value) for item in meaningful}
    if len(normalized_values) == 1:
        return MergeResult(meaningful[0].value, "CONFIRMED", source_ids)
    return MergeResult(None, "CONFLICT", source_ids)
