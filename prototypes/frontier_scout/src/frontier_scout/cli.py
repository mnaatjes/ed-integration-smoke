"""Prototype: check EDSM connectivity and query nearby systems from ed-telemetry StarPos."""

from __future__ import annotations

import argparse
import json
import math
import sqlite3
import sys
from pathlib import Path
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from frontier_scout import __version__ as SCOUT_VERSION
from frontier_scout.filter import evaluate_spokes
from frontier_scout.history_store import record_search_run
from rich.console import Console
from rich.table import Table

EDSM_STATUS_URL = "https://www.edsm.net/api-status-v1/elite-server"
EDSM_SPHERE_URL = "https://www.edsm.net/api-v1/sphere-systems"
EDSM_SYSTEM_URL = "https://www.edsm.net/api-v1/system"
EDSM_BODIES_URL = "https://www.edsm.net/api-v1/system/bodies"
SPANSH_SEARCH_URL = "https://spansh.co.uk/api/systems/search"


class EDSMTimeoutError(Exception):
    """Raised when an EDSM API request times out."""


def _get_json(url: str, timeout: float = 10.0) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": "ed-integration-smoke/prototype"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (TimeoutError, urllib.error.URLError) as exc:
        if isinstance(exc, TimeoutError) or isinstance(getattr(exc, "reason", None), TimeoutError):
            raise EDSMTimeoutError(f"EDSM request timed out after {timeout:.0f}s ({url.split('?')[0]})") from exc
        raise


def _post_json(url: str, payload: dict[str, Any], timeout: float = 10.0) -> Any:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"User-Agent": "ed-integration-smoke/prototype", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_current_star_pos(base_url: str) -> tuple[str, tuple[float, float, float]]:
    """Fetch latest Location/FSDJump/CarrierJump StarPos from corpus_cache.db or ed-telemetry."""
    corpus_db = Path(".local/db/corpus_cache.db")
    if corpus_db.exists():
        try:
            with sqlite3.connect(corpus_db) as conn:
                rows = conn.execute(
                    """
                    SELECT event_name, payload_json
                    FROM raw_telemetry_events
                    WHERE event_name IN ('FSDJump', 'Location', 'CarrierJump')
                    ORDER BY timestamp DESC
                    LIMIT 10
                    """
                ).fetchall()
            for ev_name, pj in rows:
                p = json.loads(pj)
                if ev_name == "CarrierJump" and not p.get("Docked"):
                    continue
                if "StarPos" in p:
                    pos = p["StarPos"]
                    return str(p.get("StarSystem", "Unknown")), (float(pos[0]), float(pos[1]), float(pos[2]))
        except Exception:
            pass

    url = f"{base_url.rstrip('/')}/api/v1/events/query?topic=telemetry.journal&limit=1000"
    data = _get_json(url)
    events = data if isinstance(data, list) else data.get("events", [])
    for ev in reversed(events):
        raw = ev.get("payload_json")
        payload = json.loads(raw) if isinstance(raw, str) else (ev.get("payload") or ev)
        if payload.get("event") in ("Location", "FSDJump") and "StarPos" in payload:
            pos = payload["StarPos"]
            return str(payload.get("StarSystem", "Unknown")), (float(pos[0]), float(pos[1]), float(pos[2]))
    raise RuntimeError("No Location or FSDJump event with StarPos found in recent telemetry.")


def check_edsm_health() -> dict[str, Any]:
    """Verify EDSM API connectivity via elite-server status endpoint."""
    return dict(_get_json(EDSM_STATUS_URL))


CACHE_DB_PATH = Path(".local/db/edsm_sphere_cache.db")


def _cache_conn() -> sqlite3.Connection:
    CACHE_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(CACHE_DB_PATH)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS sphere_cache ("
        "key TEXT PRIMARY KEY, payload TEXT NOT NULL)"
    )
    return conn


