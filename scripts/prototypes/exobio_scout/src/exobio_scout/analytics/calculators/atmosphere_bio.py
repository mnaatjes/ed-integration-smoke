"""Calculator: Atmosphere type vs bio-signal count, multi-signal rate, and genus."""

from __future__ import annotations

import json
import sqlite3
from collections import Counter, defaultdict
from collections.abc import Callable
from typing import Any

from exobio_scout.analytics.ports import CalculationResult


class AtmosphereBioGenusCalculator:
    """Correlate atmosphere_type with bio_signals, multi-signal rate, and discrete genera."""

    name = "atmosphere_bio_genus"

    def compute(
        self,
        conn: sqlite3.Connection,
        summary: dict[str, Any],
        on_progress: Callable[[int, int], None] | None = None,
    ) -> CalculationResult:
        total_est = int(
            summary.get("planets_retained")
            or conn.execute("SELECT COUNT(*) FROM planets").fetchone()[0]
            or 1
        )
        atmo_total: Counter[str] = Counter()
        atmo_bio: Counter[str] = Counter()
        atmo_multi: Counter[str] = Counter()
        atmo_sigs: Counter[str] = Counter()
        atmo_genera: dict[str, Counter[str]] = defaultdict(Counter)

        processed = 0
        cursor = conn.execute("SELECT atmosphere_type, bio_signals, genuses_json FROM planets")
        while True:
            rows = cursor.fetchmany(200_000)
            if not rows:
                break
            for atmo, bio, g_json in rows:
                ak = str(atmo) if atmo and str(atmo) != "None" else "None"
                atmo_total[ak] += 1
                if bio and bio > 0:
                    b_int = int(bio)
                    atmo_bio[ak] += 1
                    atmo_sigs[ak] += b_int
                    if b_int >= 2:
                        atmo_multi[ak] += 1
                    if g_json:
                        try:
                            for g in json.loads(g_json):
                                atmo_genera[ak][str(g)] += 1
                        except Exception:
                            pass
            processed += len(rows)
            if on_progress is not None:
                on_progress(processed, total_est)

        formatted: list[tuple[Any, ...]] = []
        atmo_bio_rate: dict[str, float] = {}
        atmo_genus_map: dict[str, dict[str, int]] = {}

        for ak, tot in atmo_total.most_common():
            bp = atmo_bio[ak]
            mp = atmo_multi[ak]
            sigs = atmo_sigs[ak]
            p_bio = round(bp / tot, 4) if tot else 0.0
            p_multi = round(mp / bp, 4) if bp else 0.0
            avg_bio = round(sigs / bp, 2) if bp else 0.0
            atmo_bio_rate[ak] = p_bio
            top_g = atmo_genera[ak].most_common(3)
            atmo_genus_map[ak] = dict(atmo_genera[ak])
            top_g_str = ", ".join(f"{g}:{c}" for g, c in top_g) if top_g else "-"
            formatted.append((ak, tot, bp, p_bio, p_multi, avg_bio, top_g_str))

        return CalculationResult(
            name=self.name,
            title="Atmosphere Type to Bio-Signal & Genus Distribution",
            columns=(
                "atmosphere_type",
                "total_planets",
                "bio_planets",
                "p_bio_given_atmo",
                "p_multi_given_bio",
                "avg_bio_when_present",
                "top_genera",
            ),
            rows=formatted,
            constants={
                "ATMO_BIO_RATE": atmo_bio_rate,
                "ATMO_GENUS_COUNTS": atmo_genus_map,
            },
            notes="Empirical P(bio > 0 | atmosphere), multi-signal rate (>=2), and top genera.",
        )
