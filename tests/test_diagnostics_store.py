"""Unit tests for ed_smoke_harness.store.DiagnosticsStore CRUD and SQLite pragmas."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from ed_smoke_harness.store import (
    SCHEMA_USER_VERSION,
    DiagnosticsStore,
    EcosystemVersions,
    collect_ecosystem_versions,
)


def test_diagnostics_store_pragmas_and_schema_version(tmp_path: Path) -> None:
    db_file = tmp_path / "db" / "diagnostics.db"
    with DiagnosticsStore(db_file) as store:
        mode = store._conn.execute("PRAGMA journal_mode;").fetchone()[0]
        fk = store._conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        timeout = store._conn.execute("PRAGMA busy_timeout;").fetchone()[0]
        user_ver = store._conn.execute("PRAGMA user_version;").fetchone()[0]

    assert str(mode).lower() == "wal"
    assert int(fk) == 1
    assert int(timeout) == 5000
    assert int(user_ver) == SCHEMA_USER_VERSION


def test_diagnostics_store_full_crud_and_cascade_prune(tmp_path: Path) -> None:
    db_file = tmp_path / "diagnostics.db"
    v110 = EcosystemVersions(
        ed_telemetry="1.1.0",
        ed_models="0.2.1",
        ed_transport="0.2.1",
        ed_client_core="0.1.1",
        ed_event_client="0.1.1",
        ed_state_client=None,
        smoke_git_sha="abc1234",
    )
    v108 = EcosystemVersions(ed_telemetry="1.0.8")

    with DiagnosticsStore(db_file) as store:
        sid1 = store.open_session("uuid-1", "test_worker", "http://michael-desktop:8080", v108)
        sid2 = store.open_session("uuid-2", "test_worker", "http://michael-desktop:8080", v110)

        store.record_event_count(sid1, "TestHeartbeat", "harness.synthetic", delta=2)
        store.record_event_count(sid2, "TestHeartbeat", "harness.synthetic", delta=3)
        store.record_event_count(sid2, "TestHeartbeat", "harness.synthetic", delta=4)

        aid1 = store.record_anomaly(
            sid1,
            category="synthetic_test",
            detail="Old anomaly",
            raw_payload_json='{"old": true}',
            raw_hash="aaa111",
            source_event_id="evt_1",
        )
        aid2 = store.record_anomaly(
            sid2,
            category="synthetic_test",
            detail="Current anomaly",
            raw_payload_json='{"cur": true}',
            raw_hash="bbb222",
            source_event_id="evt_2",
        )
        assert aid2 > aid1

        store.close_session(sid1, exit_status="clean", last_cursor_id=10)
        store.close_session(sid2, exit_status="clean", last_cursor_id=42)

        assert store.get_last_cursor("http://michael-desktop:8080", "test_worker") == 42

        v110_anomalies = store.query_anomalies(ed_telemetry_version="1.1.0")
        assert len(v110_anomalies) == 1
        assert v110_anomalies[0]["detail"] == "Current anomaly"
        assert v110_anomalies[0]["raw_hash"] == "bbb222"

        summary = store.get_summary()
        assert summary["total_sessions"] == 2
        assert summary["total_event_counts"] == 9
        assert summary["total_anomalies"] == 2
        assert summary["latest_telemetry_version"] == "1.1.0"

        # Prune v1.0.8 session and verify FK cascade removes its counts and anomalies
        pruned = store.prune_sessions(ed_telemetry_version="1.0.8")
        assert pruned == 1

        after = store.get_summary()
        assert after["total_sessions"] == 1
        assert after["total_event_counts"] == 7
        assert after["total_anomalies"] == 1

    # Verify DB file exists and is readable externally
    conn = sqlite3.connect(str(db_file))
    row = conn.execute("SELECT COUNT(*) FROM audit_sessions").fetchone()
    conn.close()
    assert row[0] == 1


def test_collect_ecosystem_versions_populates_telemetry_version() -> None:
    versions = collect_ecosystem_versions("1.1.0", repo_root=Path("."))
    assert versions.ed_telemetry == "1.1.0"
    assert versions.smoke_git_sha is not None
