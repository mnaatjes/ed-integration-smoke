"""Console factory and output-mode resolution with NO_COLOR and TTY support."""

from __future__ import annotations

import os
from enum import StrEnum
from typing import TextIO

from rich.console import Console

from scripts.lib.ui.theme import WORKBENCH_THEME


class OutputMode(StrEnum):
    """Supported CLI output modes."""

    RICH = "rich"
    PLAIN = "plain"
    JSON = "json"
    QUIET = "quiet"


def resolve_output_mode(
    *,
    json_flag: bool = False,
    plain_flag: bool = False,
    quiet_flag: bool = False,
) -> OutputMode:
    """Resolve mutually exclusive output mode flags with deterministic precedence."""
    if json_flag:
        return OutputMode.JSON
    if plain_flag:
        return OutputMode.PLAIN
    if quiet_flag:
        return OutputMode.QUIET
    return OutputMode.RICH


def create_console(
    *,
    no_color: bool = False,
    stderr: bool = False,
    file: TextIO | None = None,
) -> Console:
    """Create a Rich Console honoring NO_COLOR, TERM=dumb, --no-color, and TTY state."""
    term_dumb = os.environ.get("TERM", "").lower() == "dumb"
    effective_no_color: bool | None = True if (no_color or term_dumb) else None
    return Console(
        theme=WORKBENCH_THEME,
        no_color=effective_no_color,
        stderr=stderr,
        file=file,
    )
