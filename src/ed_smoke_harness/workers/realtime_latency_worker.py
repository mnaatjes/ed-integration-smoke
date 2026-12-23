"""Headless worker tracking real-time per-event stage latencies, transitions, and gaps."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import os
import signal
import sys
import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from ed_event_client import GameProcessEvent, StreamConfig, create_event_client
from ed_models import JournalEvent, StatusTelemetry
from ed_monitor import DecisionObserverAdapter, JsonlSink, MonitorBus
from ed_probes import counter_record, timing_record
from ed_state_client import create_state_client

from ed_smoke_harness.reporter import WorkerReporter
from ed_smoke_harness.store import DiagnosticsStore, collect_ecosystem_versions

DEFAULT_DB_PATH = Path(".local/db/diagnostics.db")

DEFAULT_BASE_URL = "http://localhost:8080"
SOURCE_ENDPOINT = "/api/v1/stream"


@dataclass
class LatencyTracker:
    """Pure in-memory tracker for stage latencies, transitions, gaps, and state efficiency."""

    bus: MonitorBus
    source: str = "ed_smoke_harness.realtime_latency"
    prev_event_name: str | None = None
    prev_event_ns: int | None = None
    last_source_id: int | None = None
    e2e_samples_ms: list[float] = field(default_factory=list)
    mutated_count: int = 0
    noop_count: int = 0
    gap_count: int = 0

    def record_event(
        self,
        *,
        event_name: str,
        source_id: int | None,
        sse_ingest_ms: float,
        hydrate_ms: float,
        apply_event_ms: float,
        evaluate_rules_ms: float,
        state_mutated: bool,
    ) -> None:
        now_ns = time.monotonic_ns()
        total_ms = sse_ingest_ms + hydrate_ms + apply_event_ms + evaluate_rules_ms
        self.e2e_samples_ms.append(total_ms)

        for metric_name, val in (
            ("sse_ingest_ms", sse_ingest_ms),
            ("hydrate_ms", hydrate_ms),
            ("apply_event_ms", apply_event_ms),
            ("evaluate_rules_ms", evaluate_rules_ms),
            ("total_e2e_ms", total_ms),
        ):
            self.bus.emit(timing_record(self.source, metric_name, val, detail=event_name))

        if self.prev_event_name is not None and self.prev_event_ns is not None:
            delta_ms = (now_ns - self.prev_event_ns) / 1_000_000.0
            self.bus.emit(
                timing_record(
                    self.source,
                    "inter_event_delta_ms",
                    delta_ms,
                    detail=f"{self.prev_event_name}->{event_name}",
                )
            )
        self.prev_event_name = event_name
        self.prev_event_ns = now_ns

        if source_id is not None and self.last_source_id is not None:
            gap = source_id - self.last_source_id - 1
            if gap > 0:
                self.gap_count += gap
                self.bus.emit(counter_record(self.source, "sequence_gap", gap, detail=event_name))
        if source_id is not None:
            self.last_source_id = source_id

        if state_mutated:
            self.mutated_count += 1
            self.bus.emit(counter_record(self.source, "state_mutated", 1, detail=event_name))
        else:
            self.noop_count += 1
            self.bus.emit(counter_record(self.source, "state_noop", 1, detail=event_name))

    def percentiles(self) -> tuple[float, float, float]:
        if not self.e2e_samples_ms:
            return (0.0, 0.0, 0.0)
        ordered = sorted(self.e2e_samples_ms)
        n = len(ordered)
        return (
            ordered[int(0.50 * (n - 1))],
            ordered[int(0.95 * (n - 1))],
            ordered[int(0.99 * (n - 1))],
        )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ed-smoke-realtime-latency",
        description="Track real-time per-event stage latencies, transitions, and gaps.",
    )
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--db-path", default=str(DEFAULT_DB_PATH))
    parser.add_argument("--metrics-path", default=".local/metrics.jsonl")
    parser.add_argument("--telemetry-version", default="1.2.2")
    return parser


async def _run_worker(args: argparse.Namespace) -> int:
    reporter = WorkerReporter("realtime_latency_worker")
    bus = MonitorBus()
    bus.subscribe(JsonlSink(Path(args.metrics_path)))
    observer = DecisionObserverAdapter(bus, source="ed_rules.realtime_latency")
    tracker = LatencyTracker(bus=bus)

    state_client = create_state_client()
    state_client._observer = observer

    api_key = os.environ.get("ED_TELEMETRY_API_KEY") or None
    config = StreamConfig(
        base_url=args.base_url,
        endpoint=SOURCE_ENDPOINT,
        filter_historical=True,
        api_key=api_key,
    )
    event_client = create_event_client(config=config)

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(NotImplementedError):
            loop.add_signal_handler(sig, stop_event.set)

    session_uuid = f"rt-latency-{uuid.uuid4().hex[:12]}"
    with DiagnosticsStore(Path(args.db_path)) as store:
        session_id = store.open_session(
            session_uuid=session_uuid,
            worker_name="realtime_latency_worker",
            target_url=args.base_url,
            versions=collect_ecosystem_versions(ed_telemetry_version=args.telemetry_version),
        )
        reporter.info("worker_started", session_id=session_id, base_url=args.base_url)

        def _handle(event: object) -> None:
            t0 = time.perf_counter_ns()
            prev_seq = state_client.state.sequence
            updated = state_client.apply(event)
            apply_ms = (time.perf_counter_ns() - t0) / 1_000_000.0
            tracker.record_event(
                event_name=type(event).__name__,
                source_id=None,
                sse_ingest_ms=0.0,
                hydrate_ms=0.0,
                apply_event_ms=apply_ms,
                evaluate_rules_ms=0.0,
                state_mutated=updated.sequence != prev_seq,
            )
            bus.flush()

        @event_client.on(GameProcessEvent)
        async def _on_proc(event: GameProcessEvent) -> None:
            _handle(event)

        @event_client.on(JournalEvent)
        async def _on_journal(event: JournalEvent) -> None:
            _handle(event)

        @event_client.on(StatusTelemetry)
        async def _on_status(event: StatusTelemetry) -> None:
            _handle(event)

        stream_task = asyncio.create_task(event_client.start())
        try:
            while not stop_event.is_set():
                await asyncio.sleep(10.0)
                p50, p95, p99 = tracker.percentiles()
                reporter.info(
                    "heartbeat",
                    events=len(tracker.e2e_samples_ms),
                    p50_ms=round(p50, 3),
                    p95_ms=round(p95, 3),
                    p99_ms=round(p99, 3),
                    mutated=tracker.mutated_count,
                    noop=tracker.noop_count,
                    gaps=tracker.gap_count,
                )
        finally:
            stream_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await stream_task
            bus.close()
            store.close_session(session_id, exit_status="clean")
            reporter.info("worker_stopped", session_id=session_id)

    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    return asyncio.run(_run_worker(args))


if __name__ == "__main__":
    sys.exit(main())
