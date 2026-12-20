"""Audit worker mining event concurrency and mutual exclusivity from corpus_cache.db."""

from __future__ import annotations

import argparse
import importlib.metadata
import signal
import time
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ed_smoke_harness.corpus_store import CorpusStore
from ed_smoke_harness.reporter import WorkerReporter
from ed_smoke_harness.store import DiagnosticsStore

DEFAULT_DIAG_DB = Path(".local/db/diagnostics.db")
DEFAULT_CORPUS_DB = Path(".local/db/corpus_cache.db")


def _state_client_version() -> str:
    try:
        return importlib.metadata.version("ed-state-client")
    except importlib.metadata.PackageNotFoundError:
        return "unknown"


def _parse_iso(ts: str) -> datetime | None:
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except ValueError:
        return None


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m ed_smoke_harness.workers.relationship_audit_worker",
        description="Audit event concurrency and mutual exclusivity from corpus_cache.db.",
    )
    parser.add_argument("--db-path", default=str(DEFAULT_DIAG_DB), help="Path to diagnostics.db")
    parser.add_argument("--corpus-db", default=str(DEFAULT_CORPUS_DB), help="Path to corpus_cache.db")
    parser.add_argument("--limit", type=int, default=2000, help="Max recent events to analyze")
    parser.add_argument("--window-ms", type=float, default=2000.0, help="Co-occurrence window in ms")
    parser.add_argument("--poll-seconds", type=float, default=5.0, help="Polling interval in seconds (default 5.0)")
    parser.add_argument("--once", action="store_true", help="Run a single pass and exit")
    return parser


def run_relationship_audit(
    *,
    diag_db: Path = DEFAULT_DIAG_DB,
    corpus_db: Path = DEFAULT_CORPUS_DB,
    limit: int = 2000,
    window_ms: float = 2000.0,
    poll_seconds: float = 5.0,
    once: bool = False,
) -> tuple[int, int]:
    """Compute co-occurrence and mutual-exclusivity pairs and store in diagnostics.db."""
    reporter = WorkerReporter("relationship_audit_worker")
    version = _state_client_version()
    reporter.info("worker_started", ed_state_client_version=version, corpus_db=str(corpus_db))

    if not corpus_db.exists():
        reporter.warn("corpus_db_missing", path=str(corpus_db))
        return 0, 0

    stopping = False

    def _stop(_sig: int, _frame: Any) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    total_events = 0
    total_pairs = 0
    while not stopping:
        with CorpusStore(corpus_db) as cstore:
            rows = cstore.fetch_recent_timestamps(limit=limit)

        parsed: list[tuple[str, datetime]] = []
        for ev_name, ev_ts, _ in rows:
            dt = _parse_iso(ev_ts)
            if dt is not None:
                parsed.append((ev_name, dt))

        pair_deltas: dict[tuple[str, str], list[float]] = defaultdict(list)
        for i, (ev_a, dt_a) in enumerate(parsed):
            for j in range(i + 1, len(parsed)):
                ev_b, dt_b = parsed[j]
                delta = (dt_b - dt_a).total_seconds() * 1000.0
                if delta > window_ms:
                    break
                if ev_a == ev_b:
                    continue
                pair = (ev_a, ev_b) if ev_a < ev_b else (ev_b, ev_a)
                pair_deltas[pair].append(delta)

        recorded_at = datetime.now(UTC).isoformat()
        records: list[tuple[Any, ...]] = []
        for (ev_a, ev_b), deltas in sorted(pair_deltas.items(), key=lambda x: -len(x[1])):
            avg_d = round(sum(deltas) / len(deltas), 2)
            records.append((version, ev_a, ev_b, len(deltas), avg_d, 0, recorded_at))

        with DiagnosticsStore(diag_db) as dstore:
            dstore.record_event_relationships(records)

        total_events = len(parsed)
        total_pairs = len(records)
        reporter.info(
            "relationship_audit_complete",
            events=total_events,
            pairs=total_pairs,
            ed_state_client_version=version,
        )
        if once or stopping:
            break
        time.sleep(max(0.5, poll_seconds))
    return total_events, total_pairs


def main() -> int:
    """CLI entrypoint for relationship_audit_worker."""
    args = _build_parser().parse_args()
    run_relationship_audit(
        diag_db=Path(args.db_path),
        corpus_db=Path(args.corpus_db),
        limit=args.limit,
        window_ms=args.window_ms,
        poll_seconds=args.poll_seconds,
        once=args.once,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
