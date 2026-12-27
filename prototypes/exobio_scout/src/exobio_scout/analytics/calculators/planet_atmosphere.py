"""Calculator: Planetary properties vs atmosphere presence and atmosphere type."""

from __future__ import annotations

import sqlite3
from collections import Counter, defaultdict
from collections.abc import Callable
from typing import Any

from exobio_scout.analytics.ports import CalculationResult


class PlanetAtmosphereCalculator:
    """Correlate planet class, gravity, temp, and orbital position with atmosphere."""

    name = "planet_atmosphere_corr"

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
        class_total: Counter[str] = Counter()
        class_atmo: Counter[str] = Counter()
        atmo_sums: dict[tuple[str, str], list[float]] = defaultdict(
            lambda: [0.0, 0.0, 0.0, 0.0, 0.0]  # n, grav, temp, dist, sma
        )

        processed = 0
        cursor = conn.execute(
            "SELECT planet_class, atmosphere_type, gravity, surface_temp_k, "
            "distance_to_arrival, semi_major_axis FROM planets"
        )
        while True:
            rows = cursor.fetchmany(200_000)
            if not rows:
                break
            for pclass, atmo, grav, temp, dist, sma in rows:
                pc = str(pclass or "Unknown")
                class_total[pc] += 1
                has_atmo = bool(atmo and str(atmo) != "None")
                if has_atmo:
                    class_atmo[pc] += 1
                atmo_key = str(atmo) if has_atmo else "None"
                acc = atmo_sums[(pc, atmo_key)]
                acc[0] += 1.0
                if grav is not None:
                    acc[1] += float(grav)
                if temp is not None:
                    acc[2] += float(temp)
                if dist is not None:
                    acc[3] += float(dist)
                if sma is not None:
                    acc[4] += float(sma)
            processed += len(rows)
            if on_progress is not None:
                on_progress(processed, total_est)

        p_atmo_by_class = {
            pc: round(class_atmo[pc] / tot, 4) if tot else 0.0
            for pc, tot in class_total.items()
        }

        sorted_pairs = sorted(atmo_sums.items(), key=lambda kv: -kv[1][0])[:100]
        formatted: list[tuple[Any, ...]] = []
        for (pc, atmo_key), (n, g_sum, t_sum, d_sum, s_sum) in sorted_pairs:
            formatted.append(
                (
                    pc,
                    atmo_key,
                    int(n),
                    p_atmo_by_class.get(pc, 0.0),
                    round(g_sum / n, 3),
                    round(t_sum / n, 1),
                    round(d_sum / n, 1),
                    round(s_sum / n, 4),
                )
            )

        return CalculationResult(
            name=self.name,
            title="Planetary Properties vs Atmosphere Presence & Type",
            columns=(
                "planet_class",
                "atmosphere_type",
                "count",
                "p_class_has_atmo",
                "avg_gravity",
                "avg_temp_k",
                "avg_dist_ls",
                "avg_sma_au",
            ),
            rows=formatted,
            constants={"PLANET_ATMO_PROBABILITY": p_atmo_by_class},
            notes=(
                "Top 100 (planet_class, atmosphere_type) pairs with mean physical/orbital metrics."
            ),
        )
