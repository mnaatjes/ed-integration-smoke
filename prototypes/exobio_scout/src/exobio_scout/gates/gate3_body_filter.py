"""Gate 3: Live FSS body signal and species value filter."""

from __future__ import annotations

from dataclasses import dataclass

from exobio_scout.rules import SpeciesCandidate, match_species


@dataclass(frozen=True)
class Gate3BodyResult:
    body_name: str
    bio_signals: int
    candidates: list[SpeciesCandidate]


def run_gate3(
    *,
    body_name: str,
    bio_signals: int,
    planet_class: str,
    atmosphere: str,
    temp_k: float | None,
    gravity_g: float | None,
    landable: bool = True,
) -> Gate3BodyResult:
    """Filter species candidates matching a scanned body's physical properties."""
    candidates = (
        match_species(
            planet_class=planet_class,
            atmosphere=atmosphere,
            temp_k=temp_k,
            gravity_g=gravity_g,
            landable=landable,
        )
        if bio_signals > 0
        else []
    )
    return Gate3BodyResult(body_name=body_name, bio_signals=bio_signals, candidates=candidates)
