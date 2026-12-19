"""Pure-functional Sequential Bayesian BeliefReducer."""

from __future__ import annotations

from bayesian_pipeline.ports.regime import Observation
from bayesian_pipeline.runtime.state import BeliefState, EvidenceRecord


class SequentialBayesianReducer:
    """Updates BeliefState via hard-gating (0.0) or likelihood-ratio odds update."""

    def __init__(self, *, base_rate: float = 0.05) -> None:
        self.base_rate = max(1e-6, min(0.99, base_rate))

    def reduce(
        self,
        state: BeliefState,
        observation: Observation,
        likelihood: float,
    ) -> BeliefState:
        if state.halted:
            return state
        if likelihood <= 0.0:
            rec = EvidenceRecord(
                regime=observation.regime,
                field=observation.field,
                value=observation.value,
                likelihood=0.0,
                posterior_before=state.posterior,
                posterior_after=0.0,
            )
            return BeliefState(
                regime=state.regime,
                posterior=0.0,
                evidence_log=(*state.evidence_log, rec),
                halted=True,
            )

        p = max(1e-6, min(0.99, state.posterior))
        odds = p / (1.0 - p)
        lr = likelihood / self.base_rate
        new_odds = odds * lr
        new_p = round(min(0.99, new_odds / (1.0 + new_odds)), 4)

        rec = EvidenceRecord(
            regime=observation.regime,
            field=observation.field,
            value=observation.value,
            likelihood=likelihood,
            posterior_before=state.posterior,
            posterior_after=new_p,
        )
        return BeliefState(
            regime=state.regime,
            posterior=new_p,
            evidence_log=(*state.evidence_log, rec),
            halted=False,
        )
