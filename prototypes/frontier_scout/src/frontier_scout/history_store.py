"""SQLite historical store for Frontier Scout search runs."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

DEFAULT_HISTORY_DB = Path("data/edsm/frontier_history.db")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS search_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_at TEXT NOT NULL,
    tool_version TEXT NOT NULL,
    origin_system TEXT NOT NULL,
    radius INTEGER NOT NULL,
    steps_requested INTEGER NOT NULL,
    steps_completed INTEGER NOT NULL,
    beam_k INTEGER NOT NULL,
    target_density REAL NOT NULL,
    all_y INTEGER NOT NULL,
    target_system TEXT NOT NULL,
    target_dist_ly REAL NOT NULL,
    target_density_mly3 REAL,
    carrier_hops INTEGER NOT NULL,
    payload_json TEXT NOT NULL
);
"""


def record_search_run(
    *,
    tool_version: str,
    origin_system: str,
    radius: int,
    steps_requested: int,
    steps_completed: int,
    beam_k: int,
    target_density: float,
    all_y: bool,
    target_system: str,
    target_dist_ly: float,
    target_density_mly3: float | None,
    carrier_hops: int,
    payload: dict[str, Any],
    db_path: Path = DEFAULT_HISTORY_DB,
) -> int:
    """Insert a completed search run into SQLite and return its row id."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute(SCHEMA_SQL)
        cur = conn.execute(
            """
            INSERT INTO search_runs (
                run_at, tool_version, origin_system, radius,
                steps_requested, steps_completed, beam_k, target_density,
                all_y, target_system, target_dist_ly, target_density_mly3,
                carrier_hops, payload_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                datetime.now(UTC).isoformat(),
                tool_version,
                origin_system,
                radius,
                steps_requested,
                steps_completed,
                beam_k,
                target_density,
                1 if all_y else 0,
                target_system,
                round(target_dist_ly, 2),
                target_density_mly3,
                carrier_hops,
                json.dumps(payload),
            ),
        )
        return int(cur.lastrowid or 0)
