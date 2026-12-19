"""Stdlib-only SQLite WAL CRUD repository for smoke harness diagnostics persistence."""

from __future__ import annotations

import importlib.metadata
import sqlite3
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

SCHEMA_USER_VERSION = 2


@dataclass(frozen=True, slots=True)
class EcosystemVersions:
    """Full ed-* ecosystem version vector captured at worker session startup."""

    ed_telemetry: str
    ed_models: str | None = None
    ed_transport: str | None = None
    ed_client_core: str | None = None
    ed_event_client: str | None = None
    ed_state_client: str | None = None
    smoke_git_sha: str | None = None


def _pkg_version(dist_name: str) -> str | None:
    try:
        return importlib.metadata.version(dist_name)
    except importlib.metadata.PackageNotFoundError:
        return None


def _resolve_git_sha(repo_root: Path | None) -> str | None:
    cwd = str(repo_root) if repo_root is not None else None
    try:
        sha = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=cwd,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2.0,
        ).strip()
        status = subprocess.check_output(
            ["git", "status", "--porcelain"],
            cwd=cwd,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2.0,
        ).strip()
        return f"{sha}-dirty" if status else sha
    except (OSError, subprocess.SubprocessError):
        return None


def collect_ecosystem_versions(
    ed_telemetry_version: str,
    repo_root: Path | None = None,
) -> EcosystemVersions:
    """Collect the complete installed ed-* version vector and current repo git SHA."""
    return EcosystemVersions(
        ed_telemetry=ed_telemetry_version,
        ed_models=_pkg_version("ed-models"),
        ed_transport=_pkg_version("ed-transport"),
        ed_client_core=_pkg_version("ed-client-core"),
        ed_event_client=_pkg_version("ed-event-client"),
        ed_state_client=_pkg_version("ed-state-client"),
        smoke_git_sha=_resolve_git_sha(repo_root),
    )


