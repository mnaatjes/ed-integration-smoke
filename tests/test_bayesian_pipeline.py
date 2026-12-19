"""Offline unit tests for bayesian_pipeline (ADR 0031)."""

from __future__ import annotations

from typing import Any

import pytest
from bayesian_pipeline import (
    BindingRegistry,
    DictLikelihoodAdapter,
    Observation,
    PipelineEngine,
    RegimeRegistry,
    compile_pipeline,
)


class _PreJumpRegime:
    name = "pre_jump"
    allowed_next: tuple[str, ...] = ("honked",)

    def can_enter(self, event: dict[str, Any]) -> bool:
        return event.get("event") == "FSDTarget"

    def extract_observations(self, event: dict[str, Any]) -> list[Observation]:
        if "StarClass" in event:
            return [Observation(regime=self.name, field="StarClass", value=event["StarClass"])]
        return []


class _HonkedRegime:
    name = "honked"
    allowed_next: tuple[str, ...] = ()

    def can_enter(self, event: dict[str, Any]) -> bool:
        return event.get("event") == "FSSDiscoveryScan"

    def extract_observations(self, event: dict[str, Any]) -> list[Observation]:
        if "BodyCount" in event:
            return [Observation(regime=self.name, field="BodyCount", value=event["BodyCount"])]
        return []


def test_compile_and_run_sequential_bayesian_pipeline() -> None:
    regimes = RegimeRegistry()
    regimes.register(_PreJumpRegime())
    regimes.register(_HonkedRegime())

    bindings = BindingRegistry()
    bindings.bind(
        "pre_jump",
        "StarClass",
        DictLikelihoodAdapter("star_prior", {"G": 0.059, "F": 0.0565}),
    )
    bindings.bind(
        "honked",
        "BodyCount",
        DictLikelihoodAdapter("body_count", {"01": 0.0, "12-20": 0.3436}),
        normalizer=lambda bc: "01" if bc <= 1 else "12-20",
    )

    spec = compile_pipeline(
        initial_regime="pre_jump",
        regime_registry=regimes,
        binding_registry=bindings,
    )
    engine = PipelineEngine(spec, initial_prior=0.05)

    s1 = engine.process_event({"event": "FSDTarget", "StarClass": "G"})
    assert s1.regime == "pre_jump"
    assert s1.posterior > 0.05
    assert len(s1.evidence_log) == 1

    s2 = engine.process_event({"event": "FSSDiscoveryScan", "BodyCount": 14})
    assert s2.regime == "honked"
    assert s2.posterior > s1.posterior
    assert len(s2.evidence_log) == 2


def test_hard_gate_halts_on_zero_likelihood() -> None:
    regimes = RegimeRegistry()
    regimes.register(_PreJumpRegime())
    regimes.register(_HonkedRegime())

    bindings = BindingRegistry()
    bindings.bind(
        "honked",
        "BodyCount",
        DictLikelihoodAdapter("body_count", {"01": 0.0}),
        normalizer=lambda bc: "01" if bc <= 1 else "12-20",
    )
    spec = compile_pipeline(
        initial_regime="pre_jump",
        regime_registry=regimes,
        binding_registry=bindings,
    )
    engine = PipelineEngine(spec, initial_prior=0.05)
    s = engine.process_event({"event": "FSSDiscoveryScan", "BodyCount": 1})
    assert s.posterior == 0.0
    assert s.halted is True


def test_compile_rejects_unknown_next_regime() -> None:
    class _BadRegime:
        name = "only"
        allowed_next: tuple[str, ...] = ("missing",)

        def can_enter(self, event: dict[str, Any]) -> bool:
            return True

        def extract_observations(self, event: dict[str, Any]) -> list[Observation]:
            return []

    regimes = RegimeRegistry()
    regimes.register(_BadRegime())
    with pytest.raises(ValueError, match="unknown next regime"):
        compile_pipeline(
            initial_regime="only",
            regime_registry=regimes,
            binding_registry=BindingRegistry(),
        )
