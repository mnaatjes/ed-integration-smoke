"""Evidence-to-Likelihood binding registry and DictLikelihoodAdapter."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from bayesian_pipeline.ports.likelihood import LikelihoodSourcePort


class DictLikelihoodAdapter:
    """Wraps a pure Python dict (e.g. priors/*.py) as a LikelihoodSourcePort."""

    def __init__(self, name: str, table: dict[Any, float]) -> None:
        self.name = name
        self._table = table

    def lookup(self, key: Any) -> float | None:
        val = self._table.get(key)
        return float(val) if val is not None else None


@dataclass(frozen=True)
class EvidenceBinding:
    """Binds (regime, event_field) to a LikelihoodSourcePort and optional normalizer."""

    regime: str
    field: str
    source: LikelihoodSourcePort
    normalizer: Callable[[Any], Any] | None = None


class BindingRegistry:
    """Reproducible registry of (regime, field) -> EvidenceBinding."""

    def __init__(self) -> None:
        self._bindings: dict[tuple[str, str], EvidenceBinding] = {}

    def bind(
        self,
        regime: str,
        field: str,
        source: LikelihoodSourcePort,
        *,
        normalizer: Callable[[Any], Any] | None = None,
    ) -> None:
        self._bindings[(regime, field)] = EvidenceBinding(
            regime=regime,
            field=field,
            source=source,
            normalizer=normalizer,
        )

    def unbind(self, regime: str, field: str) -> bool:
        return self._bindings.pop((regime, field), None) is not None

    def all(self) -> dict[tuple[str, str], EvidenceBinding]:
        return dict(self._bindings)
