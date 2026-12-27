"""Modular staged gates for exobio_scout."""

from __future__ import annotations

from exobio_scout.gates.gate1_discovery import run_gate1
from exobio_scout.gates.gate2_pre_fss import Gate2Result, run_gate2
from exobio_scout.gates.gate3_body_filter import Gate3BodyResult, run_gate3

__all__ = [
    "Gate2Result",
    "Gate3BodyResult",
    "run_gate1",
    "run_gate2",
    "run_gate3",
]
