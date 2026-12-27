"""Calculator: Bio-signal frequency on planets (star-orbiting) vs moons (body-orbiting)."""

from __future__ import annotations

import sqlite3
from collections import Counter
from collections.abc import Callable
from typing import Any

from exobio_scout.analytics.ports import CalculationResult


def classify_body_hierarchy(name: str) -> str:
    """Classify a body as 'planet', 'moon', or 'sub_moon' from its ED hierarchical name."""
    parts = name.strip().split()
    trailing_lower = 0
    for token in reversed(parts):
        if len(token) == 1 and token.islower() and token.isalpha():
            trailing_lower += 1
        else:
            break
    if trailing_lower == 0:
        return "planet"
    if trailing_lower == 1:
        return "moon"
    return "sub_moon"


class BodyHierarchyBioCalculator:
    """Compare bio-signal occurrence and density across planets, moons, and sub-moons."""

    name = "body_hierarchy_bio"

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
        total_counts: Counter[str] = Counter()
        bio_counts: Counter[str] = Counter()
        multi_counts: Counter[str] = Counter()
        sig_sums: Counter[str] = Counter()

        processed = 0
        cursor = conn.execute("SELECT name, bio_signals FROM planets")
        while True:
            rows = cursor.fetchmany(200_000)
            if not rows:
                break
            for name, bio in rows:
                role = classify_body_hierarchy(str(name or ""))
                total_counts[role] += 1
                if bio and bio > 0:
                    b_int = int(bio)
                    bio_counts[role] += 1
                    sig_sums[role] += b_int
                    if b_int >= 2:
                        multi_counts[role] += 1
            processed += len(rows)
            if on_progress is not None:
                on_progress(processed, total_est)

        formatted: list[tuple[Any, ...]] = []
        rate_map: dict[str, float] = {}
        for role in ("planet", "moon", "sub_moon"):
            tot = total_counts[role]
            bp = bio_counts[role]
            mp = multi_counts[role]
            sigs = sig_sums[role]
            p_bio = round(bp / tot, 4) if tot else 0.0
            p_multi = round(mp / bp, 4) if bp else 0.0
            avg_bio = round(sigs / bp, 2) if bp else 0.0
            rate_map[role] = p_bio
            formatted.append((role, tot, bp, p_bio, p_multi, sigs, avg_bio))

        return CalculationResult(
            name=self.name,
            title="Body Hierarchy (Planet vs Moon) Bio-Signal Frequency",
            columns=(
                "hierarchy_role",
                "total_bodies",
                "bio_bodies",
                "p_bio_body",
                "p_multi_given_bio",
                "total_bio_signals",
                "avg_bio_when_present",
            ),
            rows=formatted,
            constants={"HIERARCHY_BIO_RATE": rate_map},
            notes="Classified via ED naming hierarchy (trailing lowercase tokens).",
        )
