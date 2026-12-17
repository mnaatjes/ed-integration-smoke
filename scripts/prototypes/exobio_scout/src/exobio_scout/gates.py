"""Modular staged gates for exobio_scout."""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

from exobio_scout.history_store import calibrated_star_prior
from exobio_scout.rules import STAR_CLASS_BIO_PRIOR, SpeciesCandidate, match_species

EDSM_SYSTEM_URL = "https://www.edsm.net/api-v1/system"
EDSM_BODIES_URL = "https://www.edsm.net/api-v1/system/bodies"


@dataclass(frozen=True)
class Gate1Result:
    system_name: str
    is_known: bool
    primary_star_type: str | None
    known_body_count: int


@dataclass(frozen=True)
class Gate2Result:
    star_class: str
    body_count: int | None
    probability: float
    recommend_fss: bool


@dataclass(frozen=True)
class Gate3BodyResult:
    body_name: str
    bio_signals: int
    candidates: list[SpeciesCandidate]


def gate1_check_system(system_name: str) -> Gate1Result:
    """Gate 1: Check EDSM for prior discovery and known body count."""
    is_known = False
    star_type: str | None = None
    body_count = 0
    try:
        q = urllib.parse.urlencode({"systemName": system_name, "showPrimaryStar": 1})
        req = urllib.request.Request(f"{EDSM_SYSTEM_URL}?{q}", headers={"User-Agent": "exobio-scout/0.1.0"})
        data = json.loads(urllib.request.urlopen(req, timeout=8.0).read().decode("utf-8"))
        if isinstance(data, dict) and data.get("name"):
            is_known = True
            star_type = (data.get("primaryStar") or {}).get("type")
    except Exception:
        pass
    if is_known:
        try:
            q = urllib.parse.urlencode({"systemName": system_name})
            req = urllib.request.Request(f"{EDSM_BODIES_URL}?{q}", headers={"User-Agent": "exobio-scout/0.1.0"})
            bdata = json.loads(urllib.request.urlopen(req, timeout=8.0).read().decode("utf-8"))
            if isinstance(bdata, dict) and isinstance(bdata.get("bodies"), list):
                body_count = len(bdata["bodies"])
        except Exception:
            pass
    return Gate1Result(
        system_name=system_name,
        is_known=is_known,
        primary_star_type=star_type,
        known_body_count=body_count,
    )


def gate2_pre_fss_prior(
    star_class: str,
    body_count: int | None,
    min_threshold: float = 0.25,
) -> Gate2Result:
    """Gate 2: Compute pre-FSS probability of high-value biologicals."""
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


def gate3_filter_body(
    *,
    body_name: str,
    bio_signals: int,
    planet_class: str,
    atmosphere: str,
    temp_k: float | None,
    gravity_g: float | None,
    landable: bool = True,
) -> Gate3BodyResult:
    """Gate 3: Match FSS-scanned body properties against exobiology species catalog."""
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
