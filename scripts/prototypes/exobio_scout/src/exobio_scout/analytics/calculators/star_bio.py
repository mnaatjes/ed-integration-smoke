"""Calculator: P(Bio > 0 | StarType) and expected bio bodies per primary star type."""

from __future__ import annotations

import sqlite3
from collections import Counter
from collections.abc import Callable
from typing import Any

from exobio_scout.analytics.ports import CalculationResult


class StarBioPriorCalculator:
    """Compute empirical bio-signal priors grouped by primary star type."""

    name = "star_bio_prior"

    def compute(
        self,
        conn: sqlite3.Connection,
        summary: dict[str, Any],
        on_progress: Callable[[int, int], None] | None = None,
    ) -> CalculationResult:
        total_sys_est = int(
            summary.get("systems_processed")
            or conn.execute("SELECT COUNT(*) FROM systems").fetchone()[0]
            or 1
        )
        total_planet_est = int(summary.get("planets_retained") or 0)
        total_work = total_sys_est + total_planet_est
        total_systems: Counter[str] = Counter()
        bio_systems: Counter[str] = Counter()
        bio_bodies: Counter[str] = Counter()
        total_sigs: Counter[str] = Counter()

        processed = 0
        bio_map: dict[int, list[int]] = {}
        p_cursor = conn.execute("SELECT system_id64, bio_signals FROM planets")
        while True:
            p_rows = p_cursor.fetchmany(200_000)
            if not p_rows:
                break
            for sys_id, bio in p_rows:
                if bio and bio > 0:
                    entry = bio_map.get(sys_id)
                    if entry is None:
                        bio_map[sys_id] = [1, int(bio)]
                    else:
                        entry[0] += 1
                        entry[1] += int(bio)
            processed += len(p_rows)
            if on_progress is not None:
                on_progress(processed, total_work or processed)

        cursor = conn.execute("SELECT id64, primary_star_type FROM systems")
        while True:
            rows = cursor.fetchmany(100_000)
            if not rows:
                break
            for sys_id, star_type in rows:
                st = str(star_type or "Unknown")
                total_systems[st] += 1
                entry = bio_map.get(sys_id)
                if entry is not None:
                    bio_systems[st] += 1
                    bio_bodies[st] += entry[0]
                    total_sigs[st] += entry[1]
            processed += len(rows)
            if on_progress is not None:
                on_progress(processed, total_work or processed)

        formatted: list[tuple[Any, ...]] = []
        prior_map: dict[str, float] = {}
        for st, t_sys in total_systems.most_common():
            b_sys = bio_systems[st]
            p_bio = round(b_sys / t_sys, 4) if t_sys else 0.0
            prior_map[st] = p_bio
            formatted.append((st, t_sys, b_sys, p_bio, bio_bodies[st], total_sigs[st]))

        return CalculationResult(
            name=self.name,
            title="Primary Star Type to Bio-Signal Prior",
            columns=(
                "primary_star_type",
                "total_systems",
                "bio_systems",
                "p_bio_system",
                "bio_bodies",
                "total_bio_signals",
            ),
            rows=formatted,
            constants={"EMPIRICAL_STAR_BIO_PRIOR": prior_map},
            notes="Empirical P(system has >=1 bio body | primary_star_type).",
        )
