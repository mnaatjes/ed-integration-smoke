"""SQLite historical training and calibration store for exobio_scout."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

DEFAULT_EXOBIO_DB = Path("data/edsm/exobio_history.db")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS system_observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    observed_at TEXT NOT NULL,
    tool_version TEXT NOT NULL,
    system_name TEXT NOT NULL,
    star_class TEXT,
    body_count INTEGER,
    is_known_edsm INTEGER NOT NULL,
    pre_fss_prob REAL NOT NULL,
    bio_bodies_found INTEGER NOT NULL DEFAULT 0,
    max_species_value_cr INTEGER NOT NULL DEFAULT 0,
    payload_json TEXT NOT NULL
);
"""


def record_observation(
    *,
    tool_version: str,
    system_name: str,
    star_class: str | None,
    body_count: int | None,
    is_known_edsm: bool,
    pre_fss_prob: float,
    bio_bodies_found: int = 0,
    max_species_value_cr: int = 0,
    payload: dict[str, Any] | None = None,
    db_path: Path = DEFAULT_EXOBIO_DB,
) -> int:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute(SCHEMA_SQL)
        cur = conn.execute(
            """
            INSERT INTO system_observations (
                observed_at, tool_version, system_name, star_class,
                body_count, is_known_edsm, pre_fss_prob,
                bio_bodies_found, max_species_value_cr, payload_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                datetime.now(UTC).isoformat(),
                tool_version,
                system_name,
                star_class,
                body_count,
                1 if is_known_edsm else 0,
                round(pre_fss_prob, 4),
                bio_bodies_found,
                max_species_value_cr,
                json.dumps(payload or {}),
            ),
        )
        return int(cur.lastrowid or 0)


def calibrated_star_prior(star_class: str, default_prior: float, db_path: Path = DEFAULT_EXOBIO_DB) -> float:
    """Blend empirical DB outcomes with authoritative prior when >= 5 observations exist."""
    if not db_path.exists():
        return default_prior
    try:
        with sqlite3.connect(db_path) as conn:
            row = conn.execute(
                """
                SELECT COUNT(*), SUM(CASE WHEN bio_bodies_found > 0 THEN 1 ELSE 0 END)
                FROM system_observations
                WHERE star_class = ?
                """,
                (star_class,),
            ).fetchone()
        total, hits = (row[0] or 0), (row[1] or 0)
        if total >= 5:
            return round((hits + 2.0 * default_prior) / (total + 2.0), 4)
    except Exception:
        pass
    return default_prior
