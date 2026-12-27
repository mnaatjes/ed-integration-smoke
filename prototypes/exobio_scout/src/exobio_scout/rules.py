"""Authoritative Elite Dangerous exobiology rules, star priors, and species payouts."""

from __future__ import annotations

from dataclasses import dataclass

# Empirical baseline P(high-value bio body in system) by primary StarClass
STAR_CLASS_BIO_PRIOR: dict[str, float] = {
    "A": 0.42,
    "F": 0.48,
    "G": 0.44,
    "K": 0.38,
    "M": 0.24,
    "B": 0.28,
    "O": 0.22,
    "L": 0.08,
    "T": 0.04,
    "Y": 0.02,
}


@dataclass(frozen=True)
class SpeciesCandidate:
    genus: str
    species: str
    base_value_cr: int
    first_footfall_cr: int
    planet_classes: tuple[str, ...]
    atmospheres: tuple[str, ...]
    min_temp_k: float
    max_temp_k: float
    max_gravity_g: float


SPECIES_CATALOG: tuple[SpeciesCandidate, ...] = (
    SpeciesCandidate(
        genus="Stratum",
        species="Stratum Tectonicas",
        base_value_cr=19_010_800,
        first_footfall_cr=95_054_000,
        planet_classes=("High metal content body", "Rocky body"),
        atmospheres=("CarbonDioxide", "SulphurDioxide", "Ammonia", "Water", "Oxygen"),
        min_temp_k=165.0,
        max_temp_k=500.0,
        max_gravity_g=2.7,
    ),
    SpeciesCandidate(
        genus="Clypeus",
        species="Clypeus Speculumi",
        base_value_cr=16_202_800,
        first_footfall_cr=81_014_000,
        planet_classes=("Rocky body", "High metal content body"),
        atmospheres=("CarbonDioxide", "Water"),
        min_temp_k=190.0,
        max_temp_k=250.0,
        max_gravity_g=0.27,
    ),
    SpeciesCandidate(
        genus="Fonticulua",
        species="Fonticulua Fluctus",
        base_value_cr=20_000_000,
        first_footfall_cr=100_000_000,
        planet_classes=("Icy body", "Rocky ice body"),
        atmospheres=("Oxygen", "Neon", "Nitrogen", "Argon", "Methane"),
        min_temp_k=50.0,
        max_temp_k=150.0,
        max_gravity_g=0.27,
    ),
    SpeciesCandidate(
        genus="Tussock",
        species="Tussock Stigmasis",
        base_value_cr=19_010_800,
        first_footfall_cr=95_054_000,
        planet_classes=("Rocky body", "High metal content body"),
        atmospheres=("SulphurDioxide", "CarbonDioxide"),
        min_temp_k=140.0,
        max_temp_k=260.0,
        max_gravity_g=0.27,
    ),
    SpeciesCandidate(
        genus="Bacterium",
        species="Bacterium Informem",
        base_value_cr=8_418_000,
        first_footfall_cr=42_090_000,
        planet_classes=("Icy body", "Rocky ice body", "Rocky body", "High metal content body"),
        atmospheres=("Nitrogen", "Methane", "Argon", "CarbonDioxide", "Ammonia"),
        min_temp_k=50.0,
        max_temp_k=400.0,
        max_gravity_g=2.7,
    ),
)


def match_species(
    *,
    planet_class: str,
    atmosphere: str,
    temp_k: float | None,
    gravity_g: float | None,
    landable: bool = True,
) -> list[SpeciesCandidate]:
    """Filter authoritative species candidates matching a scanned planet's properties."""
    if not landable:
        return []
    matches: list[SpeciesCandidate] = []
    for sp in SPECIES_CATALOG:
        if planet_class and sp.planet_classes and planet_class not in sp.planet_classes:
            continue
        if atmosphere and sp.atmospheres and not any(a.lower() in atmosphere.lower() for a in sp.atmospheres):
            continue
        if temp_k is not None and not (sp.min_temp_k <= temp_k <= sp.max_temp_k):
            continue
        if gravity_g is not None and gravity_g > sp.max_gravity_g:
            continue
        matches.append(sp)
    matches.sort(key=lambda s: -s.base_value_cr)
    return matches
