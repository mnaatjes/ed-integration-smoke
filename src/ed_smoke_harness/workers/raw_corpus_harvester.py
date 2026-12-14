"""Headless worker harvesting raw ed-telemetry /api/v1/events/query rows into CorpusStore."""

from __future__ import annotations

import argparse
import json
import signal
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from ed_smoke_harness.corpus_store import CorpusStore
from ed_smoke_harness.preflight import run_preflight
from ed_smoke_harness.reporter import WorkerReporter
from ed_smoke_harness.store import DiagnosticsStore, collect_ecosystem_versions

SOURCE_ENDPOINT = "/api/v1/events/query"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m ed_smoke_harness.workers.raw_corpus_harvester",
        description="Harvest raw ed-telemetry /api/v1/events/query rows into local CorpusStore.",
    )
    parser.add_argument(
        "--base-url",
        default="http://michael-desktop:8080",
        help="Target ed-telemetry base URL.",
    )
    parser.add_argument(
        "--db-path",
        default=".local/db/diagnostics.db",
        help="Path to shared DiagnosticsStore SQLite database.",
    )
    parser.add_argument(
        "--corpus-db-path",
        default=".local/db/corpus_cache.db",
        help="Path to local CorpusStore SQLite database.",
    )
    parser.add_argument(
        "--telemetry-version",
        default=None,
        help="Canonical ed-telemetry producer_version filter and stamp.",
    )
    parser.add_argument(
        "--poll-interval",
        type=float,
        default=5.0,
        help="Seconds to sleep between polls when caught up (default: 5.0).",
    )
    parser.add_argument(
        "--batch-limit",
        type=int,
        default=500,
        help="Maximum rows requested per HTTP batch (default: 500).",
    )
    parser.add_argument(
        "--max-batches",
        type=int,
        default=0,
        help="Stop automatically after N poll batches (0 = run until SIGTERM/SIGINT).",
    )
    return parser


def _resolve_telemetry_version(base_url: str, explicit_version: str | None) -> str:
    if explicit_version:
        return explicit_version
    probe = run_preflight(base_url=base_url, expected_version="", timeout_s=2.0)
    return probe.observed_version or "unknown"


def _fetch_batch(
    base_url: str,
    *,
    since_id: int,
    producer_version: str | None,
    limit: int,
    timeout_s: float = 10.0,
) -> list[dict[str, Any]]:
    params: dict[str, str] = {
        "since_id": str(since_id),
        "order": "asc",
        "limit": str(limit),
    }
    if producer_version and producer_version != "unknown":
        params["producer_version"] = producer_version

    query_str = urllib.parse.urlencode(params)
    url = f"{base_url.rstrip('/')}{SOURCE_ENDPOINT}?{query_str}"
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        body = resp.read().decode("utf-8", errors="replace")

    parsed: Any = json.loads(body)
    if not isinstance(parsed, list):
        raise ValueError(f"Expected JSON list from {url}, got {type(parsed).__name__}")
    return [row for row in parsed if isinstance(row, dict)]


def main(argv: Sequence[str] | None = None) -> int:
    """Run raw_corpus_harvester until SIGINT/SIGTERM or --max-batches."""
    args = _build_parser().parse_args(argv)
    reporter = WorkerReporter("raw_corpus_harvester")
    stop_event = threading.Event()

    def _handle_signal(signum: int, _frame: object) -> None:
        reporter.info("signal_received", signum=signum)
        stop_event.set()

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    base_url = args.base_url.rstrip("/")
    session_uuid = str(uuid.uuid4())
    telemetry_ver = _resolve_telemetry_version(base_url, args.telemetry_version)
    versions = collect_ecosystem_versions(ed_telemetry_version=telemetry_ver)
    batches = 0
    total_inserted = 0

    with (
        DiagnosticsStore(Path(args.db_path)) as diag_store,
        CorpusStore(Path(args.corpus_db_path)) as corpus_store,
    ):
        corpus_cursor = corpus_store.get_last_source_id(base_url, SOURCE_ENDPOINT) or 0
        diag_cursor = diag_store.get_last_cursor(base_url, "raw_corpus_harvester") or 0
        cursor = max(corpus_cursor, diag_cursor)

        session_id = diag_store.open_session(
            session_uuid=session_uuid,
            worker_name="raw_corpus_harvester",
            target_url=base_url,
            versions=versions,
        )
        reporter.info(
            "started",
            session_id=session_id,
            ed_telemetry=telemetry_ver,
            cursor=cursor,
            endpoint=SOURCE_ENDPOINT,
        )

        exit_status = "clean"
        try:
            while not stop_event.is_set():
                batches += 1
                try:
                    rows = _fetch_batch(
                        base_url,
                        since_id=cursor,
                        producer_version=telemetry_ver,
                        limit=args.batch_limit,
                    )
                except (
                    urllib.error.URLError,
                    urllib.error.HTTPError,
                    TimeoutError,
                    OSError,
                    json.JSONDecodeError,
                    ValueError,
                ) as exc:
                    diag_store.record_anomaly(
                        session_id=session_id,
                        category="harvest_poll_error",
                        detail=str(exc),
                    )
                    reporter.warn("poll_error", cursor=cursor, error=str(exc))
                    if args.max_batches > 0 and batches >= args.max_batches:
                        break
                    stop_event.wait(timeout=max(0.1, args.poll_interval))
                    continue

                if rows:
                    inserted = corpus_store.upsert_events(
                        source_url=base_url,
                        source_endpoint=SOURCE_ENDPOINT,
                        events=rows,
                        default_producer_version=telemetry_ver,
                    )
                    total_inserted += inserted
                    cursor = max(cursor, max(int(r["id"]) for r in rows))

                    topic_counts = Counter(str(r.get("topic", "unknown")) for r in rows)
                    for topic, cnt in topic_counts.items():
                        diag_store.record_event_count(
                            session_id=session_id,
                            event_type="RawEvent",
                            topic=topic,
                            delta=cnt,
                        )

                    reporter.info(
                        "synced",
                        batch=len(rows),
                        inserted=inserted,
                        total=total_inserted,
                        cursor=cursor,
                    )

                if args.max_batches > 0 and batches >= args.max_batches:
                    break

                # Drain immediately while full batches arrive; sleep when caught up
                if len(rows) < args.batch_limit:
                    stop_event.wait(timeout=max(0.1, args.poll_interval))
        except Exception as exc:  # pragma: no cover - defensive cleanup path
            exit_status = "error"
            reporter.error("worker_failed", error=str(exc))
            raise
        finally:
            diag_store.close_session(
                session_id=session_id,
                exit_status=exit_status,
                last_cursor_id=cursor,
            )
            reporter.info(
                "stopped",
                session_id=session_id,
                inserted=total_inserted,
                cursor=cursor,
                status=exit_status,
            )

    return 0


if __name__ == "__main__":
    sys.exit(main())
