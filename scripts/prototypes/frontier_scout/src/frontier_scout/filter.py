"""Frontier filtering, density calculation, and error-corrected edge detection."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any


PERMIT_LOCKED_PREFIXES: tuple[str, ...] = (
    "Col 70 Sector",
    "Col 121 Sector",
    "Horsehead Dark Region",
    "Barnard's Loop",
    "Regor Sector",
    "Cone Sector",
    "Bleia",
    "Bovomit",
    "Dryman",
    "Froadik",
    "Hyponia",
    "Praei",
    "Sidgoe",
    "Slege",
    "Stuelou",
)


PERMIT_LOCKED_SYSTEMS: frozenset[str] = frozenset({"HD 41481"})

PERMIT_LOCKED_SPHERES: tuple[tuple[str, tuple[float, float, float], float], ...] = (
    ("Col 70 Sector", (350.0, -100.0, -950.0), 150.0),
)

_PERMIT_JSON = Path("data/permits/permit_locked_regions.json")
if _PERMIT_JSON.exists():
    try:
        _pdata = json.loads(_PERMIT_JSON.read_text(encoding="utf-8"))
        _prefixes = tuple(dict.fromkeys([*PERMIT_LOCKED_PREFIXES, *_pdata.get("prefixes", [])]))
        PERMIT_LOCKED_PREFIXES = _prefixes
        _spheres = [
            (str(s["name"]), (float(s["x"]), float(s["y"]), float(s["z"])), float(s.get("radius", 150.0)))
            for s in _pdata.get("spheres", [])
        ]
        if _spheres:
            PERMIT_LOCKED_SPHERES = tuple([*PERMIT_LOCKED_SPHERES, *_spheres])
    except Exception:
        pass


def is_permit_locked_name(name: str) -> bool:
    """Return True if system name falls in a known regional permit-locked sector."""
    return name in PERMIT_LOCKED_SYSTEMS or name.startswith(PERMIT_LOCKED_PREFIXES)


def is_in_permit_locked_sphere(x: float, y: float, z: float) -> bool:
    for _, (cx, cy, cz), rad in PERMIT_LOCKED_SPHERES:
        if (x - cx) ** 2 + (y - cy) ** 2 + (z - cz) ** 2 <= rad**2:
            return True
    return False


@dataclass(frozen=True)
class SpokeMetrics:
    """Density and frontier metrics for a single 3D directional cone."""

    label: str
    direction: tuple[float, float, float]
    count: int
    density_per_mly3: float
    max_dist: float
    gap_from_edge: float
    waypoint: str
    is_frontier: bool
    sparseness: float


def generate_spokes(in_plane_only: bool = True, max_abs_y: float = 0.3) -> list[tuple[str, tuple[float, float, float]]]:
    """Generate 26 3D unit directions, optionally filtered to near the galactic plane."""
    spokes: list[tuple[str, tuple[float, float, float]]] = []
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                if (dx, dy, dz) == (0, 0, 0):
                    continue
                norm = math.sqrt(dx * dx + dy * dy + dz * dz)
                ux, uy, uz = dx / norm, dy / norm, dz / norm
                if in_plane_only and abs(uy) > max_abs_y:
                    continue
                spokes.append((f"({dx:+d},{dy:+d},{dz:+d})", (ux, uy, uz)))
    return spokes


def _cone_volume_mly3(radius: float, cone_deg: float) -> float:
    """Volume of a spherical cone in millions of cubic light-years (10^6 ly^3)."""
    theta = math.radians(cone_deg)
    vol = (2.0 * math.pi / 3.0) * (radius**3) * (1.0 - math.cos(theta))
    return max(vol / 1_000_000.0, 1e-9)


def evaluate_spokes(
    origin: tuple[float, float, float],
    systems: list[dict[str, Any]],
    radius: float,
    cone_deg: float = 30.0,
    in_plane_only: bool = True,
    min_systems: int = 5,
    min_gap_ly: float = 20.0,
    prev_dir: tuple[float, float, float] | None = None,
    min_dot: float = 0.7,
    origin_root: tuple[float, float, float] | None = None,
) -> list[SpokeMetrics]:
    """Compute density, drop-off, and error-corrected frontier status for each spoke."""
    cos_thresh = math.cos(math.radians(cone_deg))
    cone_vol = _cone_volume_mly3(radius, cone_deg)
    ox, oy, oz = origin
    results: list[SpokeMetrics] = []

    for label, (sx, sy, sz) in generate_spokes(in_plane_only=in_plane_only):
        if prev_dir is not None:
            if (sx * prev_dir[0] + sy * prev_dir[1] + sz * prev_dir[2]) <= min_dot:
                continue
        if is_in_permit_locked_sphere(ox + radius * sx, oy + radius * sy, oz + radius * sz):
            continue
        if origin_root is not None:
            rx, ry, rz = origin_root
            dx_r, dy_r, dz_r = ox - rx, oy - ry, oz - rz
            if (dx_r * dx_r + dy_r * dy_r + dz_r * dz_r) > 1.0:
                if (sx * dx_r + sy * dy_r + sz * dz_r) <= 0.0:
                    continue
        count = 0
        max_dist = 0.0
        waypoint = "-"
        wp_coords: tuple[float, float, float] | None = None
        for item in systems:
            name_str = str(item.get("name", ""))
            if not name_str or is_permit_locked_name(name_str):
                continue
            coords = item.get("coords")
            if not coords:
                continue
            cx, cy, cz = float(coords["x"]), float(coords["y"]), float(coords["z"])
            if is_in_permit_locked_sphere(cx, cy, cz):
                continue
            vx, vy, vz = cx - ox, cy - oy, cz - oz
            dist = math.sqrt(vx * vx + vy * vy + vz * vz)
            if dist < 1e-6 or dist > radius:
                continue
            if (vx * sx + vy * sy + vz * sz) / dist >= cos_thresh:
                count += 1
                if dist > max_dist:
                    max_dist = dist
                    waypoint = str(item.get("name", "-"))
                    wp_coords = (cx, cy, cz)

        gap = max(0.0, radius - max_dist)
        density = count / cone_vol
        wp_x = wp_coords[0] if wp_coords is not None else ox
        wp_y = wp_coords[1] if wp_coords is not None else oy
        wp_z = wp_coords[2] if wp_coords is not None else oz
        r_gal = math.sqrt(wp_x**2 + (wp_z - 25900.0) ** 2)
        radial_scale = max(0.05, min(10.0, math.exp(-(r_gal - 25900.0) / 8500.0)))
        model_dens = (
            2500.0
            * radial_scale
            * (0.85 * math.exp(-abs(wp_y) / 200.0) + 0.15 * math.exp(-abs(wp_y) / 800.0))
        )
        expected_dens = model_dens
        explored_ratio = density / max(expected_dens, 50.0)
        is_frontier = (count < min_systems) or (gap >= min_gap_ly)
        dist_penalty = 0.0
        if origin_root is not None and wp_coords is not None:
            rx, ry, rz = origin_root
            net_dist = math.sqrt((wp_coords[0] - rx) ** 2 + (wp_coords[1] - ry) ** 2 + (wp_coords[2] - rz) ** 2)
            dist_penalty = 0.15 * (net_dist / 1000.0)
        sparseness = (gap / max(radius, 1.0)) + (1.0 / (1.0 + explored_ratio * 10.0)) - dist_penalty
        results.append(
            SpokeMetrics(
                label=label,
                direction=(sx, sy, sz),
                count=count,
                density_per_mly3=density,
                max_dist=max_dist,
                gap_from_edge=gap,
                waypoint=waypoint,
                is_frontier=is_frontier,
                sparseness=sparseness,
            )
        )

    return sorted(results, key=lambda m: (not m.is_frontier, -m.sparseness))
