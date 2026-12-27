"""Regime port interface for FSM stages."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class Observation:
    """Single normalized evidence item extracted from an event."""

    regime: str
    field: str
    value: Any


class RegimePort(Protocol):
    """Port defining a discrete FSM regime and its observation extractor."""

    name: str
    allowed_next: tuple[str, ...]

    def can_enter(self, event: dict[str, Any]) -> bool: ...

    def extract_observations(self, event: dict[str, Any]) -> list[Observation]: ...
