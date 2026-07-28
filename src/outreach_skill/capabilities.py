"""Runtime capability detection without assuming unavailable host tools."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass


KNOWN_CAPABILITIES = ("provided_file", "manual", "web_search", "connector", "mcp", "external_api")


@dataclass(frozen=True)
class CapabilitySnapshot:
    """A conservative record of capabilities made available to this runtime."""

    python_version: str
    capabilities: dict[str, bool]

    def supports(self, capability: str) -> bool:
        return self.capabilities.get(capability, False)

    def as_dict(self) -> dict[str, object]:
        return {"python_version": self.python_version, "capabilities": dict(self.capabilities)}


def detect_capabilities(environment: dict[str, str] | None = None) -> CapabilitySnapshot:
    """Detect only explicitly supplied host bridges; never infer remote access."""
    values = environment if environment is not None else os.environ
    capabilities = {"provided_file": True, "manual": True}
    for name in ("web_search", "connector", "mcp", "external_api"):
        capabilities[name] = values.get(f"OUTREACH_CAP_{name.upper()}", "").casefold() == "enabled"
    return CapabilitySnapshot(f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}", capabilities)
