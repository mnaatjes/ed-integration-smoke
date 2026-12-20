"""Single-pass streaming aggregator and selective retainer for Spansh galaxy dumps."""

from __future__ import annotations

import argparse
import json
import resource
import sqlite3
import time
import urllib.request
import zlib
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, BinaryIO

from rich.console import Console
from rich.live import Live
from rich.table import Table

DEFAULT_URL = "https://downloads.spansh.co.uk/galaxy_1month.json.gz"
DEFAULT_DB = Path("data/spansh/exobio_priors.db")
DEFAULT_SUMMARY = Path("data/spansh/exobio_frequency_summary.json")


@dataclass
class StreamStats:
    """Live counters and health metrics for the streaming pass."""

    total_compressed_bytes: int = 0
    compressed_bytes_read: int = 0
    systems_processed: int = 0
    planets_retained: int = 0
    bio_bodies_found: int = 0
    parse_errors: int = 0
    start_time: float = field(default_factory=time.monotonic)
    star_planet_counts: dict[str, Counter[str]] = field(
        default_factory=lambda: defaultdict(Counter)
    )
    star_bio_counts: dict[str, Counter[str]] = field(default_factory=lambda: defaultdict(Counter))
    genus_counts: Counter[str] = field(default_factory=Counter)


def _rss_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0


def _format_size(num_bytes: int) -> str:
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024.0:.1f} KB"
    return f"{num_bytes / (1024.0 * 1024.0):.2f} MB"