def query_edsm_sphere(x: float, y: float, z: float, radius: int = 50) -> list[dict[str, Any]]:
    """Query EDSM sphere-systems around (x, y, z) up to 100 ly, with local SQLite cache."""
    r = min(radius, 100)
    key = f"{round(x, 1)}:{round(y, 1)}:{round(z, 1)}:{r}"
    with _cache_conn() as conn:
        row = conn.execute("SELECT payload FROM sphere_cache WHERE key = ?", (key,)).fetchone()
        if row:
            return list(json.loads(row[0]))
    params = urllib.parse.urlencode({"x": x, "y": y, "z": z, "radius": r, "showCoordinates": 1})
    res = _get_json(f"{EDSM_SPHERE_URL}?{params}", timeout=20.0)
    data = list(res) if isinstance(res, list) else []
    if len(data) < 50:
        seen = {s.get("name") for s in data if s.get("name")}
        try:
            for page in range(6):
                sp_res = _post_json(
                    SPANSH_SEARCH_URL,
                    {
                        "filters": {"distance": {"min": 0, "max": float(r)}},
                        "reference_coords": {"x": x, "y": y, "z": z},
                        "size": 500,
                        "page": page,
                    },
                    timeout=10.0,
                )
                hits = sp_res.get("results", []) if isinstance(sp_res, dict) else []
                if not hits:
                    break
                for hit in hits:
                    name = hit.get("name")
                    if name and name not in seen and "x" in hit and "y" in hit and "z" in hit:
                        data.append(
                            {
                                "name": name,
                                "coords": {"x": float(hit["x"]), "y": float(hit["y"]), "z": float(hit["z"])},
                            }
                        )
                        seen.add(name)
                if len(hits) < 500:
                    break
        except Exception:
            pass
    with _cache_conn() as conn:
        conn.execute("INSERT OR REPLACE INTO sphere_cache (key, payload) VALUES (?, ?)", (key, json.dumps(data)))
    return data


def _spokes_26() -> list[tuple[str, tuple[float, float, float]]]:
    """Generate 26 evenly spaced 3D unit directions."""
    spokes: list[tuple[str, tuple[float, float, float]]] = []
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                if (dx, dy, dz) == (0, 0, 0):
                    continue
                norm = math.sqrt(dx * dx + dy * dy + dz * dz)
                spokes.append((f"({dx:+d},{dy:+d},{dz:+d})", (dx / norm, dy / norm, dz / norm)))
    return spokes


def rank_frontier_spokes(
    origin: tuple[float, float, float],
    systems: list[dict[str, Any]],
    cone_deg: float = 30.0,
) -> list[tuple[str, int, float, str]]:
    """Rank 26 3D spokes by (system_count, max_distance) ascending."""
    cos_thresh = math.cos(math.radians(cone_deg))
    ox, oy, oz = origin
    results: list[tuple[str, int, float, str]] = []
    for label, (sx, sy, sz) in _spokes_26():
        count = 0
        max_dist = 0.0
        farthest_name = "-"
        for item in systems:
            coords = item.get("coords")
            if not coords:
                continue
            vx = float(coords["x"]) - ox
            vy = float(coords["y"]) - oy
            vz = float(coords["z"]) - oz
            dist = math.sqrt(vx * vx + vy * vy + vz * vz)
            if dist < 1e-6:
                continue
            if (vx * sx + vy * sy + vz * sz) / dist >= cos_thresh:
                count += 1
                if dist > max_dist:
                    max_dist = dist
                    farthest_name = str(item.get("name", "-"))
        results.append((label, count, max_dist, farthest_name))
    return sorted(results, key=lambda r: (r[1], r[2]))


