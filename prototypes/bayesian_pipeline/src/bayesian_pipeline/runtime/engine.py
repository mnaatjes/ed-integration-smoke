"""Runtime engine executing a compiled PipelineSpec over event streams."""

from __future__ import annotations

from typing import Any

from bayesian_pipeline.builder.compiler import PipelineSpec
from bayesian_pipeline.ports.reducer import BeliefReducerPort
from bayesian_pipeline.runtime.reducer import SequentialBayesianReducer
from bayesian_pipeline.runtime.state import BeliefState


class PipelineEngine:
    """Executes a frozen PipelineSpec against incoming events."""

    def __init__(
        self,
        spec: PipelineSpec,
        *,
        reducer: BeliefReducerPort | None = None,
        initial_prior: float = 0.05,
    ) -> None:
        self.spec = spec
        self.reducer: BeliefReducerPort = reducer or SequentialBayesianReducer(
            base_rate=initial_prior
        )
        self.state = BeliefState(regime=spec.initial_regime, posterior=initial_prior)

    def process_event(self, event: dict[str, Any]) -> BeliefState:
        """Advance FSM regime if applicable, extract observations, and update BeliefState."""
        current_regime = self.spec.regimes[self.state.regime]
        for next_name in current_regime.allowed_next:
            candidate = self.spec.regimes[next_name]
            if candidate.can_enter(event):
                self.state = BeliefState(
                    regime=next_name,
                    posterior=self.state.posterior,
                    evidence_log=self.state.evidence_log,
                    halted=self.state.halted,
                )
                current_regime = candidate
                break

        for obs in current_regime.extract_observations(event):
            binding = self.spec.bindings.get((obs.regime, obs.field))
            if binding is None:
                continue
            key = binding.normalizer(obs.value) if binding.normalizer else obs.value
            likelihood = binding.source.lookup(key)
            if likelihood is not None:
                self.state = self.reducer.reduce(self.state, obs, likelihood)

        return self.state
