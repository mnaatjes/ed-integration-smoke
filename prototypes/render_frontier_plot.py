"""Render the most recent EDSM frontier search JSON as terminal plots via plotext."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import plotext as plt


def main() -> int:
    parser = argparse.ArgumentParser(description="Render EDSM frontier search with plotext")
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

    xs = [float(s["coords"]["x"]) for s in steps]
    zs = [float(s["coords"]["z"]) for s in steps]
    step_nums = [int(s["step"]) for s in steps]
    densities = [float(s["spokes"][0]["density_per_mly3"]) if s.get("spokes") else 0.0 for s in steps]

    plt.clf()
    plt.plotsize(70, 18)
    plt.plot(xs, zs, marker="braille", color="cyan", label="Frontier Path")
    plt.scatter(xs, zs, marker="dot", color="yellow")
    for s, x, z in zip(steps, xs, zs):
        plt.text(f"{s['step']}:{s['origin']}", x, z, color="white")
    plt.title("Galactic Plane March (X vs Z, ly)")
    plt.xlabel("X (ly)")
    plt.ylabel("Z (ly)")
    plt.show()

    print()

    ox, oy, oz = xs[0], float(steps[0]["coords"]["y"]), zs[0]
    ys = [float(s["coords"]["y"]) for s in steps]
    iso_u = [(x - ox) - 0.5 * (z - oz) for x, z in zip(xs, zs)]
    iso_v = [(y - oy) + 0.5 * (z - oz) for y, z in zip(ys, zs)]

    plt.clf()
    plt.plotsize(70, 18)
    plt.plot(iso_u, iso_v, marker="braille", color="magenta", label="3D Isometric Path")
    plt.scatter(iso_u, iso_v, marker="dot", color="yellow")
    for s, u, v in zip(steps, iso_u, iso_v):
        plt.text(f"{s['step']}:{s['origin']}", u, v, color="white")
    plt.title("Isometric 3D Projection from Origin (ly)")
    plt.xlabel("U = dX - 0.5*dZ (ly)")
    plt.ylabel("V = dY + 0.5*dZ (ly)")
    plt.show()

    print()

    plt.clf()
    plt.plotsize(70, 14)
    plt.plot(step_nums, densities, marker="braille", color="green", label="Sparsest Spoke Density")
    plt.scatter(step_nums, densities, marker="dot", color="red")
    plt.title("Frontier Density Drop-Off per Step")
    plt.xlabel("Step")
    plt.ylabel("Systems / Mly^3")
    plt.show()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
