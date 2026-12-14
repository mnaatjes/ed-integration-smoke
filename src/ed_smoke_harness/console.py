"""Borderless Rich console styling and live Logfmt highlighting for ed-smoke-session."""

from __future__ import annotations

import re
import shlex
from collections.abc import Sequence

from rich.console import Console
from rich.rule import Rule
from rich.table import Table
from rich.text import Text

from ed_smoke_harness.preflight import PreflightResult
from ed_smoke_harness.registry import WorkerSpec

_WORKER_PALETTE: tuple[str, ...] = (
    "green",
    "magenta",
    "bright_cyan",
    "yellow",
    "bright_blue",
)

_LEVEL_STYLES: dict[str, str] = {
    "DEBUG": "dim magenta",
    "INFO": "cyan",
    "WARN": "bold yellow",
    "ERROR": "bold red",
}

_LOGFMT_HEADER_RE = re.compile(
    r"^(?P<ts>\d{2}:\d{2}:\d{2})\s+"
    r"(?P<level>DEBUG|INFO|WARN|ERROR)\s+"
    r"\[(?P<worker>[a-zA-Z][a-zA-Z0-9_-]*)\]\s+"
    r"(?P<event>[a-z][a-z0-9_]*)"
    r"(?P<rest>.*)$"
)


def worker_color(worker_name: str) -> str:
    """Return a deterministic accent color for a worker name."""
    if worker_name == "supervisor":
        return "bold blue"
    idx = sum(ord(ch) for ch in worker_name) % len(_WORKER_PALETTE)
    return _WORKER_PALETTE[idx]


def render_preflight(console: Console, result: PreflightResult) -> None:
    """Render a clean, borderless preflight section with semantic highlighting."""
    status_style = "bold green" if result.ok else "bold red"
    status_label = "PASS" if result.ok else "FAIL"

    header = Text()
    header.append(f"[PREFLIGHT {status_label}] ", style=status_style)
    header.append("Target: ", style="dim")
    header.append(result.base_url, style="bold white")
    console.print(header)

    table = Table(box=None, show_header=False, pad_edge=False, padding=(0, 2, 0, 2))
    table.add_column("key", style="dim cyan", width=13)
    table.add_column("val")

    ver_text = Text()
    ver_text.append("observed=", style="dim")
    ver_ok = result.observed_version == result.expected_version
    ver_text.append(
        result.observed_version or "N/A",
        style="bold green" if ver_ok else "bold red",
    )
    ver_text.append("  |  ", style="dim")
    ver_text.append("expected=", style="dim")
    ver_text.append(result.expected_version, style="white")
    table.add_row("Version", ver_text)

    health_text = Text()
    health_text.append("db.ok=", style="dim")
    health_text.append(
        str(result.db_ok),
        style="green" if result.db_ok else "bold red",
    )
    health_text.append("  |  ", style="dim")
    health_text.append("journal_dir.configured=", style="dim")
    health_text.append(
        str(result.journal_dir_configured),
        style="green" if result.journal_dir_configured else "bold red",
    )
    table.add_row("Health", health_text)

    for err in result.errors:
        table.add_row("Error", Text(err, style="bold red"))

    console.print(table)


def render_workers_table(
    console: Console,
    workers: Sequence[WorkerSpec],
    *,
    profile: str | None = None,
    show_state: bool = False,
) -> None:
    """Render a clean, borderless table of registered/selected workers."""
    console.print()
    title = Text()
    title.append("Workers", style="bold white")
    if profile is not None:
        title.append(f" ({len(workers)} selected, profile={profile})", style="dim")
    else:
        title.append(f" ({len(workers)} registered)", style="dim")
    console.print(title)

    table = Table(box=None, pad_edge=False, padding=(0, 2, 0, 2), header_style="dim")
    table.add_column("NAME", no_wrap=True)
    if show_state:
        table.add_column("STATE", no_wrap=True)
    table.add_column("MODULE", style="dim white")
    table.add_column("PROFILES", style="dim cyan")
    table.add_column("RESTART", no_wrap=True)

    for w in workers:
        name_text = Text(w.name, style=f"bold {worker_color(w.name)}")
        restart_text = Text(
            "yes" if w.restart_on_failure else "no",
            style="green" if w.restart_on_failure else "dim",
        )
        profs = ",".join(w.profiles)
        if show_state:
            state_text = Text(
                "enabled" if w.enabled else "disabled",
                style="green" if w.enabled else "dim",
            )
            table.add_row(name_text, state_text, w.module, profs, restart_text)
        else:
            table.add_row(name_text, w.module, profs, restart_text)

    console.print(table)


def render_divider(console: Console, title: str) -> None:
    """Render a padded borderless horizontal divider separating console regions."""
    console.print()
    console.print(Rule(title=title, style="dim", align="left"))
    console.print()


def format_logfmt_line(worker_name: str, raw_line: str) -> Text:
    """Colorize a structured Logfmt line while preserving plain fallback for other lines."""
    match = _LOGFMT_HEADER_RE.match(raw_line)
    if not match:
        text = Text()
        tag = f"[{worker_name}]"
        if tag in raw_line:
            text.append(raw_line, style="white")
        else:
            text.append(f"{tag} ", style=f"bold {worker_color(worker_name)}")
            text.append(raw_line, style="white")
        return text

    ts = match.group("ts")
    level = match.group("level")
    w_name = match.group("worker")
    event = match.group("event")
    rest = match.group("rest").strip()

    out = Text()
    out.append(f"{ts} ", style="dim")
    out.append(f"{level} ", style=_LEVEL_STYLES.get(level, "white"))
    out.append(f"[{w_name}] ", style=f"bold {worker_color(w_name)}")
    out.append(event, style="bold white")

    if rest:
        try:
            tokens = shlex.split(rest)
        except ValueError:
            out.append(f" {rest}", style="white")
            return out

        for tok in tokens:
            if "=" in tok:
                key, val = tok.split("=", 1)
                out.append(" ")
                out.append(key, style="dim cyan")
                out.append("=", style="dim")
                out.append(val, style=_value_style(key, val))
            else:
                out.append(f" {tok}", style="white")
    return out


def _value_style(key: str, val: str) -> str:
    low_val = val.lower()
    if key in ("error", "err") or low_val == "error":
        return "bold red"
    if low_val in ("true", "clean", "ok"):
        return "green"
    if low_val in ("false", "null"):
        return "yellow"
    return "bright_white"
