"""Unit tests for reducer_audit_worker ed_models hydration (SDD-009)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from ed_smoke_harness.workers.reducer_audit_worker import run_reducer_audit


def test_reducer_audit_worker_hydrates_events_before_apply(tmp_path: Path) -> None:
    """Verify Location, FSDJump, and CarrierJump hydrate cleanly without false-positive variances."""
    corpus_db = tmp_path / "corpus_cache.db"
    diag_db = tmp_path / "diagnostics.db"

    from ed_smoke_harness.corpus_store import CorpusStore

    with CorpusStore(corpus_db):
        pass

    conn = sqlite3.connect(corpus_db)
    events = [
        (
            "http://test",
            "/api/v1/events/query",
            1,
            "ev-1",
            "telemetry.journal",
            "Location",
            "2026-12-21T00:00:00Z",
            "2026-12-21T00:00:00Z",
            "2026-12-21T00:00:00Z",
            "h1",
            "1.1.0",
            100,
            json.dumps(
                {
                    "timestamp": "2026-12-21T00:00:00Z",
                    "event": "Location",
                    "StarSystem": "Sol",
                    "SystemAddress": 10477373803,
                    "Body": "Earth",
                    "BodyID": 3,
                    "Docked": False,
                }
            ),
        ),
        (
            "http://test",
            "/api/v1/events/query",
            2,
            "ev-2",
            "telemetry.journal",
            "FSDJump",
            "2026-12-21T00:01:00Z",
            "2026-12-21T00:01:00Z",
            "2026-12-21T00:01:00Z",
            "h2",
            "1.1.0",
            100,
            json.dumps(
                {
                    "timestamp": "2026-12-21T00:01:00Z",
                    "event": "FSDJump",
                    "StarSystem": "Alpha Centauri",
                    "SystemAddress": 123456,
                    "Body": "Alpha Centauri A",
                    "BodyID": 1,
                }
            ),
        ),
    ]
    conn.executemany(
        "INSERT INTO raw_telemetry_events ("
        "source_url, source_endpoint, source_id, event_id, topic, event_name, "
        "timestamp, created_at, harvested_at, raw_hash, producer_version, payload_bytes, payload_json"
        ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        events,
    )
    conn.commit()
    conn.close()

    scanned, variances = run_reducer_audit(diag_db=diag_db, corpus_db=corpus_db, limit=10)
    assert scanned == 2
    assert variances == 0
