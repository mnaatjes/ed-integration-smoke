"""Tests for the exobio tracker, resolution store table, and exobio_bayesian_worker."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from exobio_scout.tracker import ExobioSystemTracker

from ed_smoke_harness.store import DiagnosticsStore
from ed_smoke_harness.workers.exobio_bayesian_worker import _build_parser


def test_tracker_progression_and_reset() -> None:
    t = ExobioSystemTracker()
    snap = t.process(
        "FSDJump",
        {"event": "FSDJump", "StarSystem": "Sys A", "SystemAddress": 42, "StarType": "G"},
    )
    assert snap is not None
    assert t.star_system == "Sys A"

    snap = t.process(
        "FSSDiscoveryScan",
        {"event": "FSSDiscoveryScan", "BodyCount": 9, "Progress": 0.5},
    )
    assert snap is not None
    assert snap.body_count == 9
    assert snap.scanned_count == 4 or snap.scanned_count == 5  # round(0.5 * 9)
    assert snap.regime == "honked"

    snap = t.process("Scan", {"event": "Scan", "BodyID": 3, "PlanetClass": "Rocky body"})
    assert snap is not None
    assert snap.regime == "fss_body"

    snap = t.process(
        "FSSBodySignals",
        {
            "event": "FSSBodySignals",
            "BodyID": 3,
            "Signals": [{"Type": "$SAA_SignalType_Biological;", "Count": 2}],
        },
    )
    assert snap is not None
    assert snap.bio_bodies == 1
    assert snap.total_bio_signals == 2

    t.process("FSDJump", {"event": "FSDJump", "StarSystem": "Sys B", "SystemAddress": 43})
    assert t.body_count is None
    assert t.bio_by_body == {}
    assert t.star_system == "Sys B"


def test_store_records_exobio_resolution(tmp_path: Path) -> None:
    db = tmp_path / "diag.db"
    with DiagnosticsStore(db) as store:
        store.record_exobio_resolution(
            1,
            {
                "event_name": "Scan",
                "event_timestamp": "2026-12-19T00:00:00Z",
                "star_system": "Sys A",
                "system_address": 42,
                "regime": "fss_body",
                "posterior": 0.12,
                "halted": 0,
                "evidence_updates": 3,
                "priors_used": "planet_bio",
                "evidence_log_json": "[]",
                "body_count": 9,
                "scanned_count": 4,
                "bio_bodies": 1,
                "total_bio_signals": 2,
                "exobio_scout_version": "0.1.0",
                "bayesian_pipeline_version": "0.1.0",
                "telemetry_version": "1.2.2",
                "recorded_at": "2026-12-19T00:00:01Z",
            },
        )
    with sqlite3.connect(db) as conn:
        row = conn.execute(
            "SELECT regime, body_count, exobio_scout_version, bayesian_pipeline_version "
            "FROM exobio_bayesian_resolutions"
        ).fetchone()
    assert row == ("fss_body", 9, "0.1.0", "0.1.0")


def test_worker_parser_defaults() -> None:
    args = _build_parser().parse_args([])
    assert args.db_path == ".local/db/diagnostics.db"
    assert args.max_events == 0
