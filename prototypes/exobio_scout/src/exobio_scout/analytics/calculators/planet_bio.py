"""Calculator: PlanetClass -> bio-signal occurrence and genus counts."""

from __future__ import annotations

import sqlite3
from collections import Counter
from collections.abc import Callable
from typing import Any

from exobio_scout.analytics.ports import CalculationResult


class PlanetBioGenusCalculator:
    """Compute bio-signal occurrence rates grouped by planet class."""

    name = "planet_bio_genus"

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
        total_planets: Counter[str] = Counter()
        bio_planets: Counter[str] = Counter()
        total_sigs: Counter[str] = Counter()

        processed = 0
        cursor = conn.execute("SELECT planet_class, bio_signals FROM planets")
        while True:
            rows = cursor.fetchmany(200_000)
            if not rows:
                break
            for pclass, bio in rows:
                pc = str(pclass or "Unknown")
                total_planets[pc] += 1
                if bio and bio > 0:
                    bio_planets[pc] += 1
                    total_sigs[pc] += int(bio)
            processed += len(rows)
            if on_progress is not None:
                on_progress(processed, total_est)

        formatted: list[tuple[Any, ...]] = []
        rate_map: dict[str, float] = {}
        for pc, total_p in total_planets.most_common():
            bio_p = bio_planets[pc]
            sigs = total_sigs[pc]
            rate = round(bio_p / total_p, 4) if total_p else 0.0
            avg_bio = round(sigs / bio_p, 2) if bio_p else 0.0
            rate_map[pc] = rate
            formatted.append((pc, total_p, bio_p, rate, sigs, avg_bio))

        return CalculationResult(
            name=self.name,
            title="Planet Class to Bio-Signal Occurrence",
            columns=(
                "planet_class",
                "total_planets",
                "bio_planets",
                "p_bio_planet",
                "total_bio_signals",
                "avg_bio_when_present",
            ),
            rows=formatted,
            constants={"PLANET_BIO_RATE": rate_map},
            notes="Empirical P(planet has >=1 bio signal | planet_class).",
        )
