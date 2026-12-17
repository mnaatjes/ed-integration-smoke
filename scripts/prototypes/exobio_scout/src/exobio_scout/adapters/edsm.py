"""EDSM driven adapter implementing SystemLookupPort."""

from __future__ import annotations

import json
import urllib.parse
import urllib.request

from exobio_scout.ports import SystemDiscoveryInfo

EDSM_SYSTEM_URL = "https://www.edsm.net/api-v1/system"
EDSM_BODIES_URL = "https://www.edsm.net/api-v1/system/bodies"


class EdsmSystemLookupAdapter:
    """Queries EDSM for system discovery and known body count."""

    provider_name = "edsm"

    def lookup_system(self, system_name: str) -> SystemDiscoveryInfo:
        is_known = False
        star_type: str | None = None
        body_count = 0
        try:
            q = urllib.parse.urlencode({"systemName": system_name, "showPrimaryStar": 1})
            req = urllib.request.Request(f"{EDSM_SYSTEM_URL}?{q}", headers={"User-Agent": "exobio-scout/0.1.0"})
            data = json.loads(urllib.request.urlopen(req, timeout=8.0).read().decode("utf-8"))
            if isinstance(data, dict) and data.get("name"):
                is_known = True
                star_type = (data.get("primaryStar") or {}).get("type")
        except Exception:
            pass
        if is_known:
            try:
                q = urllib.parse.urlencode({"systemName": system_name})
                req = urllib.request.Request(f"{EDSM_BODIES_URL}?{q}", headers={"User-Agent": "exobio-scout/0.1.0"})
                bdata = json.loads(urllib.request.urlopen(req, timeout=8.0).read().decode("utf-8"))
                if isinstance(bdata, dict) and isinstance(bdata.get("bodies"), list):
                    body_count = len(bdata["bodies"])
            except Exception:
                pass
        return SystemDiscoveryInfo(
            system_name=system_name,
            is_known=is_known,
            primary_star_type=star_type,
            known_body_count=body_count,
            source=self.provider_name,
        )
