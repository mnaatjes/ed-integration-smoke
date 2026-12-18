"""Pluggable third-party API adapters for exobio_scout."""

from __future__ import annotations

from exobio_scout.adapters.chain import FallbackChainLookupAdapter
from exobio_scout.adapters.edsm import EdsmSystemLookupAdapter
from exobio_scout.adapters.spansh import SpanshSystemLookupAdapter
from exobio_scout.ports import SystemLookupPort


def build_lookup_adapter(provider: str = "chain") -> SystemLookupPort:
    """Factory returning a SystemLookupPort for 'chain', 'edsm', or 'spansh'."""
    if provider == "edsm":
        return EdsmSystemLookupAdapter()
    if provider == "spansh":
        return SpanshSystemLookupAdapter()
    return FallbackChainLookupAdapter([EdsmSystemLookupAdapter(), SpanshSystemLookupAdapter()])


__all__ = [
    "EdsmSystemLookupAdapter",
    "FallbackChainLookupAdapter",
    "SpanshSystemLookupAdapter",
    "build_lookup_adapter",
]
