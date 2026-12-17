"""Spansh driven adapter implementing SystemLookupPort."""

from __future__ import annotations

import json
import urllib.request

from exobio_scout.ports import SystemDiscoveryInfo

SPANSH_SEARCH_URL = "https://spansh.co.uk/api/systems/search"


class SpanshSystemLookupAdapter:
    """Queries Spansh for system discovery and known body count."""

    provider_name = "spansh"

    def lookup_system(self, system_name: str) -> SystemDiscoveryInfo:
        is_known = False
        star_type: str | None = None
        body_count = 0
        try:
            payload = json.dumps({"filters": {"name": {"value": system_name}}, "size": 5}).encode("utf-8")
            req = urllib.request.Request(
                SPANSH_SEARCH_URL,
                data=payload,
                headers={"Content-Type": "application/json", "User-Agent": "exobio-scout/0.1.0"},
                method="POST",
            )
            data = json.loads(urllib.request.urlopen(req, timeout=8.0).read().decode("utf-8"))
            results = data.get("results", []) if isinstance(data, dict) else []
            hit = next((r for r in results if r.get("name", "").lower() == system_name.lower()), None)
            if hit:
                is_known = True
                star_type = hit.get("primary_star_type")
                if hit.get("body_count") is not None:
                    body_count = int(hit["body_count"])
        except Exception:
            pass
        return SystemDiscoveryInfo(
            system_name=system_name,
            is_known=is_known,
            primary_star_type=star_type,
            known_body_count=body_count,
            source=self.provider_name,
        )