def main() -> int:
    parser = argparse.ArgumentParser(description="EDSM health + sphere prototype")
    parser.add_argument("--base-url", default="http://michael-desktop:8080", help="ed-telemetry URL")
    parser.add_argument("--radius", type=int, default=100, help="Sphere radius in ly (EDSM max 100)")
    parser.add_argument("--steps", type=int, default=5, help="Max 100 ly re-centering hops (default 5)")
    parser.add_argument("--min-steps", type=int, default=1, help="Min hops before stopping (default 1)")
    parser.add_argument("--beam-k", type=int, default=2, help="Top-K sparsest spokes to probe per step")
    parser.add_argument("--min-dot", type=float, default=0.7, help="Forward cone min dot product (default 0.7)")
    parser.add_argument(
        "--all-y",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Allow searching above/below the galactic plane (default: True)",
    )
    parser.add_argument(
        "--target-density",
        type=float,
        default=50.0,
        help="Auto-stop when sparsest spoke density <= target (systems/Mly3)",
    )
    parser.add_argument("--system", default=None, help="Optional system name override (skips telemetry)")
    parser.add_argument(
        "--out",
        default="data/edsm/last_frontier_search.json",
        help="Output JSON path for search results",
    )
    args = parser.parse_args()
    console = Console()

    effective_radius = min(args.radius, 100)
    health = check_edsm_health()
    print(f"EDSM status: {health.get('type', 'unknown')} — {health.get('message', '')}")

    if args.system:
        params = urllib.parse.urlencode(
            {"systemName": args.system, "radius": effective_radius, "showCoordinates": 1}
        )
        try:
            systems = list(_get_json(f"{EDSM_SPHERE_URL}?{params}", timeout=20.0))
        except EDSMTimeoutError as exc:
            console.print(f"\n[bold red]Error:[/bold red] {exc}")
            console.print(
                "[yellow]Next step:[/yellow] EDSM is slow or rate-limiting. "
                "Wait a few seconds and retry, or run with [bold]--radius 50[/bold] for a smaller sphere query."
            )
            return 1
        origin_item = next((s for s in systems if s.get("distance", 1) == 0), None)
        if not origin_item or "coords" not in origin_item:
            raise RuntimeError(f"Could not resolve coordinates for {args.system} from EDSM.")
        c = origin_item["coords"]
        origin = (float(c["x"]), float(c["y"]), float(c["z"]))
        name = args.system
    else:
        name, origin = get_current_star_pos(args.base_url)
        systems = query_edsm_sphere(*origin, radius=effective_radius)

    root_origin = origin
    search_steps: list[dict[str, Any]] = []
    beam: list[
        tuple[str, tuple[float, float, float], tuple[float, float, float] | None, list[dict[str, Any]], frozenset[str]]
    ] = [(name, origin, None, systems, frozenset())]

    reached_target = False
    for step in range(1, max(1, args.steps) + 1):
        candidates: list[tuple[float, str, tuple[float, float, float], tuple[float, float, float], frozenset[str]]] = []
        for node_name, node_origin, node_prev_dir, node_systems, node_seen in beam:
            new_systems = [s for s in node_systems if s.get("name") not in node_seen]
            branch_seen = node_seen | {str(s["name"]) for s in new_systems if s.get("name")}

            print(
                f"\n[Step {step}/{args.steps}] Origin: {node_name} "
                f"({node_origin[0]:.2f}, {node_origin[1]:.2f}, {node_origin[2]:.2f})"
            )
            print(f"Sphere (r={effective_radius} ly): {len(node_systems)} total, {len(new_systems)} new")
            ranked = evaluate_spokes(
                node_origin,
                new_systems,
                radius=float(effective_radius),
                in_plane_only=not args.all_y,
                prev_dir=node_prev_dir,
                min_dot=args.min_dot,
                origin_root=root_origin,
            )
            for m in ranked[:5]:
                flag = "[bold green]FRONTIER[/bold green]" if m.is_frontier else "[dim]dense   [/dim]"
                console.print(
                    f"  [dim]{m.label}[/dim] [{flag}] "
                    f"n=[white]{m.count:4d}[/white] "
                    f"sp=[cyan]{m.sparseness:.3f}[/cyan] "
                    f"dens=[yellow]{m.density_per_mly3:6.1f}/Mly3[/yellow] "
                    f"max=[dim]{m.max_dist:5.1f}ly[/dim] "
                    f"gap=[dim]{m.gap_from_edge:4.1f}ly[/dim] "
                    f"waypoint=[bold]{m.waypoint}[/bold]"
                )
            search_steps.append(
                {
                    "step": step,
                    "origin": node_name,
                    "coords": {"x": node_origin[0], "y": node_origin[1], "z": node_origin[2]},
                    "total_systems": len(node_systems),
                    "new_systems": len(new_systems),
                    "spokes": [
                        {
                            "label": m.label,
                            "is_frontier": m.is_frontier,
                            "count": m.count,
                            "sparseness": round(m.sparseness, 4),
                            "density_per_mly3": round(m.density_per_mly3, 2),
                            "max_dist": round(m.max_dist, 2),
                            "gap_from_edge": round(m.gap_from_edge, 2),
                            "waypoint": m.waypoint,
                        }
                        for m in ranked[:5]
                    ],
                }
            )
            if (
                step >= args.min_steps
                and ranked
                and ranked[0].waypoint != "-"
                and (ranked[0].is_frontier or ranked[0].density_per_mly3 <= args.target_density)
            ):
                sp_cnt = _spansh_sphere_count(*node_origin, radius=float(effective_radius))
                if sp_cnt is not None:
                    console.print(
                        f"  [dim]Spansh cross-check ({node_name}, r={effective_radius} ly): "
                        f"{sp_cnt} known systems[/dim]"
                    )
                reached_target = True
            valid_spokes = [m for m in ranked if m.waypoint != "-"]
            for m in valid_spokes[: max(1, args.beam_k)]:
                if m.waypoint == "-":
                    continue
                next_item = next((s for s in new_systems if s.get("name") == m.waypoint and "coords" in s), None)
                if next_item:
                    nc = next_item["coords"]
                    candidates.append(
                        (
                            m.sparseness,
                            m.waypoint,
                            (float(nc["x"]), float(nc["y"]), float(nc["z"])),
                            m.direction,
                            branch_seen,
                        )
                    )

        if reached_target or step == args.steps or not candidates:
            break
        candidates.sort(key=lambda c: -c[0])
        next_beam: list[
            tuple[
                str,
                tuple[float, float, float],
                tuple[float, float, float] | None,
                list[dict[str, Any]],
                frozenset[str],
            ]
        ] = []
        queued_names: set[str] = set()
        for _, wp_name, wp_coords, wp_dir, wp_seen in candidates:
            if wp_name in queued_names:
                continue
            too_close = any(
                math.sqrt((wp_coords[0] - q[1][0]) ** 2 + (wp_coords[1] - q[1][1]) ** 2 + (wp_coords[2] - q[1][2]) ** 2)
                < 50.0
                for q in next_beam
            )
            if too_close:
                continue
            queued_names.add(wp_name)
            next_beam.append(
                (wp_name, wp_coords, wp_dir, query_edsm_sphere(*wp_coords, radius=effective_radius), wp_seen)
            )
            if len(next_beam) >= max(1, args.beam_k):
                break
        beam = next_beam

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps({"radius": effective_radius, "steps": search_steps}, indent=2) + "\n")
    console.print(f"\n[dim]Saved search data to {out_path}[/dim]")

    if search_steps:
        route, best_spoke = _build_winning_route(search_steps, search_steps[0]["origin"], root_origin)
        target_name, target_coords = route[-1]
        jumps = _build_carrier_jumps(route, max_jump_ly=500.0)
        run_id = record_search_run(
            tool_version=SCOUT_VERSION,
            origin_system=search_steps[0]["origin"],
            radius=effective_radius,
            steps_requested=args.steps,
            steps_completed=len(search_steps),
            beam_k=args.beam_k,
            target_density=args.target_density,
            all_y=args.all_y,
            target_system=target_name,
            target_dist_ly=_dist3d(root_origin, target_coords),
            target_density_mly3=best_spoke.get("density_per_mly3") if best_spoke else None,
            carrier_hops=len(jumps),
            payload={"radius": effective_radius, "steps": search_steps},
        )
        console.print(f"[dim]Recorded run #{run_id} (v{SCOUT_VERSION}) to data/edsm/frontier_history.db[/dim]")
        _render_frontier_summary(search_steps, search_steps[0]["origin"], root_origin)

    return 0


