"""Regime registry for cataloging FSM regimes."""

from __future__ import annotations

from bayesian_pipeline.ports.regime import RegimePort


class RegimeRegistry:
    """Catalogs RegimePort instances and supports registration/deregistration."""

    def __init__(self) -> None:
        self._regimes: dict[str, RegimePort] = {}

    def register(self, regime: RegimePort) -> None:
        self._regimes[regime.name] = regime

    def deregister(self, name: str) -> bool:
        return self._regimes.pop(name, None) is not None

    def get(self, name: str) -> RegimePort | None:
        return self._regimes.get(name)

    def all(self) -> dict[str, RegimePort]:
        return dict(self._regimes)