class DiagnosticsStore:
    """Context-managed, stdlib-only SQLite WAL CRUD repository for worker diagnostics."""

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
                CREATE TABLE IF NOT EXISTS audit_sessions (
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

                CREATE INDEX IF NOT EXISTS idx_sessions_telemetry_ver
                    ON audit_sessions(ed_telemetry_version);

                CREATE TABLE IF NOT EXISTS hydrated_event_counts (
                    session_id INTEGER NOT NULL,
                    event_type TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    count INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (session_id, event_type, topic),
                    FOREIGN KEY (session_id)
                        REFERENCES audit_sessions(session_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS diagnostic_anomalies (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id INTEGER NOT NULL,
                    observed_at TEXT NOT NULL,
                    category TEXT NOT NULL,
                    source_event_id TEXT,
                    raw_hash TEXT,
                    detail TEXT NOT NULL,
                    raw_payload_json TEXT,
                    FOREIGN KEY (session_id)
                        REFERENCES audit_sessions(session_id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_anomalies_session
                    ON diagnostic_anomalies(session_id);
                CREATE INDEX IF NOT EXISTS idx_anomalies_category
                    ON diagnostic_anomalies(category);
                CREATE TABLE IF NOT EXISTS reducer_variances (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ed_state_client_version TEXT NOT NULL,
                    event_timestamp TEXT NOT NULL,
                    event_name TEXT NOT NULL,
                    reducer_name TEXT NOT NULL,
                    property_name TEXT NOT NULL,
                    candidate_value TEXT,
                    reducer_value TEXT,
                    has_variance INTEGER NOT NULL,
                    variance_type TEXT,
                    guard_context_json TEXT,
                    recorded_at TEXT NOT NULL
                );
                """
            )
            self._conn.execute("PRAGMA user_version = 1;")
            self._conn.commit()
            current_ver = 1

        if current_ver < 2:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS hydrated_observations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id INTEGER NOT NULL,
                    source_endpoint TEXT NOT NULL,
                    hydrated_class TEXT NOT NULL,
                    event_name TEXT,
                    is_generic_fallback INTEGER NOT NULL DEFAULT 0,
                    event_timestamp TEXT,
                    received_at TEXT NOT NULL,
                    latency_ms REAL,
                    field_count INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY (session_id)
                        REFERENCES audit_sessions(session_id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_obs_session
                    ON hydrated_observations(session_id);
                CREATE INDEX IF NOT EXISTS idx_obs_class
                    ON hydrated_observations(hydrated_class);
                CREATE INDEX IF NOT EXISTS idx_obs_event_name
                    ON hydrated_observations(event_name);
                CREATE INDEX IF NOT EXISTS idx_obs_fallback
                    ON hydrated_observations(is_generic_fallback);
                CREATE TABLE IF NOT EXISTS reducer_variances (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ed_state_client_version TEXT NOT NULL,
                    event_timestamp TEXT NOT NULL,
                    event_name TEXT NOT NULL,
                    reducer_name TEXT NOT NULL,
                    property_name TEXT NOT NULL,
                    candidate_value TEXT,
                    reducer_value TEXT,
                    has_variance INTEGER NOT NULL,
                    variance_type TEXT,
                    guard_context_json TEXT,
                    recorded_at TEXT NOT NULL
                );
                """
            )
            self._conn.execute(f"PRAGMA user_version = {SCHEMA_USER_VERSION};")
            self._conn.commit()

    def __enter__(self) -> DiagnosticsStore:
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        self._conn.close()

    # ------------------------------------------------------------------ Create
    def open_session(
        self,
        session_uuid: str,
        worker_name: str,
        target_url: str,
        versions: EcosystemVersions,
    ) -> int:
        """Insert a new audit_sessions row stamped with full ecosystem provenance."""
        started_at = datetime.now(UTC).isoformat()
        cur = self._conn.execute(
            """
            INSERT INTO audit_sessions (
                session_uuid, worker_name, started_at, exit_status, target_url,
                ed_telemetry_version, ed_models_version, ed_transport_version,
                ed_client_core_version, ed_event_client_version,
                ed_state_client_version, smoke_git_sha
            )
            VALUES (?, ?, ?, 'running', ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_uuid,
                worker_name,
                started_at,
                target_url,
                versions.ed_telemetry,
                versions.ed_models,
                versions.ed_transport,
                versions.ed_client_core,
                versions.ed_event_client,
                versions.ed_state_client,
                versions.smoke_git_sha,
            ),
        )
        self._conn.commit()
        return int(cur.lastrowid or 0)

    def record_event_count(
        self,
        session_id: int,
        event_type: str,
        topic: str,
        delta: int = 1,
    ) -> None:
        """Upsert and increment an aggregated event counter for the session."""
        self._conn.execute(
            """
            INSERT INTO hydrated_event_counts (session_id, event_type, topic, count)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(session_id, event_type, topic)
            DO UPDATE SET count = count + excluded.count
            """,
            (session_id, event_type, topic, delta),
        )
        self._conn.commit()

    def record_anomaly(
        self,
        session_id: int,
        category: str,
        detail: str,
        raw_payload_json: str | None = None,
        raw_hash: str | None = None,
        source_event_id: str | None = None,
    ) -> int:
        """Persist a diagnostic anomaly (and optional raw payload) linked to a session."""
        observed_at = datetime.now(UTC).isoformat()
        cur = self._conn.execute(
            """
            INSERT INTO diagnostic_anomalies (
                session_id, observed_at, category, source_event_id,
                raw_hash, detail, raw_payload_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                observed_at,
                category,
                source_event_id,
                raw_hash,
                detail,
                raw_payload_json,
            ),
        )
        self._conn.commit()
        return int(cur.lastrowid or 0)

    def record_observation(
        self,
        session_id: int,
        source_endpoint: str,
        hydrated_class: str,
        event_name: str | None = None,
        is_generic_fallback: bool = False,
        event_timestamp: str | None = None,
        received_at: str | None = None,
        latency_ms: float | None = None,
        field_count: int = 0,
    ) -> int:
        """Persist a compact hydrated observation row for raw-vs-client reconciliation."""
        obs_received = received_at or datetime.now(UTC).isoformat()
        cur = self._conn.execute(
            """
            INSERT INTO hydrated_observations (
                session_id, source_endpoint, hydrated_class, event_name,
                is_generic_fallback, event_timestamp, received_at,
                latency_ms, field_count
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                source_endpoint,
                hydrated_class,
                event_name,
                1 if is_generic_fallback else 0,
                event_timestamp,
                obs_received,
                latency_ms,
                field_count,
            ),
        )
        self._conn.commit()
        return int(cur.lastrowid or 0)

    # ------------------------------------------------------------------ Read
    def get_last_cursor(self, target_url: str, worker_name: str) -> int | None:
        """Return the highest non-null last_cursor_id recorded for (target_url, worker_name)."""
        row = self._conn.execute(
            """
            SELECT last_cursor_id
            FROM audit_sessions
            WHERE target_url = ? AND worker_name = ? AND last_cursor_id IS NOT NULL
            ORDER BY session_id DESC
            LIMIT 1
            """,
            (target_url, worker_name),
        ).fetchone()
        return int(row["last_cursor_id"]) if row is not None else None

    def query_observations(
        self,
        session_id: int | None = None,
        hydrated_class: str | None = None,
        generic_fallback_only: bool = False,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Query hydrated observation rows with optional session, class, and fallback filters."""
        clauses: list[str] = []
        params: list[object] = []

        if session_id is not None:
            clauses.append("session_id = ?")
            params.append(session_id)
        if hydrated_class is not None:
            clauses.append("hydrated_class = ?")
            params.append(hydrated_class)
        if generic_fallback_only:
            clauses.append("is_generic_fallback = 1")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = (
            "SELECT id, session_id, source_endpoint, hydrated_class, event_name, "
            "is_generic_fallback, event_timestamp, received_at, latency_ms, field_count "
            f"FROM hydrated_observations {where_sql} ORDER BY id DESC LIMIT ?"
        )
        params.append(limit if limit > 0 else 100)
        rows = self._conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def query_anomalies(
        self,
        session_id: int | None = None,
        category: str | None = None,
        ed_telemetry_version: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Query recorded anomalies with optional session, category, and version filters."""
        clauses: list[str] = []
        params: list[object] = []

        if session_id is not None:
            clauses.append("a.session_id = ?")
            params.append(session_id)
        if category is not None:
            clauses.append("a.category = ?")
            params.append(category)
        if ed_telemetry_version is not None:
            clauses.append("s.ed_telemetry_version = ?")
            params.append(ed_telemetry_version)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = (
            "SELECT a.id, a.session_id, s.session_uuid, s.worker_name, "
            "s.ed_telemetry_version, a.observed_at, a.category, a.source_event_id, "
            "a.raw_hash, a.detail, a.raw_payload_json "
            "FROM diagnostic_anomalies a "
            "JOIN audit_sessions s ON s.session_id = a.session_id "
            f"{where_sql} ORDER BY a.id DESC LIMIT ?"
        )
        params.append(limit if limit > 0 else 100)
        rows = self._conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def get_summary(self) -> dict[str, Any]:
        """Return aggregate storage and row statistics for CLI `db status`."""
        sessions_row = self._conn.execute("SELECT COUNT(*) AS total FROM audit_sessions").fetchone()
        counts_row = self._conn.execute(
            "SELECT COALESCE(SUM(count), 0) AS total FROM hydrated_event_counts"
        ).fetchone()
        obs_row = self._conn.execute(
            "SELECT COUNT(*) AS total FROM hydrated_observations"
        ).fetchone()
        anomalies_row = self._conn.execute(
            "SELECT COUNT(*) AS total FROM diagnostic_anomalies"
        ).fetchone()
        latest_row = self._conn.execute(
            "SELECT ed_telemetry_version, started_at FROM audit_sessions "
            "ORDER BY session_id DESC LIMIT 1"
        ).fetchone()

        file_size = (
            self.db_path.stat().st_size
            if str(self.db_path) != ":memory:" and self.db_path.exists()
            else 0
        )

        return {
            "db_path": str(self.db_path),
            "file_size_bytes": file_size,
            "total_sessions": int(sessions_row["total"]) if sessions_row else 0,
            "total_event_counts": int(counts_row["total"]) if counts_row else 0,
            "total_observations": int(obs_row["total"]) if obs_row else 0,
            "total_anomalies": int(anomalies_row["total"]) if anomalies_row else 0,
            "latest_telemetry_version": (
                str(latest_row["ed_telemetry_version"]) if latest_row else None
            ),
            "latest_session_started_at": str(latest_row["started_at"]) if latest_row else None,
        }

    # ------------------------------------------------------------------ Update
    def close_session(
        self,
        session_id: int,
        exit_status: str = "clean",
        last_cursor_id: int | None = None,
    ) -> None:
        """Finalize an audit_sessions row with end timestamp, exit status, and cursor."""
        ended_at = datetime.now(UTC).isoformat()
        self._conn.execute(
            """
            UPDATE audit_sessions
            SET ended_at = ?, exit_status = ?, last_cursor_id = COALESCE(?, last_cursor_id)
            WHERE session_id = ?
            """,
            (ended_at, exit_status, last_cursor_id, session_id),
        )
        self._conn.commit()

    # ------------------------------------------------------------------ Delete
    def prune_sessions(
        self,
        older_than_days: int | None = None,
        ed_telemetry_version: str | None = None,
    ) -> int:
        """Delete matching sessions (cascading to event counts and anomalies)."""
        deleted = 0
        if older_than_days is not None and older_than_days >= 0:
            cutoff = (datetime.now(UTC) - timedelta(days=older_than_days)).isoformat()
            cur = self._conn.execute(
                "DELETE FROM audit_sessions WHERE started_at < ?",
                (cutoff,),
            )
            deleted += cur.rowcount if cur.rowcount > 0 else 0

        if ed_telemetry_version is not None:
            cur = self._conn.execute(
                "DELETE FROM audit_sessions WHERE ed_telemetry_version = ?",
                (ed_telemetry_version,),
            )
            deleted += cur.rowcount if cur.rowcount > 0 else 0

        self._conn.commit()
        return deleted

    def record_exobio_resolution(self, session_id: int, row: dict[str, Any]) -> None:
        """Insert one exobio Bayesian resolution snapshot (table created lazily)."""
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS exobio_bayesian_resolutions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL,
                event_name TEXT NOT NULL,
                event_timestamp TEXT,
                star_system TEXT,
                system_address INTEGER,
                regime TEXT NOT NULL,
                posterior REAL NOT NULL,
                halted INTEGER NOT NULL,
                evidence_updates INTEGER NOT NULL,
                priors_used TEXT,
                evidence_log_json TEXT,
                body_count INTEGER,
                scanned_count INTEGER NOT NULL,
                bio_bodies INTEGER NOT NULL,
                total_bio_signals INTEGER NOT NULL,
                exobio_scout_version TEXT NOT NULL,
                bayesian_pipeline_version TEXT NOT NULL,
                telemetry_version TEXT,
                recorded_at TEXT NOT NULL
            )
            """
        )
        self._conn.execute(
            """
            INSERT INTO exobio_bayesian_resolutions (
                session_id, event_name, event_timestamp, star_system, system_address,
                regime, posterior, halted, evidence_updates, priors_used,
                evidence_log_json, body_count, scanned_count, bio_bodies,
                total_bio_signals, exobio_scout_version, bayesian_pipeline_version,
                telemetry_version, recorded_at
            ) VALUES (
                :session_id, :event_name, :event_timestamp, :star_system, :system_address,
                :regime, :posterior, :halted, :evidence_updates, :priors_used,
                :evidence_log_json, :body_count, :scanned_count, :bio_bodies,
                :total_bio_signals, :exobio_scout_version, :bayesian_pipeline_version,
                :telemetry_version, :recorded_at
            )
            """,
            {"session_id": session_id, **row},
        )
        self._conn.commit()

    def record_reducer_variances(self, rows: list[tuple[Any, ...]]) -> None:
        """Insert audited reducer variance rows into diagnostics.db."""
        if not rows:
            return
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS reducer_variances (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ed_state_client_version TEXT NOT NULL,
                event_timestamp TEXT NOT NULL,
                event_name TEXT NOT NULL,
                reducer_name TEXT NOT NULL,
                property_name TEXT NOT NULL,
                candidate_value TEXT,
                reducer_value TEXT,
                has_variance INTEGER NOT NULL,
                variance_type TEXT,
                guard_context_json TEXT,
                recorded_at TEXT NOT NULL
            )
            """
        )
        self._conn.executemany(
            """
            INSERT INTO reducer_variances (
                ed_state_client_version, event_timestamp, event_name,
                reducer_name, property_name, candidate_value, reducer_value,
                has_variance, variance_type, guard_context_json, recorded_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        self._conn.commit()
