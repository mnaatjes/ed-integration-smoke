"""Standalone CLI for testing individual exobio_scout gates and filters."""

from __future__ import annotations

import argparse
from typing import Any, Callable

from rich.console import Console
from rich.live import Live
from rich.rule import Rule
from rich.table import Table
from rich.text import Text

from exobio_scout.adapters import (
    EdsmSystemLookupAdapter,
    SpanshSystemLookupAdapter,
)
from exobio_scout.adapters.telemetry import resolve_current_system
from exobio_scout.gates import run_gate1


def _render_tasks(tasks: list[tuple[str, str]]) -> Text:
    lines = []
    for label, state in tasks:
        if state == "done":
            lines.append(f"[dim]✓ {label}[/dim]")
        elif state == "running":
            lines.append(f"[yellow]●[/yellow] [white]{label}[/white]")
        else:
            lines.append(f"[dim]○ {label}[/dim]")
    return Text.from_markup("\n".join(lines))


def _run_known_in_apis(args: argparse.Namespace, tick: Callable[[str, str], None] | None = None) -> dict[str, Any]:
    if tick:
        tick("Resolving current system", "running")
    system_name = args.system or resolve_current_system()
    if tick:
        tick("Resolving current system", "done")
    adapters = (
        EdsmSystemLookupAdapter(),
        SpanshSystemLookupAdapter(),
    )
    out: dict[str, Any] = {"system": system_name}
    for adapter in adapters:
        label = f"Querying {adapter.provider_name.upper()} API"
        if tick:
            tick(label, "running")
        res = run_gate1(system_name, adapter)
        out[adapter.provider_name] = "Known" if res.is_known else "Undiscovered"
        if tick:
            tick(label, "done")
    return out


def _run_body_count_coverage(args: argparse.Namespace, tick: Callable[[str, str], None] | None = None) -> dict[str, Any]:
    if tick:
        tick("Resolving current system", "running")
    system_name = args.system or resolve_current_system()
    if tick:
        tick("Resolving current system", "done")
    out: dict[str, Any] = {"system": system_name}
    for adapter in (EdsmSystemLookupAdapter(), SpanshSystemLookupAdapter()):
        label = f"Checking {adapter.provider_name.upper()} body count"
        if tick:
            tick(label, "running")
        res = run_gate1(system_name, adapter)
        out[adapter.provider_name] = res.known_body_count
        if tick:
            tick(label, "done")
    return out


def _run_primary_star_type(args: argparse.Namespace, tick: Callable[[str, str], None] | None = None) -> dict[str, Any]:
    if tick:
        tick("Resolving current system", "running")
    system_name = args.system or resolve_current_system()
    if tick:
        tick("Resolving current system", "done")
    out: dict[str, Any] = {"system": system_name}
    for adapter in (EdsmSystemLookupAdapter(), SpanshSystemLookupAdapter()):
        label = f"Checking {adapter.provider_name.upper()} primary star"
        if tick:
            tick(label, "running")
        res = run_gate1(system_name, adapter)
        out[adapter.provider_name] = res.primary_star_type or "Unknown"
        if tick:
            tick(label, "done")
    return out


def _run_metadata_richness(args: argparse.Namespace, tick: Callable[[str, str], None] | None = None) -> dict[str, Any]:
    if tick:
        tick("Resolving current system", "running")
    system_name = args.system or resolve_current_system()
    if tick:
        tick("Resolving current system", "done")
    out: dict[str, Any] = {"system": system_name}
    for adapter in (EdsmSystemLookupAdapter(), SpanshSystemLookupAdapter()):
        label = f"Checking {adapter.provider_name.upper()} metadata richness"
        if tick:
            tick(label, "running")
        res = run_gate1(system_name, adapter)
        if res.known_body_count > 0 and res.primary_star_type:
            out[adapter.provider_name] = "Rich"
        elif res.is_known:
            out[adapter.provider_name] = "Minimal"
        else:
            out[adapter.provider_name] = "None"
        if tick:
            tick(label, "done")
    return out


# Registry of explicitly requested gates/filters to test:
# {name: {"runner": callable, "fields": [str, ...]}}
ACTIVE_GATES: dict[str, dict[str, Any]] = {
    "known_in_apis": {
        "runner": _run_known_in_apis,
        "fields": ["system", "edsm", "spansh"],
    },
    "body_count_coverage": {
        "runner": _run_body_count_coverage,
        "fields": ["system", "edsm", "spansh"],
    },
    "primary_star_type": {
        "runner": _run_primary_star_type,
        "fields": ["system", "edsm", "spansh"],
    },
    "metadata_richness": {
        "runner": _run_metadata_richness,
        "fields": ["system", "edsm", "spansh"],
    },
}


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="exobio_gate_test",
        description="Test explicitly registered exobio_scout gates and filters.",
    )
    parser.add_argument("--gate", default=None, help="Specific gate/filter name to run")
    parser.add_argument("--system", default=None, help="Optional system name override")
    args = parser.parse_args()

    console = Console()
    if not ACTIVE_GATES:
        console.print("[dim]No gates or filters registered in ACTIVE_GATES yet.[/dim]")
        return 0

    targets = (
        {args.gate: ACTIVE_GATES[args.gate]}
        if args.gate and args.gate in ACTIVE_GATES
        else ACTIVE_GATES
    )

    for name, spec in targets.items():
        runner: Callable[..., dict[str, Any]] = spec["runner"]
        fields: list[str] = spec.get("fields", [])
        tasks: list[tuple[str, str]] = []
        with Live(_render_tasks(tasks), console=console, refresh_per_second=10) as live:
            def _tick(label: str, state: str) -> None:
                for i, (lbl, _) in enumerate(tasks):
                    if lbl == label:
                        tasks[i] = (label, state)
                        break
                else:
                    tasks.append((label, state))
                live.update(_render_tasks(tasks))

            result = runner(args, _tick)
        console.print()

        table = Table(box=None, pad_edge=False, padding=(0, 2, 0, 2), header_style="dim")
        table.add_column("Gate / Filter", style="bold cyan", no_wrap=True)
        for prop in fields:
            table.add_column(prop, style="bold green")
        table.add_row(name, *(str(result.get(prop, "")) for prop in fields))
        console.print(table)
        console.print(Rule(style="dim"))
        console.print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
