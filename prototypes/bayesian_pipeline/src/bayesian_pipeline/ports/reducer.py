"""Belief reducer port."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

from bayesian_pipeline.ports.regime import Observation

if TYPE_CHECKING:
    from bayesian_pipeline.runtime.state import BeliefState


class BeliefReducerPort(Protocol):
    """Pure-functional port for updating BeliefState from an Observation."""

    def reduce(
        self,
        state: BeliefState,
        observation: Observation,
        likelihood: float,
    ) -> BeliefState: ...
