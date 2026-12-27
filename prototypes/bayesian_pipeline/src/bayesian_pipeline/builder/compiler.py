"""Deterministic compiler validating Regimes + Bindings into a frozen PipelineSpec."""

from __future__ import annotations

from dataclasses import dataclass

from bayesian_pipeline.builder.binding_registry import BindingRegistry, EvidenceBinding
from bayesian_pipeline.builder.regime_registry import RegimeRegistry
from bayesian_pipeline.ports.regime import RegimePort


@dataclass(frozen=True)
class PipelineSpec:
    """Validated, immutable pipeline specification."""

    initial_regime: str
    regimes: dict[str, RegimePort]
    bindings: dict[tuple[str, str], EvidenceBinding]


def compile_pipeline(
    *,
    initial_regime: str,
    regime_registry: RegimeRegistry,
    binding_registry: BindingRegistry,
) -> PipelineSpec:
    """Validate FSM transitions and bindings, returning a frozen PipelineSpec."""
    regimes = regime_registry.all()
    if initial_regime not in regimes:
        raise ValueError(f"Initial regime {initial_regime!r} is not registered.")

    for rname, regime in regimes.items():
        for nxt in regime.allowed_next:
            if nxt not in regimes:
                raise ValueError(f"Regime {rname!r} references unknown next regime {nxt!r}.")

    bindings = binding_registry.all()
    for rname, fname in bindings:
        if rname not in regimes:
            raise ValueError(f"Binding ({rname!r}, {fname!r}) references unknown regime.")

    return PipelineSpec(
        initial_regime=initial_regime,
        regimes=regimes,
        bindings=bindings,
    )
