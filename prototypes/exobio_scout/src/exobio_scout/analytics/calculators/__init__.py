"""Calculator registry supporting runtime registration and deregistration."""

from __future__ import annotations

from exobio_scout.analytics.calculators.atmosphere_bio import AtmosphereBioGenusCalculator
from exobio_scout.analytics.calculators.body_count_threshold import BodyCountThresholdCalculator
from exobio_scout.analytics.calculators.body_hierarchy import BodyHierarchyBioCalculator
from exobio_scout.analytics.calculators.planet_atmosphere import PlanetAtmosphereCalculator
from exobio_scout.analytics.calculators.planet_bio import PlanetBioGenusCalculator
from exobio_scout.analytics.calculators.star_bio import StarBioPriorCalculator
from exobio_scout.analytics.calculators.star_body_corr import StarBodyCorrelationCalculator
from exobio_scout.analytics.calculators.star_planet import StarToPlanetCalculator
from exobio_scout.analytics.ports import FrequencyCalculatorPort

CALCULATOR_REGISTRY: dict[str, FrequencyCalculatorPort] = {}


def register_calculator(calculator: FrequencyCalculatorPort) -> None:
    """Register a calculator adapter by its unique name."""
    CALCULATOR_REGISTRY[calculator.name] = calculator


def deregister_calculator(name: str) -> bool:
    """Remove a calculator adapter by name. Returns True if it existed."""
    return CALCULATOR_REGISTRY.pop(name, None) is not None


def get_calculators(
    *,
    only: list[str] | None = None,
    skip: list[str] | None = None,
) -> list[FrequencyCalculatorPort]:
    """Return active calculators filtered by optional allow/deny lists."""
    skip_set = set(skip or ())
    if only:
        return [
            CALCULATOR_REGISTRY[n]
            for n in only
            if n in CALCULATOR_REGISTRY and n not in skip_set
        ]
    return [c for n, c in CALCULATOR_REGISTRY.items() if n not in skip_set]


register_calculator(StarBioPriorCalculator())
register_calculator(StarToPlanetCalculator())
register_calculator(PlanetBioGenusCalculator())
register_calculator(PlanetAtmosphereCalculator())
register_calculator(AtmosphereBioGenusCalculator())
register_calculator(StarBodyCorrelationCalculator())
register_calculator(BodyHierarchyBioCalculator())
register_calculator(BodyCountThresholdCalculator())
