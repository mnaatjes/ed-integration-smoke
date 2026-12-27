"""Gate 1: System discovery status via SystemLookupPort."""

from __future__ import annotations

from exobio_scout.ports import SystemDiscoveryInfo, SystemLookupPort


def run_gate1(system_name: str, lookup: SystemLookupPort) -> SystemDiscoveryInfo:
    """Resolve whether a system is known in external catalogs."""
    return lookup.lookup_system(system_name)
