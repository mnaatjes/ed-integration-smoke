"""Gate 2: Pre-FSS stellar prior probability."""

from __future__ import annotations

from dataclasses import dataclass

from exobio_scout.history_store import calibrated_star_prior
from exobio_scout.rules import STAR_CLASS_BIO_PRIOR


@dataclass(frozen=True)
class Gate2Result:
    star_class: str
    body_count: int | None
    probability: float
    recommend_fss: bool


def run_gate2(
    star_class: str,
    body_count: int | None,
    min_threshold: float = 0.25,
) -> Gate2Result:
    """Compute pre-FSS probability of high-value biologicals."""
    sc = (star_class or "G").strip().upper()[:1]
    base = STAR_CLASS_BIO_PRIOR.get(sc, 0.20)
    prior = calibrated_star_prior(sc, base)
    if body_count is not None:
        if body_count >= 12:
            prior = min(0.95, prior * 1.25)
        elif body_count <= 3:
            prior = prior * 0.5
    return Gate2Result(
        star_class=sc,
        body_count=body_count,
        probability=round(prior, 3),
        recommend_fss=prior >= min_threshold,
    )