def _spansh_sphere_count(x: float, y: float, z: float, radius: float = 100.0) -> int | None:
    try:
        res = _post_json(
            SPANSH_SEARCH_URL,
            {
                "filters": {"distance": {"min": 0, "max": radius}},
                "reference_coords": {"x": x, "y": y, "z": z},
                "size": 1,
            },
            timeout=8.0,
        )
        if isinstance(res, dict) and isinstance(res.get("count"), int):
            return int(res["count"])
    except Exception:
        pass
    return None


def _dist3d(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def _query_edsm_system_info(system_name: str) -> dict[str, Any]:
    info: dict[str, Any] = {
        "star_type": "Unknown",
        "body_count": "Unknown",
        "allegiance": "Unknown",
        "security": "Unknown",
    }
    try:
        q = urllib.parse.urlencode(
            {"systemName": system_name, "showInformation": 1, "showPrimaryStar": 1, "showCoordinates": 1}
        )
        sys_data = _get_json(f"{EDSM_SYSTEM_URL}?{q}", timeout=8.0)
        if isinstance(sys_data, dict):
            primary = sys_data.get("primaryStar") or {}
            if primary.get("type"):
                info["star_type"] = primary["type"]
            sys_info = sys_data.get("information") or {}
            if sys_info.get("allegiance"):
                info["allegiance"] = sys_info["allegiance"]
            if sys_info.get("security"):
                info["security"] = sys_info["security"]
    except Exception:
        pass
    try:
        q = urllib.parse.urlencode({"systemName": system_name})
        bodies_data = _get_json(f"{EDSM_BODIES_URL}?{q}", timeout=8.0)
        if isinstance(bodies_data, dict) and isinstance(bodies_data.get("bodies"), list) and bodies_data["bodies"]:
            info["body_count"] = len(bodies_data["bodies"])
    except Exception:
        pass

    if any(v == "Unknown" for v in info.values()):
        try:
            spansh = _post_json(SPANSH_SEARCH_URL, {"filters": {"name": {"value": system_name}}}, timeout=8.0)
            results = spansh.get("results") if isinstance(spansh, dict) else None
            if results:
                hit = next((r for r in results if r.get("name", "").lower() == system_name.lower()), results[0])
                if info["body_count"] == "Unknown" and hit.get("body_count") is not None:
                    info["body_count"] = hit["body_count"]
                if info["star_type"] == "Unknown" and hit.get("primary_star_type"):
                    info["star_type"] = hit["primary_star_type"]
                if info["allegiance"] == "Unknown" and hit.get("allegiance"):
                    info["allegiance"] = hit["allegiance"]
                if info["security"] == "Unknown" and hit.get("security"):
                    info["security"] = hit["security"]
                id64 = hit.get("id64")
                if id64 and (info["body_count"] == "Unknown" or info["star_type"] == "Unknown"):
                    dump = _get_json(f"https://spansh.co.uk/api/dump/{id64}", timeout=8.0)
                    sys_obj = dump.get("system", {}) if isinstance(dump, dict) else {}
                    bodies = sys_obj.get("bodies", [])
                    if isinstance(bodies, list) and bodies:
                        if info["body_count"] == "Unknown":
                            info["body_count"] = len(bodies)
                        if info["star_type"] == "Unknown":
                            main_star = next((b for b in bodies if b.get("type") == "Star" and b.get("mainStar")), None)
                            if main_star and main_star.get("subType"):
                                info["star_type"] = main_star["subType"]
        except Exception:
            pass
    return info


def _build_winning_route(
    search_steps: list[dict[str, Any]],
    root_name: str,
    root_origin: tuple[float, float, float],
) -> tuple[list[tuple[str, tuple[float, float, float]]], dict[str, Any] | None]:
    if not search_steps:
        return [(root_name, root_origin)], None

    coords_by_name: dict[str, tuple[float, float, float]] = {root_name: root_origin}
    parent_by_name: dict[str, str] = {}
    best_step = search_steps[-1]
    best_spoke: dict[str, Any] | None = None

    for st in search_steps:
        orig = st["origin"]
        c = st["coords"]
        coords_by_name[orig] = (float(c["x"]), float(c["y"]), float(c["z"]))
        for sp in st.get("spokes", []):
            wp = sp.get("waypoint")
            if wp and wp != "-" and wp not in parent_by_name:
                parent_by_name[wp] = orig

    for st in reversed(search_steps):
        spokes = st.get("spokes", [])
        if spokes and (spokes[0].get("is_frontier") or st is search_steps[-1]):
            best_step = st
            best_spoke = spokes[0]
            break

    chain: list[tuple[str, tuple[float, float, float]]] = []
    cur: str | None = best_step["origin"]
    seen_chain: set[str] = set()
    while cur and cur not in seen_chain:
        seen_chain.add(cur)
        if cur in coords_by_name:
            chain.append((cur, coords_by_name[cur]))
        cur = parent_by_name.get(cur)
    chain.reverse()
    if not chain or chain[0][0] != root_name:
        chain.insert(0, (root_name, root_origin))

    if best_spoke and best_spoke.get("waypoint") and best_spoke["waypoint"] != "-":
        wp_name = best_spoke["waypoint"]
        try:
            q = urllib.parse.urlencode({"systemName": wp_name, "showCoordinates": 1})
            wp_data = _get_json(f"{EDSM_SYSTEM_URL}?{q}", timeout=8.0)
            if isinstance(wp_data, dict) and "coords" in wp_data:
                wc = wp_data["coords"]
                chain.append((wp_name, (float(wc["x"]), float(wc["y"]), float(wc["z"]))))
        except Exception:
            pass

    return chain, best_spoke


def _build_carrier_jumps(
    route: list[tuple[str, tuple[float, float, float]]],
    max_jump_ly: float = 500.0,
) -> list[tuple[int, str, str, float, float]]:
    if len(route) < 2:
        return []
    jumps: list[tuple[int, str, str, float, float]] = []
    idx = 0
    hop = 1
    root_coords = route[0][1]
    while idx < len(route) - 1:
        cur_name, cur_coords = route[idx]
        best_next = idx + 1
        for j in range(idx + 1, len(route)):
            if _dist3d(cur_coords, route[j][1]) <= max_jump_ly:
                best_next = j
        next_name, next_coords = route[best_next]
        leg_dist = _dist3d(cur_coords, next_coords)
        cum_dist = _dist3d(root_coords, next_coords)
        jumps.append((hop, cur_name, next_name, leg_dist, cum_dist))
        idx = best_next
        hop += 1
    return jumps


def _render_frontier_summary(
    search_steps: list[dict[str, Any]],
    root_name: str,
    root_origin: tuple[float, float, float],
) -> None:
    console = Console()
    route, best_spoke = _build_winning_route(search_steps, root_name, root_origin)
    target_name, target_coords = route[-1]
    net_dist = _dist3d(root_origin, target_coords)
    edsm_info = _query_edsm_system_info(target_name)

    info_table = Table(box=None, show_header=False, pad_edge=False, padding=(0, 2, 0, 2))
    info_table.add_column("Field", style="bold cyan")
    info_table.add_column("Value", style="white")
    info_table.add_row("Target System", f"[bold green]{target_name}[/bold green]")
    info_table.add_row(
        "Coordinates",
        f"({target_coords[0]:.2f}, {target_coords[1]:.2f}, {target_coords[2]:.2f})  [dim][{net_dist:.1f} ly from {root_name}][/dim]",
    )
    if best_spoke:
        info_table.add_row(
            "Frontier Metrics",
            f"dens={best_spoke['density_per_mly3']}/Mly3  sp={best_spoke['sparseness']}  "
            f"n={best_spoke['count']}  max={best_spoke['max_dist']}ly  gap={best_spoke['gap_from_edge']}ly",
        )
        lbl = str(best_spoke.get("label", ""))
        parts = lbl.strip("()").split(",")
        if len(parts) == 3:
            try:
                dx, dy, dz = float(parts[0]), float(parts[1]), float(parts[2])
                norm = math.sqrt(dx * dx + dy * dy + dz * dz) or 1.0
                ax = target_coords[0] + 100.0 * (dx / norm)
                ay = target_coords[1] + 100.0 * (dy / norm)
                az = target_coords[2] + 100.0 * (dz / norm)
                info_table.add_row(
                    "Heading / Aim Point",
                    f"{lbl}  ->  ({ax:.2f}, {ay:.2f}, {az:.2f})  [dim][+100 ly][/dim]",
                )
            except ValueError:
                pass
    info_table.add_row("Primary Star Type", str(edsm_info["star_type"]))
    info_table.add_row("Known Bodies (EDSM)", str(edsm_info["body_count"]))
    info_table.add_row("Allegiance / Security", f"{edsm_info['allegiance']} / {edsm_info['security']}")

    console.print()
    console.print("[bold cyan]Frontier Target Summary[/bold cyan]")
    console.print(info_table)

    jumps = _build_carrier_jumps(route, max_jump_ly=500.0)
    if jumps:
        fc_table = Table(box=None, pad_edge=False, padding=(0, 2, 0, 2), header_style="dim")
        fc_table.add_column("Hop", justify="right", style="bold")
        fc_table.add_column("From", style="dim")
        fc_table.add_column("To (Carrier Waypoint)", style="bold green")
        fc_table.add_column("Leg (ly)", justify="right", style="yellow")
        fc_table.add_column("From Origin (ly)", justify="right", style="cyan")
        for hop, frm, to, leg, cum in jumps:
            fc_table.add_row(str(hop), frm, to, f"{leg:.2f}", f"{cum:.2f}")
        console.print()
        console.print("[bold cyan]Fleet Carrier Jump Route (<= 500 ly/hop)[/bold cyan]")
        console.print(fc_table)


if __name__ == "__main__":
    raise SystemExit(main())
