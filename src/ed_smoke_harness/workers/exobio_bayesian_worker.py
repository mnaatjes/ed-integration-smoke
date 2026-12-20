"""Headless worker recording exobio Bayesian regime resolutions from live journal events."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import os
import signal
import sys
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import bayesian_pipeline
import exobio_scout
from ed_event_client import StreamConfig, create_event_client
from ed_models import JournalEvent
from exobio_scout.tracker import ExobioSystemTracker, event_to_payload

from ed_smoke_harness.preflight import run_preflight
from ed_smoke_harness.reporter import WorkerReporter
from ed_smoke_harness.store import DiagnosticsStore, collect_ecosystem_versions

SOURCE_ENDPOINT = "/api/v1/events/stream"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m ed_smoke_harness.workers.exobio_bayesian_worker",
        description="Record exobio Bayesian regime resolutions to DiagnosticsStore.",
    )
    parser.add_argument("--base-url", default="http://michael-desktop:8080")
    parser.add_argument("--db-path", default=".local/db/diagnostics.db")
    parser.add_argument("--telemetry-version", default=None)
    parser.add_argument("--heartbeat-interval", type=float, default=15.0)
    parser.add_argument(
        "--max-events",
        type=int,
        default=0,
        help="Stop after N received events (0 = run until SIGTERM/SIGINT).",
    )
    parser.add_argument("--no-filter-historical", action="store_true")
    return parser


def _resolve_telemetry_version(base_url: str, explicit_version: str | None) -> str:
    if explicit_version:
        return explicit_version
    probe = run_preflight(base_url=base_url, expected_version="", timeout_s=2.0)
    return probe.observed_version or "unknown"


async def run_exobio_bayesian_worker(args: argparse.Namespace, *, raw_stream: Any = None) -> int:
    """Execute the async exobio Bayesian resolution recording lifecycle."""
    reporter = WorkerReporter("exobio_bayesian_worker")
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()

    def _on_signal(signum: int) -> None:
        reporter.info("signal_received", signum=signum)
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(NotImplementedError):
            loop.add_signal_handler(sig, _on_signal, int(sig))

    telemetry_version = _resolve_telemetry_version(args.base_url, args.telemetry_version)
    scout_version = str(exobio_scout.__version__)
    pipeline_version = str(bayesian_pipeline.__version__)
    config = StreamConfig(
        base_url=args.base_url,
        endpoint=SOURCE_ENDPOINT,
        filter_historical=not args.no_filter_historical,
        api_key=os.environ.get("ED_TELEMETRY_API_KEY") or None,
    )
    event_client = create_event_client(config=config, raw_stream=raw_stream)
    tracker = ExobioSystemTracker()
    session_uuid = f"exobio-bayesian-{uuid.uuid4().hex[:12]}"

    events_seen = 0
    snapshots_recorded = 0

    with DiagnosticsStore(Path(args.db_path)) as store:
        session_id = store.open_session(
            session_uuid=session_uuid,
            worker_name="exobio_bayesian_worker",
            target_url=args.base_url,
            versions=collect_ecosystem_versions(ed_telemetry_version=telemetry_version),
        )
        reporter.info(
            "worker_started",
            session_uuid=session_uuid,
            session_id=session_id,
            base_url=args.base_url,
            telemetry_version=telemetry_version,
            exobio_scout_version=scout_version,
            bayesian_pipeline_version=pipeline_version,
        )

        @event_client.on(JournalEvent)
        async def _on_journal(event: JournalEvent) -> None:
            nonlocal events_seen, snapshots_recorded
            events_seen += 1
            name = type(event).__name__
            snap = tracker.process(name, event_to_payload(event))
            if snap is not None:
                store.record_exobio_resolution(
                    session_id,
                    {
                        "event_name": snap.event_name,
                        "event_timestamp": snap.event_timestamp,
                        "star_system": snap.star_system,
                        "system_address": snap.system_address,
                        "regime": snap.regime,
                        "posterior": snap.posterior,
                        "halted": int(snap.halted),
                        "evidence_updates": snap.evidence_updates,
                        "priors_used": snap.priors_used,
                        "evidence_log_json": snap.evidence_log_json,
                        "body_count": snap.body_count,
                        "scanned_count": snap.scanned_count,
                        "bio_bodies": snap.bio_bodies,
                        "total_bio_signals": snap.total_bio_signals,
                        "exobio_scout_version": scout_version,
                        "bayesian_pipeline_version": pipeline_version,
                        "telemetry_version": telemetry_version,
                        "recorded_at": datetime.now(UTC).isoformat(),
                    },
                )
                snapshots_recorded += 1
                reporter.info(
                    "resolution_recorded",
                    source_event=snap.event_name,
                    star_system=snap.star_system,
                    regime=snap.regime,
                    posterior=snap.posterior,
                    scanned=snap.scanned_count,
                    body_count=snap.body_count if snap.body_count is not None else -1,
                    bio_signals=snap.total_bio_signals,
                )
            if args.max_events > 0 and events_seen >= args.max_events:
                stop_event.set()

        async def _heartbeat_loop() -> None:
            interval = max(0.5, float(args.heartbeat_interval))
            while not stop_event.is_set():
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=interval)
                except TimeoutError:
                    reporter.info(
                        "heartbeat",
                        events_seen=events_seen,
                        snapshots_recorded=snapshots_recorded,
                        regime=tracker.engine.state.regime,
                        star_system=tracker.star_system,
                    )

        hb_task = asyncio.create_task(_heartbeat_loop())
        try:
            async with event_client:
                await stop_event.wait()
        finally:
            hb_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await hb_task
            store.close_session(session_id=session_id, exit_status="clean")
            reporter.info(
                "worker_stopped",
                session_uuid=session_uuid,
                events_seen=events_seen,
                snapshots_recorded=snapshots_recorded,
            )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for exobio_bayesian_worker."""
    args = _build_parser().parse_args(argv)
    return asyncio.run(run_exobio_bayesian_worker(args))


if __name__ == "__main__":
    sys.exit(main())
