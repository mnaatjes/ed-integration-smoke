"""Calculator: Primary star characteristics vs system body_count correlation."""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from collections.abc import Callable
from typing import Any

from exobio_scout.analytics.ports import CalculationResult


def _pearson(xs: list[float], ys: list[float]) -> float:
    n = len(xs)
    if n < 2:
        return 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True))
    den = (sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys)) ** 0.5
    return round(num / den, 4) if den > 0 else 0.0


class StarBodyCorrelationCalculator:
    """Evaluate correlation between primary star properties and system body_count."""

    name = "star_body_corr"

    def compute(
        self,
        conn: sqlite3.Connection,
        summary: dict[str, Any],
        on_progress: Callable[[int, int], None] | None = None,
    ) -> CalculationResult:
        total_est = int(
            summary.get("systems_processed")
            or conn.execute("SELECT COUNT(*) FROM systems").fetchone()[0]
            or 1
        )
        # (star_type, luminosity) -> [n, sum_bodies, sum_mass, sum_temp]
        groups: dict[tuple[str, str], list[float]] = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])
        masses: list[float] = []
        mass_bodies: list[float] = []
        temps: list[float] = []
        temp_bodies: list[float] = []

        processed = 0
        cursor = conn.execute(
            "SELECT primary_star_type, luminosity, solar_masses, star_temp_k, body_count "
            "FROM systems"
        )
        while True:
            rows = cursor.fetchmany(100_000)
            if not rows:
                break
            for st, lum, mass, temp, bc in rows:
                if bc is not None:
                    key = (str(st or "Unknown"), str(lum or "Unknown"))
                    acc = groups[key]
                    acc[0] += 1.0
                    acc[1] += float(bc)
                    if mass is not None:
                        acc[2] += float(mass)
                        masses.append(float(mass))
                        mass_bodies.append(float(bc))
                    if temp is not None:
                        acc[3] += float(temp)
                        temps.append(float(temp))
                        temp_bodies.append(float(bc))
            processed += len(rows)
            if on_progress is not None:
                on_progress(processed, total_est)

        r_mass = _pearson(masses, mass_bodies)
        r_temp = _pearson(temps, temp_bodies)

        sorted_groups = sorted(groups.items(), key=lambda kv: -kv[1][0])[:60]
        formatted: list[tuple[Any, ...]] = []
        avg_bodies_by_star: dict[str, float] = {}
        for (st, lum), (n, b_sum, m_sum, t_sum) in sorted_groups:
            avg_b = round(b_sum / n, 2)
            if st not in avg_bodies_by_star:
                avg_bodies_by_star[st] = avg_b
            formatted.append((st, lum, int(n), avg_b, round(m_sum / n, 3), round(t_sum / n, 1)))

        return CalculationResult(
            name=self.name,
            title="Primary Star Characteristics vs System Body Count",
            columns=(
                "primary_star_type",
                "luminosity",
                "systems",
                "avg_body_count",
                "avg_solar_masses",
                "avg_star_temp_k",
            ),
            rows=formatted,
            constants={
                "STAR_BODY_CORRELATIONS": {
                    "pearson_solar_masses_vs_body_count": r_mass,
                    "pearson_star_temp_vs_body_count": r_temp,
                },
                "AVG_BODY_COUNT_BY_STAR": avg_bodies_by_star,
            },
            notes=(
                f"Global Pearson r: solar_masses vs body_count = {r_mass}, "
                f"star_temp_k vs body_count = {r_temp}."
            ),
        )
