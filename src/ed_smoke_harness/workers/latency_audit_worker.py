"""Audit worker tracking event propagation latency and inter-event deltas."""

from __future__ import annotations

import argparse
import importlib.metadata
import signal
import time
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
        prog="python -m ed_smoke_harness.workers.latency_audit_worker",
        description="Audit event propagation latency and sequence deltas from corpus_cache.db.",
    )
    parser.add_argument("--db-path", default=str(DEFAULT_DIAG_DB), help="Path to diagnostics.db")
    parser.add_argument("--corpus-db", default=str(DEFAULT_CORPUS_DB), help="Path to corpus_cache.db")
    parser.add_argument("--limit", type=int, default=2000, help="Max recent events to analyze")
    parser.add_argument("--poll-seconds", type=float, default=5.0, help="Polling interval in seconds (default 5.0)")
    parser.add_argument("--once", action="store_true", help="Run a single pass and exit")
    return parser


def run_latency_audit(
    *,
    diag_db: Path = DEFAULT_DIAG_DB,
    corpus_db: Path = DEFAULT_CORPUS_DB,
    limit: int = 2000,
    poll_seconds: float = 5.0,
    once: bool = False,
) -> tuple[int, float]:
    """Compute ingest latency and inter-event delta_ms and store in diagnostics.db."""
    reporter = WorkerReporter("latency_audit_worker")
    version = _state_client_version()
    reporter.info("worker_started", ed_state_client_version=version, corpus_db=str(corpus_db))

    if not corpus_db.exists():
        reporter.warn("corpus_db_missing", path=str(corpus_db))
        return 0, 0.0

    stopping = False

    def _stop(_sig: int, _frame: Any) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    total_scanned = 0
    avg_ms = 0.0
    while not stopping:
        with CorpusStore(corpus_db) as cstore:
            rows = cstore.fetch_recent_timestamps(limit=limit)

        recorded_at = datetime.now(UTC).isoformat()
        records: list[tuple[Any, ...]] = []
        prev_dt: datetime | None = None
        ingest_vals: list[float] = []

        for ev_name, ev_ts, created_at in rows:
            dt_ev = _parse_iso(ev_ts)
            dt_cr = _parse_iso(created_at)
            ingest_ms: float | None = None
            if dt_ev and dt_cr:
                ingest_ms = round((dt_cr - dt_ev).total_seconds() * 1000.0, 2)
                ingest_vals.append(ingest_ms)
            delta_ms: float | None = None
            if dt_ev and prev_dt:
                delta_ms = round((dt_ev - prev_dt).total_seconds() * 1000.0, 2)
            if dt_ev:
                prev_dt = dt_ev
            records.append((version, ev_name, ev_ts, created_at, ingest_ms, delta_ms, recorded_at))

        with DiagnosticsStore(diag_db) as dstore:
            dstore.record_event_latencies(records)

        total_scanned = len(records)
        avg_ms = round(sum(ingest_vals) / len(ingest_vals), 2) if ingest_vals else 0.0
        reporter.info(
            "latency_audit_complete",
            scanned=total_scanned,
            avg_ingest_ms=avg_ms,
            ed_state_client_version=version,
        )
        if once or stopping:
            break
        time.sleep(max(0.5, poll_seconds))
    return total_scanned, avg_ms


def main() -> int:
    """CLI entrypoint for latency_audit_worker."""
    args = _build_parser().parse_args()
    run_latency_audit(
        diag_db=Path(args.db_path),
        corpus_db=Path(args.corpus_db),
        limit=args.limit,
        poll_seconds=args.poll_seconds,
        once=args.once,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
