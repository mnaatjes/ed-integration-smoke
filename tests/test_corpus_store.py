"""Unit tests for ed_smoke_harness.corpus_store.CorpusStore CRUD and provenance."""

from __future__ import annotations

from pathlib import Path

from ed_smoke_harness.corpus_store import CORPUS_SCHEMA_USER_VERSION, CorpusStore


def test_corpus_store_pragmas_and_schema_version(tmp_path: Path) -> None:
    db_file = tmp_path / "db" / "corpus_cache.db"
    with CorpusStore(db_file) as store:
        mode = store._conn.execute("PRAGMA journal_mode;").fetchone()[0]
        fk = store._conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        timeout = store._conn.execute("PRAGMA busy_timeout;").fetchone()[0]
        user_ver = store._conn.execute("PRAGMA user_version;").fetchone()[0]

    assert str(mode).lower() == "wal"
    assert int(fk) == 1
    assert int(timeout) == 5000
    assert int(user_ver) == CORPUS_SCHEMA_USER_VERSION


def test_corpus_store_upsert_dedup_endpoint_scoping_and_prune(tmp_path: Path) -> None:
    db_file = tmp_path / "corpus_cache.db"
    sample_events = [
        {
            "id": 101,
            "event_id": "telemetry.journal_1",
            "topic": "telemetry.journal",
            "timestamp": "2026-12-14T05:00:00+00:00",
            "created_at": "2026-12-14T05:00:01+00:00",
            "raw_hash": "abc123",
            "producer_version": "1.1.0",
            "payload_json": '{"event":"FSDJump","StarSystem":"Wolf 397"}',
        },
        {
            "id": 102,
            "event_id": "telemetry.status_2",
            "topic": "telemetry.status",
            "timestamp": "2026-12-14T05:00:02+00:00",
            "created_at": "2026-12-14T05:00:02+00:00",
            "raw_hash": "def456",
            "producer_version": None,
            "payload_json": '{"Flags":16842765}',
        },
    ]

    with CorpusStore(db_file) as store:
        inserted = store.upsert_events(
            "http://michael-desktop:8080/",
            "/api/v1/events/query",
            sample_events,
            default_producer_version="1.1.0",
        )
        assert inserted == 2

        # Re-inserting identical rows is idempotent (0 new rows)
        dup_inserted = store.upsert_events(
            "http://michael-desktop:8080",
            "/api/v1/events/query",
            sample_events,
            default_producer_version="1.1.0",
        )
        assert dup_inserted == 0

        assert (
            store.get_last_source_id("http://michael-desktop:8080", "/api/v1/events/query") == 102
        )
        assert store.get_last_source_id("http://michael-desktop:8080", "/api/v1/state") is None

        # Verify event_name extraction, source_endpoint, and fallback producer_version
        rows = store._conn.execute(
            "SELECT source_endpoint, event_name, producer_version, payload_bytes "
            "FROM raw_telemetry_events ORDER BY source_id ASC"
        ).fetchall()
        assert rows[0]["source_endpoint"] == "/api/v1/events/query"
        assert rows[0]["event_name"] == "FSDJump"
        assert rows[0]["producer_version"] == "1.1.0"
        assert rows[0]["payload_bytes"] > 0
        assert rows[1]["event_name"] is None
        assert rows[1]["producer_version"] == "1.1.0"

        summary = store.get_summary()
        assert summary["total_events"] == 2
        assert summary["topics"]["telemetry.journal"] == 1
        assert summary["topics"]["telemetry.status"] == 1

        deleted = store.prune_by_version("1.1.0")
        assert deleted == 2
        assert store.get_summary()["total_events"] == 0
