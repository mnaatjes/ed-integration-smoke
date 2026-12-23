"""CLI entrypoint (`ed-smoke-session`) for preflight, worker supervision, and diagnostics DB."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from rich.console import Console
from rich.table import Table
from rich.text import Text

from ed_smoke_harness.console import (
    render_divider,
    render_preflight,
    render_workers_table,
    worker_color,
)
from ed_smoke_harness.preflight import (
    PreflightResult,
    resolve_expected_telemetry_version,
    run_preflight,
)
from ed_smoke_harness.registry import (
    RegistryValidationError,
    load_registry,
    select_workers,
)
from ed_smoke_harness.store import DiagnosticsStore
from ed_smoke_harness.supervisor import ForegroundSupervisor

DEFAULT_REGISTRY_PATH = Path("smoke_registry.toml")
DEFAULT_PYPROJECT_PATH = Path("pyproject.toml")
DEFAULT_DB_PATH = Path(".local/db/diagnostics.db")


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ed-smoke-session",
        description="Declarative smoke-testing harness, preflight gate, and diagnostics CLI.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # 1. start
    start_p = sub.add_parser(
        "start",
        help="Run read-only preflight gate and supervise enabled workers in foreground.",
    )
    start_p.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY_PATH)
    start_p.add_argument("--pyproject", type=Path, default=DEFAULT_PYPROJECT_PATH)
    start_p.add_argument("--base-url", default=None)
    start_p.add_argument("--profile", default="default")
    start_p.add_argument("--only", nargs="+", default=())
    start_p.add_argument("--skip-preflight", action="store_true")
    start_p.add_argument("--no-mirror", action="store_true")
    start_p.add_argument("--monitor-console", action="store_true")
    start_p.add_argument("--otlp", action="store_true")
    start_p.add_argument("--metrics-path", type=Path, default=Path(".local/metrics.jsonl"))

    # 2. check
    check_p = sub.add_parser(
        "check",
        help="Run read-only HTTP health and version parity check only (exit 0/1).",
    )
    check_p.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY_PATH)
    check_p.add_argument("--pyproject", type=Path, default=DEFAULT_PYPROJECT_PATH)
    check_p.add_argument("--base-url", default=None)
    check_p.add_argument("--json", dest="as_json", action="store_true")

    # 3. list
    list_p = sub.add_parser(
        "list",
        help="Validate smoke_registry.toml and display registered workers.",
    )
    list_p.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY_PATH)
    list_p.add_argument("--profile", default=None)

    # 4. db
    db_p = sub.add_parser(
        "db",
        help="Inspect or maintain .local/db/diagnostics.db via DiagnosticsStore.",
    )
    db_sub = db_p.add_subparsers(dest="db_action", required=True)

    db_status = db_sub.add_parser("status", help="Show diagnostics DB summary statistics.")
    db_status.add_argument("--db-path", type=Path, default=DEFAULT_DB_PATH)
    db_status.add_argument("--json", dest="as_json", action="store_true")

    db_anomalies = db_sub.add_parser("anomalies", help="Query recorded diagnostic anomalies.")
    db_anomalies.add_argument("--db-path", type=Path, default=DEFAULT_DB_PATH)
    db_anomalies.add_argument("--category", default=None)
    db_anomalies.add_argument("--version", dest="ed_telemetry_version", default=None)
    db_anomalies.add_argument("--limit", type=int, default=20)
    db_anomalies.add_argument("--json", dest="as_json", action="store_true")

    db_prune = db_sub.add_parser("prune", help="Prune diagnostics sessions by age or version.")
    db_prune.add_argument("--db-path", type=Path, default=DEFAULT_DB_PATH)
    db_prune.add_argument("--days", type=int, default=None)
    db_prune.add_argument("--version", dest="ed_telemetry_version", default=None)
    db_prune.add_argument("--force", action="store_true")

    return parser


def _print_preflight(
    result: PreflightResult,
    *,
    as_json: bool = False,
    console: Console | None = None,
) -> None:
    if as_json:
        payload = {
            "ok": result.ok,
            "base_url": result.base_url,
            "expected_version": result.expected_version,
            "observed_version": result.observed_version,
            "db_ok": result.db_ok,
            "journal_dir_configured": result.journal_dir_configured,
            "errors": list(result.errors),
        }
        print(json.dumps(payload, indent=2))
        return

    render_preflight(console or Console(highlight=False), result)


def _cmd_check(args: argparse.Namespace) -> int:
    registry = load_registry(args.registry)
    base_url = args.base_url or registry.base_url
    expected_version = resolve_expected_telemetry_version(args.pyproject)
    result = run_preflight(base_url=base_url, expected_version=expected_version)
    _print_preflight(result, as_json=args.as_json)
    return 0 if result.ok else 1


def _cmd_list(args: argparse.Namespace) -> int:
    registry = load_registry(args.registry)
    workers = (
        select_workers(registry, profile=args.profile)
        if args.profile is not None
        else registry.workers
    )
    console = Console(highlight=False)
    if not workers:
        console.print("No matching workers registered.", style="yellow")
        return 0
    header = Text()
    header.append("Registry: ", style="dim cyan")
    header.append(str(args.registry), style="bold white")
    header.append(f"  (default base_url={registry.base_url})", style="dim")
    console.print(header)
    render_workers_table(console, workers, profile=args.profile, show_state=True)
    return 0


def _cmd_start(args: argparse.Namespace) -> int:
    registry = load_registry(args.registry)
    base_url = args.base_url or registry.base_url
    workers = select_workers(registry, profile=args.profile, only=tuple(args.only))
    if not workers:
        print(f"No enabled workers selected for profile={args.profile!r}.", file=sys.stderr)
        return 1

    console = Console(highlight=False)
    expected_version = resolve_expected_telemetry_version(args.pyproject)
    resolved_telemetry_version = expected_version
    if not args.skip_preflight:
        preflight = run_preflight(base_url=base_url, expected_version=expected_version)
        _print_preflight(preflight, console=console)
        if not preflight.ok:
            return 1
        if preflight.observed_version:
            resolved_telemetry_version = preflight.observed_version

    render_workers_table(console, workers, profile=args.profile, show_state=False)
    render_divider(console, "Live Worker Stream  (Ctrl+C to stop)")

    context = {
        "base_url": base_url,
        "api_key": os.environ.get("ED_API_KEY", ""),
        "log_dir": registry.log_dir,
        "db_dir": registry.db_dir,
        "telemetry_version": resolved_telemetry_version,
    }
    from ed_smoke_harness.observability import HarnessMonitor

    monitor = HarnessMonitor(
        metrics_path=args.metrics_path,
        console_output=args.monitor_console,
        otlp=args.otlp,
    )
    supervisor = ForegroundSupervisor(
        workers=workers,
        context=context,
        log_dir=Path(registry.log_dir),
        db_dir=Path(registry.db_dir),
        mirror_logs=not args.no_mirror,
        monitor=monitor,
    )
    summaries = asyncio.run(supervisor.run())

    render_divider(console, "Session Summary")
    summary_table = Table(box=None, pad_edge=False, padding=(0, 2, 0, 2), header_style="dim")
    summary_table.add_column("WORKER", no_wrap=True)
    summary_table.add_column("EXIT", no_wrap=True)
    summary_table.add_column("RESTARTS", no_wrap=True)
    summary_table.add_column("DURATION", no_wrap=True)
    summary_table.add_column("LOG", style="dim")
    for s in summaries:
        exit_style = "green" if s.exit_code == 0 else "bold red"
        summary_table.add_row(
            Text(s.name, style=f"bold {worker_color(s.name)}"),
            Text(str(s.exit_code), style=exit_style),
            str(s.restarts),
            f"{s.duration_s:.2f}s",
            str(s.log_path),
        )
    console.print(summary_table)
    return 0


def _cmd_db(args: argparse.Namespace) -> int:
    console = Console(highlight=False)
    with DiagnosticsStore(args.db_path) as store:
        if args.db_action == "status":
            summary = store.get_summary()
            if args.as_json:
                print(json.dumps(summary, indent=2))
            else:
                kb = summary["file_size_bytes"] / 1024.0
                console.print("Diagnostics DB Status", style="bold white")
                tbl = Table(box=None, show_header=False, pad_edge=False, padding=(0, 2, 0, 2))
                tbl.add_column("k", style="dim cyan", width=18)
                tbl.add_column("v", style="bright_white")
                tbl.add_row("Path", str(summary["db_path"]))
                tbl.add_row("File Size", f"{kb:.2f} KB ({summary['file_size_bytes']:,} bytes)")
                tbl.add_row("Total Sessions", f"{summary['total_sessions']:,}")
                tbl.add_row("Total Counts", f"{summary['total_event_counts']:,}")
                tbl.add_row("Total Obs", f"{summary['total_observations']:,}")
                tbl.add_row("Total Anomalies", f"{summary['total_anomalies']:,}")
                tbl.add_row(
                    "Latest Telemetry",
                    str(summary["latest_telemetry_version"] or "N/A"),
                )
                console.print(tbl)
            return 0

        if args.db_action == "anomalies":
            rows = store.query_anomalies(
                category=args.category,
                ed_telemetry_version=args.ed_telemetry_version,
                limit=args.limit,
            )
            if args.as_json:
                print(json.dumps(rows, indent=2))
            elif not rows:
                print("No anomalies recorded.")
            else:
                for row in rows:
                    print(
                        f"[{row['observed_at']}] ({row['worker_name']} "
                        f"v{row['ed_telemetry_version']}) {row['category']}: {row['detail']}"
                    )
            return 0

        if args.db_action == "prune":
            if args.days is None and args.ed_telemetry_version is None:
                print(
                    "Error: Must specify --days <N> or --version <VER> to prune.",
                    file=sys.stderr,
                )
                return 1
            if not args.force:
                confirm = input("Prune matching diagnostics sessions? [y/N]: ").strip().lower()
                if confirm not in ("y", "yes"):
                    print("Prune aborted.")
                    return 0
            deleted = store.prune_sessions(
                older_than_days=args.days,
                ed_telemetry_version=args.ed_telemetry_version,
            )
            print(f"Pruned {deleted} session(s).")
            return 0

    return 1


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for `ed-smoke-session`."""
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "check":
            return _cmd_check(args)
        if args.command == "list":
            return _cmd_list(args)
        if args.command == "start":
            return _cmd_start(args)
        if args.command == "db":
            return _cmd_db(args)
    except (RegistryValidationError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 1


if __name__ == "__main__":
    sys.exit(main())
