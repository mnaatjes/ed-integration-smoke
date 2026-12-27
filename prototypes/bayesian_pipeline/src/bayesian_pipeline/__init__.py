"""Generalized Event-Driven Sequential Bayesian Pipeline (ADR 0031)."""

from __future__ import annotations

from bayesian_pipeline.builder.binding_registry import BindingRegistry, DictLikelihoodAdapter
from bayesian_pipeline.builder.compiler import PipelineSpec, compile_pipeline
from bayesian_pipeline.builder.regime_registry import RegimeRegistry
from bayesian_pipeline.ports import (
    BeliefReducerPort,
    LikelihoodSourcePort,
    Observation,
    RegimePort,
)
from bayesian_pipeline.runtime import (
    BeliefState,
    EvidenceRecord,
    PipelineEngine,
    SequentialBayesianReducer,
)

__version__ = "0.1.0"

__all__ = [
    "BeliefReducerPort",
    "BeliefState",
    "BindingRegistry",
    "DictLikelihoodAdapter",
    "EvidenceRecord",
    "LikelihoodSourcePort",
    "Observation",
    "PipelineEngine",
    "PipelineSpec",
    "RegimePort",
    "RegimeRegistry",
    "SequentialBayesianReducer",
    "__version__",
    "compile_pipeline",
]
