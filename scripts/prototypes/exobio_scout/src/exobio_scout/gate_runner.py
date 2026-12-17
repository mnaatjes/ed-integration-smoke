"""Standalone CLI for testing individual exobio_scout gates."""

from __future__ import annotations

import argparse

from rich.console import Console
from rich.table import Table

from exobio_scout.adapters import (
    EdsmSystemLookupAdapter,
    InaraSystemLookupAdapter,
    SpanshSystemLookupAdapter,
)
from exobio_scout.adapters.telemetry import resolve_current_system
from exobio_scout.gates import run_gate1, run_gate2, run_gate3


def main() -> int:
    parser = argparse.ArgumentParser(prog="exobio_gate_test", description="Test individual exobio_scout gates")
    parser.add_argument("--gate", required=True, choices=["gate1", "gate2", "gate3"], help="Gate to test")
    parser.add_argument("--system", default=None, help="System name (auto-resolved if omitted)")
    parser.add_argument("--star-class", default="F", help="Primary star class (gate2)")
    parser.add_argument("--body-count", type=int, default=None, help="Body count (gate2)")
    parser.add_argument("--threshold", type=float, default=0.25, help="Min P(bio) threshold (gate2)")
    parser.add_argument("--body-name", default="Test Body 1", help="Body name (gate3)")
    parser.add_argument("--bio-signals", type=int, default=2, help="Bio signal count (gate3)")
    parser.add_argument("--planet-class", default="High metal content body", help="Planet class (gate3)")
    parser.add_argument("--atmosphere", default="CarbonDioxide", help="Atmosphere type (gate3)")
    parser.add_argument("--temp-k", type=float, default=220.0, help="Surface temp in K (gate3)")
    parser.add_argument("--gravity-g", type=float, default=0.25, help="Surface gravity in g (gate3)")
    args = parser.parse_args()

    console = Console()
    table = Table(box=None, pad_edge=False, padding=(0, 2, 0, 2), header_style="dim")

    if args.gate == "gate1":
        system_name = args.system or resolve_current_system()
        table.add_column("API Provider", style="bold cyan")
        table.add_column("Status", style="white")
        table.add_column("Primary Star", style="dim")
        table.add_column("Known Bodies", justify="right", style="yellow")
        for adapter in (EdsmSystemLookupAdapter(), SpanshSystemLookupAdapter(), InaraSystemLookupAdapter()):
            res1 = run_gate1(system_name, adapter)
            status = "[bold green]Known[/bold green]" if res1.is_known else "[dim]Undiscovered[/dim]"
            table.add_row(
                adapter.provider_name.upper(),
                status,
                str(res1.primary_star_type or "Unknown"),
                str(res1.known_body_count),
            )
        console.print(f"[bold cyan]Gate 1 — System Discovery ({system_name})[/bold cyan]")
        console.print(table)
    elif args.gate == "gate2":
        res2 = run_gate2(args.star_class, args.body_count, min_threshold=args.threshold)
        table.add_column("Field", style="bold cyan")
        table.add_column("Value", style="white")
        table.add_row("Star Class", res2.star_class)
        table.add_row("Body Count", str(res2.body_count))
        table.add_row("P(High-Value Bio)", f"{res2.probability:.1%}")
        table.add_row("Recommend FSS", str(res2.recommend_fss))
        console.print("[bold cyan]Gate 2 — Pre-FSS Stellar Prior[/bold cyan]")
        console.print(table)
    elif args.gate == "gate3":
        res3 = run_gate3(
            body_name=args.body_name,
            bio_signals=args.bio_signals,
            planet_class=args.planet_class,
            atmosphere=args.atmosphere,
            temp_k=args.temp_k,
            gravity_g=args.gravity_g,
        )
        table.add_column("Species", style="bold green")
        table.add_column("Genus", style="cyan")
        table.add_column("Base Cr", justify="right", style="yellow")
        table.add_column("First Footfall Cr", justify="right", style="bold yellow")
        for sp in res3.candidates:
            table.add_row(sp.species, sp.genus, f"{sp.base_value_cr:,}", f"{sp.first_footfall_cr:,}")
        console.print(f"[bold cyan]Gate 3 — Body Filter ({res3.body_name}, signals={res3.bio_signals})[/bold cyan]")
        console.print(table)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
