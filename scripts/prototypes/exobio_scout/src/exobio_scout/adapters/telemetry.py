"""Current-system resolver from ed-smoke-harness corpus_cache.db or ed-telemetry."""

from __future__ import annotations

import json
import sqlite3
import urllib.request
from pathlib import Path

DEFAULT_CORPUS_DB = Path(".local/db/corpus_cache.db")
DEFAULT_TELEMETRY_URL = "http://michael-desktop:8080"


def resolve_current_system(
    *,
    corpus_db: Path = DEFAULT_CORPUS_DB,
    base_url: str = DEFAULT_TELEMETRY_URL,
) -> str:
    """Return the latest StarSystem from corpus_cache.db, falling back to ed-telemetry /api/v1/state."""
    if corpus_db.exists():
        try:
            with sqlite3.connect(corpus_db) as conn:
                rows = conn.execute(
                    """
                    SELECT event_name, payload_json
                    FROM raw_telemetry_events
                    WHERE event_name IN ('FSDJump', 'Location', 'CarrierJump')
                    ORDER BY timestamp DESC
                    LIMIT 10
                    """
                ).fetchall()
            for ev_name, pj in rows:
                p = json.loads(pj)
                if ev_name == "CarrierJump" and not p.get("Docked"):
                    continue
                if p.get("StarSystem"):
                    return str(p["StarSystem"])
        except Exception:
            pass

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
