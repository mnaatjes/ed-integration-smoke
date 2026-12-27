"""Render the most recent EDSM frontier search JSON as a Rich node tree."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from rich.console import Console
from rich.tree import Tree


def main() -> int:
    parser = argparse.ArgumentParser(description="Render EDSM frontier search as a node tree")
    parser.add_argument(
        "--input",
        default="data/edsm/last_frontier_search.json",
        help="Path to frontier search JSON",
    )
    args = parser.parse_args()

    data = json.loads(Path(args.input).read_text())
    steps = data.get("steps", [])
    if not steps:
        print("No steps found in search data.")
        return 1

    radius = data.get("radius", 100)
    root_step = steps[0]
    c0 = root_step["coords"]
    root = Tree(
        f"[bold cyan]{root_step['origin']}[/bold cyan] "
        f"[dim]({c0['x']:.1f}, {c0['y']:.1f}, {c0['z']:.1f}) | r={radius} ly[/dim]"
    )

    current_node = root
    for idx, step in enumerate(steps):
        if idx > 0:
            c = step["coords"]
            current_node = current_node.add(
                f"[bold green]Step {step['step']}: {step['origin']}[/bold green] "
                f"[dim]({c['x']:.1f}, {c['y']:.1f}, {c['z']:.1f}) | "
                f"new={step['new_systems']}/{step['total_systems']}[/dim]"
            )
        for s_idx, sp in enumerate(step.get("spokes", [])):
            tag = "[bold red]FRONTIER[/bold red]" if sp["is_frontier"] else "[yellow]dense[/yellow]"
            prefix = "★ " if s_idx == 0 else "  "
            current_node.add(
                f"{prefix}{sp['label']} {tag} "
                f"n={sp['count']} dens={sp['density_per_mly3']}/Mly3 "
                f"max={sp['max_dist']}ly -> [bold]{sp['waypoint']}[/bold]"
            )

    Console().print(root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
