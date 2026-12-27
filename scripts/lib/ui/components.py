"""Reusable borderless Rich UI components and progress helpers."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from rich.console import Console
from rich.progress import BarColumn, Progress, SpinnerColumn, TaskProgressColumn, TextColumn
from rich.rule import Rule
from rich.table import Table

from scripts.lib.ui.theme import STATUS_TOKENS


def kv_table(rows: Sequence[tuple[str, str]], *, title: str | None = None) -> Table:
    """Build a borderless key-value table for clean SSH copy-paste."""
    table = Table(title=title, box=None, pad_edge=False, show_header=False, padding=(0, 2, 0, 0))
    table.add_column("Key", style="bold white", no_wrap=True)
    table.add_column("Value")
    for key, value in rows:
        table.add_row(key, value)
    return table


def section_rule(title: str) -> Rule:
    """Build a semantic section divider."""
    return Rule(title, style="accent")


def status_badge(level: Literal["ok", "warn", "err", "info"], text: str) -> str:
    """Format an ASCII status token with semantic Rich markup."""
    token = STATUS_TOKENS[level]
    return f"[{level}]{token}[/{level}] {text}"


def create_progress(console: Console, *, enabled: bool) -> Progress:
    """Create a single overall Progress bar disabled cleanly on non-TTY/plain/json."""
    return Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        TextColumn("[muted]{task.completed}/{task.total}[/muted]"),
        console=console,
        transient=True,
        disable=not enabled,
    )
