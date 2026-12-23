"""Headless worker projecting live ed-event-client streams into EdStateClient GameState."""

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

from ed_client_core import HydratedStream
from ed_event_client import GameProcessEvent, StreamConfig, create_event_client
from ed_models import JournalEvent, StatusTelemetry
from ed_state_client import GameState, create_state_client

from ed_smoke_harness.preflight import run_preflight
from ed_smoke_harness.reporter import WorkerReporter
from ed_smoke_harness.store import DiagnosticsStore, collect_ecosystem_versions

SOURCE_ENDPOINT = "/api/v1/events/stream"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m ed_smoke_harness.workers.game_state_worker",
        description="Project live ed-event-client streams into EdStateClient GameState.",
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
        "--telemetry-version",
        default=None,
        help="Canonical ed-telemetry version string.",
    )
    parser.add_argument(
        "--heartbeat-interval",
        type=float,
        default=15.0,
        help="Seconds between Logfmt heartbeat lines (default: 15.0).",
    )
    parser.add_argument(
        "--max-events",
        type=int,
        default=0,
        help="Stop automatically after N received events (0 = run until SIGTERM/SIGINT).",
    )
    parser.add_argument(
        "--no-filter-historical",
        action="store_true",
        help="Disable historical timestamp filtering on stream connect.",
    )
    return parser


def _resolve_telemetry_version(base_url: str, explicit_version: str | None) -> str:
    if explicit_version:
        return explicit_version
    probe = run_preflight(base_url=base_url, expected_version="", timeout_s=2.0)
    return probe.observed_version or "unknown"


async def run_game_state_worker(
    args: argparse.Namespace,
    *,
    raw_stream: Any = None,
    skip_bootstrap_rest: bool = False,
) -> int:
    """Execute the async live GameState projection worker lifecycle."""
    reporter = WorkerReporter("game_state_worker")
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()

    def _on_signal(signum: int) -> None:
        reporter.info("signal_received", signum=signum)
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(NotImplementedError):
            loop.add_signal_handler(sig, _on_signal, int(sig))

    telemetry_version = _resolve_telemetry_version(args.base_url, args.telemetry_version)
    api_key = os.environ.get("ED_TELEMETRY_API_KEY") or None
    config = StreamConfig(
        base_url=args.base_url,
        endpoint=SOURCE_ENDPOINT,
        filter_historical=not args.no_filter_historical,
        api_key=api_key,
    )

    from ed_monitor import DecisionObserverAdapter, JsonlSink, MonitorBus
    from ed_probes import time_call

    monitor_bus = MonitorBus()
    monitor_bus.subscribe(JsonlSink(Path(".local/metrics.jsonl")))
    decision_observer = DecisionObserverAdapter(monitor_bus, source="ed_rules.ed_state_client")

    state_client = create_state_client()
    state_client._observer = decision_observer
    state_client.apply = time_call(
        state_client.apply,
        source="ed_state_client",
        name="apply_event_ms",
        emitter=monitor_bus.emit,
    )
    event_client = create_event_client(config=config, raw_stream=raw_stream)
    session_uuid = f"game-state-{uuid.uuid4().hex[:12]}"
    db_path = Path(args.db_path)

    events_seen = 0
    state_updates = 0
    last_event_name = "none"

    with DiagnosticsStore(db_path) as store:
        session_id = store.open_session(
            session_uuid=session_uuid,
            worker_name="game_state_worker",
            target_url=args.base_url,
            versions=collect_ecosystem_versions(ed_telemetry_version=telemetry_version),
        )
        reporter.info(
            "worker_started",
            session_uuid=session_uuid,
            session_id=session_id,
            base_url=args.base_url,
            telemetry_version=telemetry_version,
        )

        # Hydrate initial host game process state via REST unless disabled (e.g. unit tests)
        if not skip_bootstrap_rest and raw_stream is None:
            try:
                async with HydratedStream(config) as bootstrap_stream:
                    initial_proc = await bootstrap_stream.get_game_process_status()
                    if initial_proc is not None:
                        state_client.apply(initial_proc)
                        reporter.info(
                            "process_bootstrapped",
                            process_state=initial_proc.state,
                            is_running=initial_proc.is_running,
                            pid=initial_proc.pid or 0,
                        )
            except Exception as err:
                reporter.warn("process_bootstrap_failed", detail=str(err))

        def _on_state_change(new_state: GameState) -> None:
            nonlocal state_updates
            state_updates += 1
            reporter.info(
                "state_updated",
                sequence=new_state.sequence,
                last_event=last_event_name,
                process_state=new_state.process.state,
                is_running=new_state.process.is_running,
                star_system=new_state.location.star_system or "",
                ship_type=new_state.ship.ship_type or "",
            )

        state_client.subscribe(_on_state_change)

        def _record_and_apply(event: object, name: str, topic: str) -> None:
            nonlocal events_seen, last_event_name
            events_seen += 1
            last_event_name = name
            state_client.apply(event)
            monitor_bus.flush()
            store.record_event_count(
                session_id=session_id,
                event_type=name,
                topic=topic,
                delta=1,
            )
            store.record_observation(
                session_id=session_id,
                source_endpoint=SOURCE_ENDPOINT,
                hydrated_class=type(event).__name__,
                event_name=name,
                received_at=datetime.now(UTC).isoformat(),
            )
            if args.max_events > 0 and events_seen >= args.max_events:
                stop_event.set()

        @event_client.on(GameProcessEvent)
        async def _on_process(event: GameProcessEvent) -> None:
            _record_and_apply(event, f"GameProcessEvent:{event.state}", "telemetry.lifecycle")

        @event_client.on(JournalEvent)
        async def _on_journal(event: JournalEvent) -> None:
            _record_and_apply(event, type(event).__name__, "telemetry.journal")

        @event_client.on(StatusTelemetry)
        async def _on_status(event: StatusTelemetry) -> None:
            _record_and_apply(event, "StatusTelemetry", "telemetry.status")

        async def _heartbeat_loop() -> None:
            interval = max(0.5, float(args.heartbeat_interval))
            while not stop_event.is_set():
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=interval)
                except TimeoutError:
                    st = state_client.state
                    reporter.info(
                        "heartbeat",
                        events_seen=events_seen,
                        state_updates=state_updates,
                        sequence=st.sequence,
                        process_state=st.process.state,
                        star_system=st.location.star_system or "",
                        ship_type=st.ship.ship_type or "",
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
                session_id=session_id,
                events_seen=events_seen,
                state_updates=state_updates,
                final_sequence=state_client.state.sequence,
            )

    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for game_state_worker."""
    parser = _build_parser()
    args = parser.parse_args(argv)
    return asyncio.run(run_game_state_worker(args))


if __name__ == "__main__":
    sys.exit(main())
