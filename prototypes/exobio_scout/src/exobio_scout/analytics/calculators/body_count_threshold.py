"""Calculator: System body_count thresholds vs bio-signal occurrence."""

from __future__ import annotations

import sqlite3
from collections import Counter
from collections.abc import Callable
from typing import Any

from exobio_scout.analytics.ports import CalculationResult


def _bucket_label(body_count: int) -> str:
    if body_count <= 1:
        return "01"
    if body_count <= 3:
        return "02-03"
    if body_count <= 6:
        return "04-06"
    if body_count <= 11:
        return "07-11"
    if body_count <= 20:
        return "12-20"
    if body_count <= 35:
        return "21-35"
    return "36+"


class BodyCountThresholdCalculator:
    """Evaluate P(bio_system | body_count_bucket) to test pre-FSS body_count thresholds."""

    name = "body_count_threshold"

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

        bucket_sys: Counter[str] = Counter()
        bucket_bio_sys: Counter[str] = Counter()
        bucket_bio_bodies: Counter[str] = Counter()
        bucket_sigs: Counter[str] = Counter()

        s_cursor = conn.execute("SELECT id64, body_count FROM systems")
        while True:
            s_rows = s_cursor.fetchmany(100_000)
            if not s_rows:
                break
            for sys_id, bc in s_rows:
                if bc is None:
                    continue
                b_label = _bucket_label(int(bc))
                bucket_sys[b_label] += 1
                entry = bio_map.get(sys_id)
                if entry is not None:
                    bucket_bio_sys[b_label] += 1
                    bucket_bio_bodies[b_label] += entry[0]
                    bucket_sigs[b_label] += entry[1]
            processed += len(s_rows)
            if on_progress is not None:
                on_progress(processed, total_work or processed)

        order = ("01", "02-03", "04-06", "07-11", "12-20", "21-35", "36+")
        formatted: list[tuple[Any, ...]] = []
        rate_map: dict[str, float] = {}
        for b_label in order:
            tot = bucket_sys[b_label]
            bs = bucket_bio_sys[b_label]
            bb = bucket_bio_bodies[b_label]
            sigs = bucket_sigs[b_label]
            p_bio = round(bs / tot, 4) if tot else 0.0
            avg_sigs = round(sigs / bs, 2) if bs else 0.0
            rate_map[b_label] = p_bio
            formatted.append((b_label, tot, bs, p_bio, bb, sigs, avg_sigs))

        return CalculationResult(
            name=self.name,
            title="System Body Count Thresholds vs Bio-Signal Occurrence",
            columns=(
                "body_count_bucket",
                "total_systems",
                "bio_systems",
                "p_bio_system",
                "bio_bodies",
                "total_bio_signals",
                "avg_signals_per_bio_sys",
            ),
            rows=formatted,
            constants={"BODY_COUNT_BIO_RATE": rate_map},
            notes="Empirical P(bio_system | body_count_bucket) for Gate 2 threshold calibration.",
        )
