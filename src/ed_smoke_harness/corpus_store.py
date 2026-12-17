"""Stdlib-only SQLite WAL CRUD repository for local raw ed-telemetry corpus persistence."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

CORPUS_SCHEMA_USER_VERSION = 1


def _extract_event_name(payload_json: str) -> str | None:
    try:
        parsed = json.loads(payload_json)
    except json.JSONDecodeError:
        return None
    if isinstance(parsed, dict):
        event = parsed.get("event")
        if isinstance(event, str) and event:
            return event
    return None


class CorpusStore:
    """Context-managed, stdlib-only SQLite WAL CRUD repository for raw harvested events."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        if str(db_path) != ":memory:":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(db_path), timeout=10.0)
        self._conn.row_factory = sqlite3.Row
        self._configure_connection()
        self._migrate()

    def _configure_connection(self) -> None:
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA synchronous=NORMAL;")
        self._conn.execute("PRAGMA foreign_keys=ON;")
        self._conn.execute("PRAGMA busy_timeout=5000;")

    def _migrate(self) -> None:
        row = self._conn.execute("PRAGMA user_version;").fetchone()
        current_ver = int(row[0]) if row is not None else 0
        if current_ver < 1:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS raw_telemetry_events (
                    source_url TEXT NOT NULL,
                    source_endpoint TEXT NOT NULL,
                    source_id INTEGER NOT NULL,
                    event_id TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    event_name TEXT,
                    timestamp TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    harvested_at TEXT NOT NULL,
                    raw_hash TEXT,
                    producer_version TEXT,
                    payload_bytes INTEGER NOT NULL,
                    payload_json TEXT NOT NULL,
                    PRIMARY KEY (source_url, source_endpoint, source_id)
                );

                CREATE INDEX IF NOT EXISTS idx_corpus_endpoint
                    ON raw_telemetry_events(source_endpoint);
                CREATE INDEX IF NOT EXISTS idx_corpus_topic
                    ON raw_telemetry_events(topic);
                CREATE INDEX IF NOT EXISTS idx_corpus_event_name
                    ON raw_telemetry_events(event_name);
                CREATE INDEX IF NOT EXISTS idx_corpus_producer_ver
                    ON raw_telemetry_events(producer_version);
                CREATE INDEX IF NOT EXISTS idx_corpus_timestamp
                    ON raw_telemetry_events(timestamp);
                """
            )
            self._conn.execute(f"PRAGMA user_version = {CORPUS_SCHEMA_USER_VERSION};")
            self._conn.commit()

    def __enter__(self) -> CorpusStore:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        self._conn.close()

    # ------------------------------------------------------------------ Create / Upsert
    def upsert_events(
        self,
        source_url: str,
        source_endpoint: str,
        events: Sequence[dict[str, Any]],
        *,
        default_producer_version: str | None = None,
    ) -> int:
        """Idempotently insert raw events; returns count of newly inserted rows."""
        if not events:
            return 0
        harvested_at = datetime.now(UTC).isoformat()
        normalized_url = source_url.rstrip("/")
        inserted = 0

        for ev in events:
            payload_json = str(ev.get("payload_json", ""))
            payload_bytes = len(payload_json.encode("utf-8"))
            event_name = _extract_event_name(payload_json)
            producer_ver = ev.get("producer_version") or default_producer_version

            cur = self._conn.execute(
                """
                INSERT OR IGNORE INTO raw_telemetry_events (
                    source_url, source_endpoint, source_id, event_id, topic,
                    event_name, timestamp, created_at, harvested_at,
                    raw_hash, producer_version, payload_bytes, payload_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    normalized_url,
                    source_endpoint,
                    int(ev["id"]),
                    str(ev.get("event_id", "")),
                    str(ev.get("topic", "")),
                    event_name,
                    str(ev.get("timestamp", "")),
                    str(ev.get("created_at", "")),
                    harvested_at,
                    ev.get("raw_hash"),
                    producer_ver,
                    payload_bytes,
                    payload_json,
                ),
            )
            if cur.rowcount > 0:
                inserted += 1

        self._conn.commit()
        return inserted

    # ------------------------------------------------------------------ Read
    def get_last_source_id(self, source_url: str, source_endpoint: str) -> int | None:
        """Return the highest harvested source_id for (source_url, source_endpoint)."""
        row = self._conn.execute(
            """
            SELECT MAX(source_id) AS max_id
            FROM raw_telemetry_events
            WHERE source_url = ? AND source_endpoint = ?
            """,
            (source_url.rstrip("/"), source_endpoint),
        ).fetchone()
        if row is None or row["max_id"] is None:
            return None
        return int(row["max_id"])

    def get_summary(self) -> dict[str, Any]:
        """Return aggregate storage and event counts for the local corpus store."""
        total_row = self._conn.execute(
            "SELECT COUNT(*) AS total, COALESCE(SUM(payload_bytes), 0) AS total_bytes "
            "FROM raw_telemetry_events"
        ).fetchone()
        topics_rows = self._conn.execute(
            "SELECT topic, COUNT(*) AS cnt FROM raw_telemetry_events GROUP BY topic"
        ).fetchall()
        file_size = (
            self.db_path.stat().st_size
            if str(self.db_path) != ":memory:" and self.db_path.exists()
            else 0
        )
        return {
            "db_path": str(self.db_path),
            "file_size_bytes": file_size,
            "total_events": int(total_row["total"]) if total_row else 0,
            "total_payload_bytes": int(total_row["total_bytes"]) if total_row else 0,
            "topics": {str(r["topic"]): int(r["cnt"]) for r in topics_rows},
        }

    # ------------------------------------------------------------------ Delete
    def prune_by_version(self, producer_version: str) -> int:
        """Delete all harvested events matching a specific producer_version."""
        cur = self._conn.execute(
            "DELETE FROM raw_telemetry_events WHERE producer_version = ?",
            (producer_version,),
        )
        self._conn.commit()
        return cur.rowcount if cur.rowcount > 0 else 0

    def fetch_events_by_name(
        self,
        event_names: tuple[str, ...],
        limit: int = 2000,
    ) -> list[tuple[str, str, str]]:
        """Return (timestamp, event_name, payload_json) ordered ascending."""
        placeholders = ",".join("?" for _ in event_names)
        rows = self._conn.execute(
            f"""
            SELECT timestamp, event_name, payload_json
            FROM raw_telemetry_events
            WHERE event_name IN ({placeholders})
            ORDER BY timestamp ASC
            LIMIT ?
            """,
            (*event_names, limit),
        ).fetchall()
        return [(str(r["timestamp"]), str(r["event_name"]), str(r["payload_json"])) for r in rows]
