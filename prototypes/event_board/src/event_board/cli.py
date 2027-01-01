"""RFC 0031 compliant CLI entrypoint for the event-board prototype."""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import traceback
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from event_board import __version__
from event_board.fallback import run_snapshot_fallback
from event_board.groups import CONCEPT_GROUPS
from event_board.ingress import (
    EnvelopeIngress,
    build_live_ingress,
    build_replay_ingress,
    count_replay_packets,
)
from event_board.tui import EventBoardApp

_ISSUES_URL = "https://github.com/mnaatjes/ed-integration-smoke/issues"
_VALID_GROUPS = tuple(g.key for g in CONCEPT_GROUPS)


def parse_replay_rate(raw: str) -> float:
    """Parse replay rate string ('realtime', '1x', '2x', 'max', or numeric) to multiplier."""
    cleaned = raw.strip().casefold()
    if cleaned in ("realtime", "real-time", "1x"):
        return 1.0
    if cleaned in ("max", "burst", "0", "0x"):
        return 0.0
    if cleaned.endswith("x"):
        cleaned = cleaned[:-1]
    try:
        value = float(cleaned)
    except ValueError as exc:
        raise ValueError(
            f"Invalid --rate value {raw!r}. Use 'realtime', '1x', '2x', '4x', or 'max'."
        ) from exc
    if value < 0:
        raise ValueError("--rate must be >= 0 (use 'max' or 0 for unthrottled).")
    return value


def _resolve_mode(args: argparse.Namespace) -> str:
    if args.json:
        return "json"
    if args.plain:
        return "plain"
    if args.quiet:
        return "quiet"
    if not sys.stdout.isatty():
        return "plain"
    return "tui"


def _build_parser() -> argparse.ArgumentParser:
    epilog = (
        "Examples:\n"
        "  event-board --replay .local/captures/session.jsonl\n"
        "  event-board --replay session.jsonl --rate 4x\n"
        "  event-board --replay session.jsonl --replay-delay 50\n"
        "  event-board --live --url http://localhost:8080\n"
        "  event-board --replay session.jsonl --plain --group ship\n\n"
        "Docs & Support:\n"
        "  prototypes/event_board/README.md\n"
        f"  {_ISSUES_URL}\n"
    )
    parser = argparse.ArgumentParser(
        prog="event-board",
        description="Tabbed terminal dashboard for last-known ed-event-client properties.",
        epilog=epilog,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    source = parser.add_mutually_exclusive_group()
    source.add_argument(
        "--live",
        action="store_true",
        help="Connect to live ed-telemetry SSE stream via ed-event-client.",
    )
    source.add_argument(
        "--replay",
        type=Path,
        metavar="PATH",
        help="Replay HarnessEnvelope records from .jsonl or .jsonl.gz.",
    )
    parser.add_argument(
        "--url",
        default="http://localhost:8080",
        help="Base URL for live ed-telemetry SSE stream (default: http://localhost:8080).",
    )
    parser.add_argument(
        "--api-key",
        default=os.environ.get("ED_TELEMETRY_API_KEY"),
        help="Optional API key for live ed-telemetry SSE stream.",
    )
    parser.add_argument(
        "--rate",
        default="1x",
        help="Replay speed multiplier: 'realtime'/'1x', '2x', '4x', '8x', or 'max' (default: 1x).",
    )
    parser.add_argument(
        "--realtime",
        action="store_true",
        help="Alias for --rate 1x (pace replay by envelope timestamp deltas).",
    )
    parser.add_argument(
        "--replay-delay",
        type=float,
        default=None,
        metavar="MS",
        help="Fixed delay in milliseconds per replayed packet (overrides --rate).",
    )
    parser.add_argument(
        "--group",
        choices=_VALID_GROUPS,
        default="all",
        help="Initial or fallback concept group filter (default: all).",
    )
    parser.add_argument(
        "--filter",
        default="",
        help="Substring filter applied to property, model/event, or value.",
    )
    parser.add_argument("-V", "--version", action="store_true", help="Show version and exit.")
    parser.add_argument("--json", action="store_true", help="Emit JSON snapshot to stdout.")
    parser.add_argument("--plain", action="store_true", help="Emit plain-text lines to stdout.")
    parser.add_argument("-q", "--quiet", action="store_true", help="Suppress stdout output.")
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable verbose errors.")
    parser.add_argument("--no-color", action="store_true", help="Disable ANSI colors.")
    return parser


def _print_orientation() -> None:
    sys.stdout.write(
        "event-board: Tabbed terminal dashboard for last-known ed-event-client properties.\n"
        "Examples:\n"
        "  event-board --replay .local/captures/session.jsonl --rate 2x\n"
        "  event-board --live --url http://localhost:8080\n"
        "Run 'event-board --help' for all options.\n"
    )


def _dispatch(args: argparse.Namespace) -> int:
    if args.version:
        sys.stdout.write(f"event-board {__version__}\n")
        return 0

    if not args.live and args.replay is None:
        _print_orientation()
        return 0

    replay_rate = 1.0 if args.realtime else parse_replay_rate(args.rate)
    if args.replay_delay is not None and args.replay_delay < 0:
        raise ValueError("--replay-delay must be >= 0 ms.")

    ingress: EnvelopeIngress
    total_packets: int | None = None
    if args.replay is not None:
        total_packets = count_replay_packets(args.replay)
        ingress = build_replay_ingress(args.replay)
        source_mode = "REPLAY"
        source_detail = args.replay.name
    else:
        ingress = build_live_ingress(base_url=args.url, api_key=args.api_key)
        source_mode = "LIVE"
        source_detail = args.url

    mode = _resolve_mode(args)
    if mode in ("json", "plain", "quiet"):
        return asyncio.run(
            run_snapshot_fallback(
                ingress,
                mode=mode,
                group_key=args.group,
                query=args.filter,
            )
        )

    no_color = bool(args.no_color or os.environ.get("NO_COLOR") or os.environ.get("TERM") == "dumb")
    app = EventBoardApp(
        ingress,
        source_mode=source_mode,
        source_detail=source_detail,
        total_packets=total_packets,
        replay_rate=replay_rate,
        replay_delay_ms=args.replay_delay,
        no_color=no_color,
    )
    app.run()
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint with RFC 0031 error boundary."""
    parser = _build_parser()
    arg_list = list(argv) if argv is not None else sys.argv[1:]
    if arg_list == ["help"]:
        parser.print_help()
        return 0

    args = parser.parse_args(arg_list)
    try:
        return _dispatch(args)
    except (FileNotFoundError, RuntimeError, ValueError, OSError) as exc:
        sys.stderr.write(f"[ERR] {exc}\n")
        if args.verbose:
            traceback.print_exc(file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001
        log_dir = Path(".local/logs")
        log_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(tz=UTC).strftime("%Y%m%dT%H%M%SZ")
        log_path = log_dir / f"event_board_error_{stamp}.log"
        log_path.write_text(traceback.format_exc(), encoding="utf-8")
        sys.stderr.write(
            f"[ERR] Unexpected {type(exc).__name__}: {exc}\n"
            f"Log: {log_path}\n"
            f"Report: {_ISSUES_URL}\n"
        )
        return 1
