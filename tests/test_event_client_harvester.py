"""Integration tests for event_client_harvester and DiagnosticsStore schema v2."""

from __future__ import annotations

import asyncio
import json
import sqlite3
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from ed_smoke_harness.store import SCHEMA_USER_VERSION, DiagnosticsStore
from ed_smoke_harness.workers.event_client_harvester import (
    SOURCE_ENDPOINT,
    _build_parser,
    run_harvester,
)


class _FakeRawFrameStream:
    """In-memory raw SSE frame stream yielding deterministic envelopes for offline testing."""

    def __init__(self, frames: list[dict[str, Any]]) -> None:
        self._frames = frames

    async def open_stream(
        self,
        *,
        endpoint: str,
        topic: str | None = None,
    ) -> AsyncIterator[dict[str, Any]]:
        for frame in self._frames:
            yield frame
            await asyncio.sleep(0.01)


def test_diagnostics_store_migrates_v1_to_v2_in_place(tmp_path: Path) -> None:
    db_file = tmp_path / "v1_legacy.db"
    conn = sqlite3.connect(str(db_file))
    conn.executescript(
        """
        CREATE TABLE audit_sessions (
            session_id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_uuid TEXT NOT NULL UNIQUE,
            worker_name TEXT NOT NULL,
            started_at TEXT NOT NULL,
            ended_at TEXT,
            exit_status TEXT DEFAULT 'running',
            target_url TEXT NOT NULL,
            ed_telemetry_version TEXT NOT NULL,
            ed_models_version TEXT,
            ed_transport_version TEXT,
            ed_client_core_version TEXT,
            ed_event_client_version TEXT,
            ed_state_client_version TEXT,
            smoke_git_sha TEXT,
            last_cursor_id INTEGER
        );
        CREATE TABLE hydrated_event_counts (
            session_id INTEGER NOT NULL,
            event_type TEXT NOT NULL,
            topic TEXT NOT NULL,
            count INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (session_id, event_type, topic)
        );
        CREATE TABLE diagnostic_anomalies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id INTEGER NOT NULL,
            observed_at TEXT NOT NULL,
            category TEXT NOT NULL,
            source_event_id TEXT,
            raw_hash TEXT,
            detail TEXT NOT NULL,
            raw_payload_json TEXT
        );
        PRAGMA user_version = 1;
        """
    )
    conn.commit()
    conn.close()

    with DiagnosticsStore(db_file) as store:
        ver = store._conn.execute("PRAGMA user_version;").fetchone()[0]
        assert int(ver) == SCHEMA_USER_VERSION
        assert store.get_summary()["total_observations"] == 0


def test_event_client_harvester_records_observations_and_anomalies(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    now_iso = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    fake_frames: list[dict[str, Any]] = [
        {"event": "connected"},
        {
            "topic": "telemetry.journal",
            "timestamp": now_iso,
            "payload": json.dumps(
                {
                    "timestamp": now_iso,
                    "event": "FSDJump",
                    "StarSystem": "Wolf 397",
                    "SystemAddress": 123456,
                    "StarPos": [0.0, 0.0, 0.0],
                    "JumpDist": 12.5,
                    "FuelUsed": 1.2,
                    "FuelLevel": 14.8,
                }
            ),
        },
        {
            "topic": "telemetry.journal",
            "timestamp": now_iso,
            "payload": json.dumps(
                {
                    "timestamp": now_iso,
                    "event": "TotallyUnmodeledFrontierEvent2026",
                    "CustomField": 42,
                }
            ),
        },
        {
            "topic": "telemetry.status",
            "timestamp": now_iso,
            "payload": json.dumps(
                {
                    "timestamp": now_iso,
                    "event": "Status",
                    "Flags": 16842765,
                    "Flags2": 0,
                    "Pips": [4, 4, 4],
                    "FireGroup": 0,
                    "GuiFocus": 0,
                }
            ),
        },
        {
            "topic": "telemetry.audit",
            "timestamp": now_iso,
            "payload": json.dumps(
                {
                    "timestamp": now_iso,
                    "action": "part_rollover",
                    "target_path": "/tmp/Journal.01.log",
                    "detail": "Synthetic rollover audit",
                }
            ),
        },
    ]

    db_file = tmp_path / "diagnostics.db"
    args = _build_parser().parse_args(
        [
            "--base-url",
            "http://127.0.0.1:8080",
            "--db-path",
            str(db_file),
            "--telemetry-version",
            "1.1.0",
            "--heartbeat-interval",
            "10.0",
            "--max-events",
            "5",
            "--no-filter-historical",
        ]
    )

    rc = asyncio.run(run_harvester(args, raw_stream=_FakeRawFrameStream(fake_frames)))
    assert rc == 0

    out = capsys.readouterr().out
    assert "INFO [event_client_harvester] started" in out
    assert "INFO [event_client_harvester] connected" in out
    assert "WARN [event_client_harvester] generic_fallback" in out
    assert "WARN [event_client_harvester] control_audit" in out
    assert "INFO [event_client_harvester] stopped" in out

    with DiagnosticsStore(db_file) as store:
        summary = store.get_summary()
        assert summary["total_sessions"] == 1
        assert summary["total_observations"] == 5
        assert summary["total_anomalies"] == 2

        obs = store.query_observations(limit=10)
        classes = {row["hydrated_class"] for row in obs}
        assert "StreamConnectedEvent" in classes
        assert "FSDJump" in classes
        assert "JournalEvent" in classes
        assert "StatusTelemetry" in classes
        assert "TelemetryAuditEvent" in classes
        assert all(row["source_endpoint"] == SOURCE_ENDPOINT for row in obs)

        fallbacks = store.query_observations(generic_fallback_only=True)
        assert len(fallbacks) == 1
        assert fallbacks[0]["event_name"] == "TotallyUnmodeledFrontierEvent2026"

        anomalies = store.query_anomalies(limit=10)
        cats = {a["category"] for a in anomalies}
        assert cats == {"generic_fallback", "control_audit"}
