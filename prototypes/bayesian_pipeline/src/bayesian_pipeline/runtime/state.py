"""Immutable BeliefState for Sequential Bayesian Updating."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class EvidenceRecord:
    """Audit record of a single Bayesian update."""

    regime: str
    field: str
    value: Any
    likelihood: float
    posterior_before: float
    posterior_after: float


@dataclass(frozen=True)
class BeliefState:
    """Immutable belief state across FSM regimes."""

    regime: str
    posterior: float = 0.05
    evidence_log: tuple[EvidenceRecord, ...] = field(default_factory=tuple)
    halted: bool = False
