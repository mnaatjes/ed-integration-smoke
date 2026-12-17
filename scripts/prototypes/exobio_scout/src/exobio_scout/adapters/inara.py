"""Inara driven adapter implementing SystemLookupPort."""

from __future__ import annotations

import os

from exobio_scout.ports import SystemDiscoveryInfo


class InaraSystemLookupAdapter:
    """Inara system lookup adapter (requires INARA_API_KEY)."""

    provider_name = "inara"

    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key or os.environ.get("INARA_API_KEY")

    def lookup_system(self, system_name: str) -> SystemDiscoveryInfo:
        # Inara's InAPI requires an API key and does not expose full exploration body dumps.
        return SystemDiscoveryInfo(
            system_name=system_name,
            is_known=False,
            primary_star_type=None,
            known_body_count=0,
            source=self.provider_name,
        )
