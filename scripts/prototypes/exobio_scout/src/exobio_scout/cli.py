"""CLI entrypoint for exobio_scout."""

from __future__ import annotations

import argparse
from rich.console import Console
from rich.table import Table

from exobio_scout import __version__
from exobio_scout.adapters import build_lookup_adapter
from exobio_scout.adapters.telemetry import resolve_current_system
from exobio_scout.gates import run_gate1, run_gate2
from exobio_scout.history_store import record_observation


def main() -> int:
    parser = argparse.ArgumentParser(prog="exobio_scout", description="Staged-gate exobiology scout")
    parser.add_argument("--system", default=None, help="Target star system (auto-resolved if omitted)")
    parser.add_argument("--star-class", default="F", help="Primary star class (e.g. F, G, K, M)")
    parser.add_argument("--body-count", type=int, default=None, help="Pre-FSS honk BodyCount")
    parser.add_argument("--threshold", type=float, default=0.25, help="Min P(bio) threshold for FSS")
    parser.add_argument(
        "--provider",
        default="chain",
        choices=["chain", "edsm", "spansh", "inara"],
        help="Lookup provider (default: chain)",
    )
    args = parser.parse_args()

    console = Console()
    system_name = args.system or resolve_current_system()
    g1 = run_gate1(system_name, build_lookup_adapter(args.provider))
    g2 = run_gate2(args.star_class, args.body_count, min_threshold=args.threshold)

    run_id = record_observation(
        tool_version=__version__,
        system_name=system_name,
        star_class=g2.star_class,
        body_count=args.body_count,
        is_known_edsm=g1.is_known,
        pre_fss_prob=g2.probability,
    )

    table = Table(box=None, show_header=False, pad_edge=False, padding=(0, 2, 0, 2))
    table.add_column("Gate", style="bold cyan")
    table.add_column("Result", style="white")
    table.add_row("Gate 1 (Discovery)", f"known={g1.is_known}  edsm_bodies={g1.known_body_count}  star={g1.primary_star_type or 'Unknown'}")
    rec = "[bold green]SCAN FSS[/bold green]" if g2.recommend_fss else "[yellow]SKIP[/yellow]"
    table.add_row("Gate 2 (Pre-FSS)", f"star_class={g2.star_class}  P(bio)={g2.probability:.1%}  -> {rec}")
    table.add_row("History", f"Recorded observation #{run_id} (v{__version__}) to data/edsm/exobio_history.db")

    console.print(f"[bold cyan]Exobio Scout v{__version__}[/bold cyan] — [bold]{system_name}[/bold]")
    console.print(table)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
