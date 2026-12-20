"""Port interfaces and result types for exobio_scout analytics."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class CalculationResult:
    """Standard output returned by a FrequencyCalculatorPort adapter."""

    name: str
    title: str
    columns: tuple[str, ...]
    rows: list[tuple[Any, ...]]
    constants: dict[str, Any] = field(default_factory=dict)
    notes: str = ""


class FrequencyCalculatorPort(Protocol):
    """Pluggable calculator adapter interface."""

    name: str

    def compute(
        self,
        conn: sqlite3.Connection,
        summary: dict[str, Any],
        on_progress: Callable[[int, int], None] | None = None,
    ) -> CalculationResult: ...
