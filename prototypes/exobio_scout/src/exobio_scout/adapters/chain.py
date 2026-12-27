"""Fallback chain adapter composing multiple SystemLookupPort providers."""

from __future__ import annotations

from exobio_scout.ports import SystemDiscoveryInfo, SystemLookupPort


class FallbackChainLookupAdapter:
    """Queries providers in order, returning the first known/populated match."""

    provider_name = "chain"

    def __init__(self, providers: list[SystemLookupPort]) -> None:
        self.providers = providers

    def lookup_system(self, system_name: str) -> SystemDiscoveryInfo:
        best: SystemDiscoveryInfo | None = None
        for provider in self.providers:
            res = provider.lookup_system(system_name)
            if best is None:
                best = res
            if res.is_known and (res.known_body_count > 0 or not best.is_known):
                return res
        return best or SystemDiscoveryInfo(
            system_name=system_name,
            is_known=False,
            primary_star_type=None,
            known_body_count=0,
            source="none",
        )