def _init_db(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS systems (
            id64 INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            body_count INTEGER,
            primary_star_type TEXT,
            spectral_class TEXT,
            solar_masses REAL,
            star_temp_k REAL,
            luminosity TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS planets (
            id64 INTEGER PRIMARY KEY,
            system_id64 INTEGER NOT NULL,
            name TEXT NOT NULL,
            planet_class TEXT,
            is_landable INTEGER,
            atmosphere_type TEXT,
            surface_temp_k REAL,
            gravity REAL,
            distance_to_arrival REAL,
            semi_major_axis REAL,
            bio_signals INTEGER NOT NULL DEFAULT 0,
            genuses_json TEXT
        )
        """
    )
    conn.commit()


def _extract_primary_star(bodies: list[dict[str, Any]]) -> dict[str, Any] | None:
    for body in bodies:
        if body.get("type") == "Star" and body.get("mainStar"):
            return body
    for body in bodies:
        if body.get("type") == "Star":
            return body
    return None


def process_system(
    system: dict[str, Any],
    stats: StreamStats,
    sys_batch: list[tuple[Any, ...]],
    planet_batch: list[tuple[Any, ...]],
) -> None:
    """Update in-memory frequency tables and queue retained rows for SQLite."""
    stats.systems_processed += 1
    bodies = system.get("bodies") or []
    if not isinstance(bodies, list):
        return

    primary = _extract_primary_star(bodies)
    star_type = str(primary.get("subType")) if primary and primary.get("subType") else "Unknown"

    sys_id = system.get("id64")
    if sys_id is not None:
        sys_batch.append(
            (
                int(sys_id),
                str(system.get("name") or ""),
                system.get("bodyCount"),
                star_type,
                primary.get("spectralClass") if primary else None,
                primary.get("solarMasses") if primary else None,
                primary.get("surfaceTemperature") if primary else None,
                primary.get("luminosity") if primary else None,
            )
        )

    for body in bodies:
        if body.get("type") != "Planet":
            continue
        pclass = str(body.get("subType") or "Unknown")
        stats.star_planet_counts[star_type][pclass] += 1

        sig_block = body.get("signals") or {}
        sig_map = sig_block.get("signals") if isinstance(sig_block, dict) else {}
        bio_count = (
            int(sig_map.get("$SAA_SignalType_Biological;", 0))
            if isinstance(sig_map, dict)
            else 0
        )
        genuses = sig_block.get("genuses") if isinstance(sig_block, dict) else None

        if bio_count > 0:
            stats.bio_bodies_found += 1
            stats.star_bio_counts[star_type][pclass] += 1
            if isinstance(genuses, list):
                for g in genuses:
                    stats.genus_counts[str(g)] += 1

        body_id64 = body.get("id64")
        if body_id64 is not None and sys_id is not None:
            stats.planets_retained += 1
            planet_batch.append(
                (
                    int(body_id64),
                    int(sys_id),
                    str(body.get("name") or ""),
                    pclass,
                    1 if body.get("isLandable") else 0,
                    body.get("atmosphereType"),
                    body.get("surfaceTemperature"),
                    body.get("gravity"),
                    body.get("distanceToArrival"),
                    body.get("semiMajorAxis"),
                    bio_count,
                    json.dumps(genuses) if isinstance(genuses, list) else None,
                )
            )


def _flush_batches(
    conn: sqlite3.Connection,
    sys_batch: list[tuple[Any, ...]],
    planet_batch: list[tuple[Any, ...]],
) -> None:
    if sys_batch:
        conn.executemany(
            """
            INSERT OR REPLACE INTO systems (
                id64, name, body_count, primary_star_type,
                spectral_class, solar_masses, star_temp_k, luminosity
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            sys_batch,
        )
        sys_batch.clear()
    if planet_batch:
        conn.executemany(
            """
            INSERT OR REPLACE INTO planets (
                id64, system_id64, name, planet_class, is_landable,
                atmosphere_type, surface_temp_k, gravity,
                distance_to_arrival, semi_major_axis, bio_signals, genuses_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            planet_batch,
        )
        planet_batch.clear()
    conn.commit()


def _render_dashboard(stats: StreamStats, db_path: Path, max_systems: int | None) -> Table:
    elapsed = max(0.001, time.monotonic() - stats.start_time)
    mb_read = stats.compressed_bytes_read / (1024.0 * 1024.0)
    mb_per_s = mb_read / elapsed
    sys_per_s = stats.systems_processed / elapsed
    db_size = db_path.stat().st_size if db_path.exists() else 0

    if max_systems and max_systems > 0:
        pct = min(100.0, (stats.systems_processed / max_systems) * 100.0)
    elif stats.total_compressed_bytes > 0:
        pct = min(100.0, (stats.compressed_bytes_read / stats.total_compressed_bytes) * 100.0)
    else:
        pct = 0.0

    table = Table(title="Spansh Single-Pass Exobiology Streamer", expand=False)
    table.add_column("Metric", style="bold cyan", no_wrap=True)
    table.add_column("Value", style="bold green")
    table.add_row("Progress", f"{pct:.2f}% ({mb_read:.2f} MB compressed)")
    table.add_row("Systems Processed", f"{stats.systems_processed:,}")
    table.add_row(
        "Planets Retained",
        f"{stats.planets_retained:,} (bio bodies: {stats.bio_bodies_found:,})",
    )
    table.add_row("Stored DB Size", _format_size(db_size))
    table.add_row("Throughput", f"{sys_per_s:.1f} sys/s | {mb_per_s:.2f} MB/s")
    table.add_row("Health", f"errors={stats.parse_errors} | RSS={_rss_mb():.1f} MB")
    return table


def stream_spansh_stream(
    stream: BinaryIO,
    *,
    db_path: Path,
    summary_path: Path,
    total_compressed_bytes: int = 0,
    max_systems: int | None = None,
    batch_size: int = 500,
    chunk_size: int = 65536,
    show_live: bool = True,
) -> StreamStats:
    """Decompress and aggregate a Spansh .json.gz stream in a single pass."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.parent.mkdir(parents=True, exist_ok=True)

    stats = StreamStats(total_compressed_bytes=total_compressed_bytes)
    dec = zlib.decompressobj(16 + zlib.MAX_WBITS)
    buf = ""
    sys_batch: list[tuple[Any, ...]] = []
    planet_batch: list[tuple[Any, ...]] = []

    conn = sqlite3.connect(db_path)
    _init_db(conn)

    console = Console()
    live_ctx = (
        Live(_render_dashboard(stats, db_path, max_systems), console=console, refresh_per_second=4)
        if show_live
        else None
    )

    try:
        if live_ctx is not None:
            live_ctx.__enter__()
        while True:
            if max_systems is not None and stats.systems_processed >= max_systems:
                break
            chunk = stream.read(chunk_size)
            if not chunk:
                break
            stats.compressed_bytes_read += len(chunk)
            buf += dec.decompress(chunk).decode("utf-8", errors="replace")

            while "\n" in buf:
                line, buf = buf.split("\n", 1)
                text = line.strip().rstrip(",")
                if not text or text in ("[", "]"):
                    continue
                try:
                    obj = json.loads(text)
                except json.JSONDecodeError:
                    stats.parse_errors += 1
                    continue
                if isinstance(obj, dict):
                    process_system(obj, stats, sys_batch, planet_batch)
                if len(sys_batch) >= batch_size:
                    _flush_batches(conn, sys_batch, planet_batch)
                if max_systems is not None and stats.systems_processed >= max_systems:
                    break

            if live_ctx is not None:
                live_ctx.update(_render_dashboard(stats, db_path, max_systems))

        _flush_batches(conn, sys_batch, planet_batch)
        if live_ctx is not None:
            live_ctx.update(_render_dashboard(stats, db_path, max_systems))
    finally:
        if live_ctx is not None:
            live_ctx.__exit__(None, None, None)
        conn.close()

    summary = {
        "systems_processed": stats.systems_processed,
        "planets_retained": stats.planets_retained,
        "bio_bodies_found": stats.bio_bodies_found,
        "parse_errors": stats.parse_errors,
        "star_planet_counts": {k: dict(v) for k, v in stats.star_planet_counts.items()},
        "star_bio_counts": {k: dict(v) for k, v in stats.star_bio_counts.items()},
        "genus_counts": dict(stats.genus_counts),
    }
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="exobio_spansh_stream",
        description="Stream Spansh .json.gz dump in a single pass to SQLite + frequency summary.",
    )
    parser.add_argument("--url", default=DEFAULT_URL, help="Spansh .json.gz URL")
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB, help="Output SQLite DB path")
    parser.add_argument(
        "--summary-path", type=Path, default=DEFAULT_SUMMARY, help="Output JSON summary path"
    )
    parser.add_argument(
        "--max-systems", type=int, default=None, help="Optional cap on systems to process"
    )
    parser.add_argument(
        "--batch-size", type=int, default=500, help="SQLite commit batch size (default: 500)"
    )
    args = parser.parse_args()

    req = urllib.request.Request(args.url, headers={"User-Agent": "exobio-scout/0.1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        total_bytes = int(resp.headers.get("Content-Length") or 0)
        stream_spansh_stream(
            resp,
            db_path=args.db_path,
            summary_path=args.summary_path,
            total_compressed_bytes=total_bytes,
            max_systems=args.max_systems,
            batch_size=args.batch_size,
            show_live=True,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
