"""Port interfaces for exobio_scout."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class SystemDiscoveryInfo:
    system_name: str
    is_known: bool
    primary_star_type: str | None
    known_body_count: int
    source: str = "unknown"


class SystemLookupPort(Protocol):
    """Driven port for resolving system discovery and body count."""

    provider_name: str

    def lookup_system(self, system_name: str) -> SystemDiscoveryInfo: ...
