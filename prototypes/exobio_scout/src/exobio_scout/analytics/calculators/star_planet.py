"""Calculator: StarType -> PlanetClass frequency distribution."""

from __future__ import annotations

import sqlite3
from collections import defaultdict
from collections.abc import Callable
from typing import Any

from exobio_scout.analytics.ports import CalculationResult


class StarToPlanetCalculator:
    """Compute planet class appearance rates per primary star type."""

    name = "star_to_planet"

    def compute(
        self,
        conn: sqlite3.Connection,
        summary: dict[str, Any],
        on_progress: Callable[[int, int], None] | None = None,
    ) -> CalculationResult:
        star_planet: dict[str, dict[str, int]] = summary.get("star_planet_counts") or {}
        rows: list[tuple[Any, ...]] = []
        dist_map: dict[str, dict[str, float]] = defaultdict(dict)

        for star_type, pcounts in sorted(
            star_planet.items(), key=lambda kv: -sum(kv[1].values())
        ):
            total = sum(pcounts.values())
            for pclass, count in sorted(pcounts.items(), key=lambda kv: -kv[1]):
                rate = round(count / total, 4) if total else 0.0
                dist_map[star_type][pclass] = rate
                rows.append((star_type, pclass, count, rate))

        return CalculationResult(
            name=self.name,
            title="Primary Star Type to Planet Class Distribution",
            columns=("primary_star_type", "planet_class", "planet_count", "p_planet_given_star"),
            rows=rows[:100],
            constants={"STAR_PLANET_DISTRIBUTION": dict(dist_map)},
            notes="Top 100 (star_type, planet_class) pairs in Markdown; full map in JSON/Python.",
        )
