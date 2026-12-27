"""Current-system resolver from ed-telemetry /api/v1/state."""

from __future__ import annotations

import json
import urllib.request

DEFAULT_TELEMETRY_URL = "http://michael-desktop:8080"


def resolve_current_system(*, base_url: str = DEFAULT_TELEMETRY_URL) -> str:
    """Return the latest StarSystem from ed-telemetry /api/v1/state."""
    try:
        req = urllib.request.Request(
            f"{base_url.rstrip('/')}/api/v1/state",
            headers={"User-Agent": "exobio-scout/0.1.0"},
        )
        data = json.loads(urllib.request.urlopen(req, timeout=5.0).read().decode("utf-8"))
        latest = data.get("latest_journal_event") or {}
        if isinstance(latest, dict) and latest.get("StarSystem"):
            return str(latest["StarSystem"])
    except Exception:
        pass

    raise RuntimeError("Could not resolve current system; pass --system explicitly.")
