"""Business-logic-independent reference TestWorker proving full harness & store lifecycle."""

from __future__ import annotations

import argparse
import hashlib
import json
import signal
import sys
import threading
import uuid
from collections.abc import Sequence
from pathlib import Path

from ed_smoke_harness.preflight import run_preflight
from ed_smoke_harness.reporter import WorkerReporter
from ed_smoke_harness.store import DiagnosticsStore, collect_ecosystem_versions


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m ed_smoke_harness.workers.test_worker",
        description="Business-logic-independent TestWorker verifying harness & DB CRUD.",
    )
    parser.add_argument(
        "--base-url",
        default="http://michael-desktop:8080",
        help="Target ed-telemetry base URL (used for metadata stamping).",
    )
    parser.add_argument(
        "--db-path",
        default=".local/db/diagnostics.db",
        help="Path to shared diagnostics SQLite database.",
    )
    parser.add_argument(
        "--telemetry-version",
        default=None,
        help="Explicit ed-telemetry version string (skips live /api/v1/health version probe).",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=1.0,
        help="Heartbeat interval in seconds (default: 1.0).",
    )
    parser.add_argument(
        "--max-ticks",
        type=int,
        default=0,
        help="Stop automatically after N synthetic ticks (0 = run until SIGTERM/SIGINT).",
    )
    parser.add_argument(
        "--emit-test-anomaly",
        action="store_true",
        help="Record one synthetic anomaly on tick 1 and verify read-back via DiagnosticsStore.",
    )
    return parser


def _resolve_telemetry_version(base_url: str, explicit_version: str | None) -> str:
    if explicit_version:
        return explicit_version
    probe = run_preflight(base_url=base_url, expected_version="", timeout_s=2.0)
    return probe.observed_version or "unknown"


def main(argv: Sequence[str] | None = None) -> int:
    """Run TestWorker lifecycle until SIGINT/SIGTERM or --max-ticks."""
    args = _build_parser().parse_args(argv)
    reporter = WorkerReporter("test_worker")
    stop_event = threading.Event()

    def _handle_signal(signum: int, _frame: object) -> None:
        reporter.info("signal_received", signum=signum)
        stop_event.set()

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    session_uuid = str(uuid.uuid4())
    telemetry_ver = _resolve_telemetry_version(args.base_url, args.telemetry_version)
    versions = collect_ecosystem_versions(ed_telemetry_version=telemetry_ver)
    ticks = 0

    with DiagnosticsStore(Path(args.db_path)) as store:
        session_id = store.open_session(
            session_uuid=session_uuid,
            worker_name="test_worker",
            target_url=args.base_url,
            versions=versions,
        )
        reporter.info(
            "started",
            session_id=session_id,
            uuid=session_uuid[:8],
            ed_telemetry=telemetry_ver,
        )

        exit_status = "clean"
        try:
            while not stop_event.is_set():
                ticks += 1
                store.record_event_count(
                    session_id=session_id,
                    event_type="TestHeartbeat",
                    topic="harness.synthetic",
                )
                if ticks == 1 and args.emit_test_anomaly:
                    raw_payload = json.dumps({"tick": ticks, "synthetic": True})
                    raw_hash = hashlib.sha256(raw_payload.encode("utf-8")).hexdigest()[:16]
                    store.record_anomaly(
                        session_id=session_id,
                        category="synthetic_test",
                        detail="Synthetic harness anomaly verification",
                        raw_payload_json=raw_payload,
                        raw_hash=raw_hash,
                        source_event_id=f"synthetic_{ticks}",
                    )
                    verified = store.query_anomalies(session_id=session_id, limit=5)
                    reporter.warn(
                        "anomaly_recorded",
                        category="synthetic_test",
                        verified=len(verified),
                        raw_hash=raw_hash,
                    )

                reporter.info("heartbeat", session_id=session_id, ticks=ticks)

                if args.max_ticks > 0 and ticks >= args.max_ticks:
                    break

                stop_event.wait(timeout=max(0.05, args.interval))
        except Exception as exc:  # pragma: no cover - defensive cleanup path
            exit_status = "error"
            reporter.error("worker_failed", error=str(exc))
            raise
        finally:
            store.close_session(
                session_id=session_id,
                exit_status=exit_status,
                last_cursor_id=ticks,
            )
            reporter.info(
                "stopped",
                session_id=session_id,
                ticks=ticks,
                status=exit_status,
            )

    return 0


if __name__ == "__main__":
    sys.exit(main())
