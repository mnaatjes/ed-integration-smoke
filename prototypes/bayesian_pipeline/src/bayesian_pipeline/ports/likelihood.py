"""Likelihood source port for systematic prior injection."""

from __future__ import annotations

from typing import Any, Protocol


class LikelihoodSourcePort(Protocol):
    """Port for looking up empirical conditional probabilities."""

    name: str

    def lookup(self, key: Any) -> float | None: ...
