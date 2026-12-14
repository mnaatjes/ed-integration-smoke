"""Headless worker harvesting live hydrated ed-event-client stream observations."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import dataclasses
import os
import signal
import sys
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ed_event_client import (
    FileDeltaEvent,
    StreamConfig,
    StreamConnectedEvent,
    TelemetryAuditEvent,
    create_event_client,
)
from ed_models import JournalEvent, StatusTelemetry

from ed_smoke_harness.preflight import run_preflight
from ed_smoke_harness.reporter import WorkerReporter
from ed_smoke_harness.store import DiagnosticsStore, collect_ecosystem_versions

SOURCE_ENDPOINT = "/api/v1/events/stream"
ANOMALY_AUDIT_ACTIONS: frozenset[str] = frozenset(
    {"part_rollover", "error", "truncated", "warning", "missing", "deleted", "failed"}
)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m ed_smoke_harness.workers.event_client_harvester",
        description="Harvest live hydrated ed-event-client observations into DiagnosticsStore.",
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


def _parse_iso_timestamp(raw_ts: str | None) -> datetime | None:
    if not raw_ts or not raw_ts.strip():
        return None
    normalized = raw_ts.strip()
    if normalized.endswith("Z"):
        normalized = f"{normalized[:-1]}+00:00"
    try:
        dt = datetime.fromisoformat(normalized)
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
    except ValueError:
        return None


def _compute_latency_ms(event_ts: str | None, received_dt: datetime) -> float | None:
    parsed = _parse_iso_timestamp(event_ts)
    if parsed is None:
        return None
    return round((received_dt - parsed).total_seconds() * 1000.0, 2)


def _count_fields(obj: object) -> int:
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return len(dataclasses.fields(obj))
    return 0


async def run_harvester(
    args: argparse.Namespace,
    *,
    raw_stream: Any = None,
) -> int:
    """Execute the async live ed-event-client harvesting lifecycle."""
    reporter = WorkerReporter("event_client_harvester")
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()

    def _on_signal(signum: int) -> None:
        if not stop_event.is_set():
            reporter.info("signal_received", signum=signum)
            stop_event.set()

    installed: list[signal.Signals] = []
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _on_signal, int(sig))
            installed.append(sig)
        except (NotImplementedError, RuntimeError):
            pass

    base_url = args.base_url.rstrip("/")
    session_uuid = str(uuid.uuid4())
    telemetry_ver = _resolve_telemetry_version(base_url, args.telemetry_version)
    versions = collect_ecosystem_versions(ed_telemetry_version=telemetry_ver)

    counters = {
        "total": 0,
        "journal": 0,
        "status": 0,
        "control": 0,
        "fallbacks": 0,
    }

    config = StreamConfig(
        base_url=base_url,
        endpoint=SOURCE_ENDPOINT,
        filter_historical=not args.no_filter_historical,
        api_key=os.environ.get("ED_API_KEY") or None,
    )
    client = create_event_client(config=config, raw_stream=raw_stream)

    with DiagnosticsStore(Path(args.db_path)) as store:
        session_id = store.open_session(
            session_uuid=session_uuid,
            worker_name="event_client_harvester",
            target_url=base_url,
            versions=versions,
        )
        reporter.info(
            "started",
            session_id=session_id,
            ed_telemetry=telemetry_ver,
            endpoint=SOURCE_ENDPOINT,
            filter_hist=not args.no_filter_historical,
        )

        def _check_max() -> None:
            if args.max_events > 0 and counters["total"] >= args.max_events:
                stop_event.set()

        @client.on(JournalEvent)
        async def _on_journal(event: JournalEvent) -> None:
            now = datetime.now(UTC)
            cls_name = type(event).__name__
            ev_name = getattr(event, "event", cls_name)
            ev_ts = getattr(event, "timestamp", None)
            is_fallback = type(event) is JournalEvent
            latency_ms = _compute_latency_ms(ev_ts, now)

            store.record_observation(
                session_id=session_id,
                source_endpoint=SOURCE_ENDPOINT,
                hydrated_class=cls_name,
                event_name=str(ev_name) if ev_name else None,
                is_generic_fallback=is_fallback,
                event_timestamp=str(ev_ts) if ev_ts else None,
                received_at=now.isoformat(),
                latency_ms=latency_ms,
                field_count=_count_fields(event),
            )
            store.record_event_count(session_id, cls_name, "telemetry.journal")
            counters["total"] += 1
            counters["journal"] += 1

            if is_fallback:
                counters["fallbacks"] += 1
                store.record_anomaly(
                    session_id=session_id,
                    category="generic_fallback",
                    detail=f"Unmodeled JournalEvent fallback: event={ev_name!r}",
                )
                reporter.warn(
                    "generic_fallback",
                    event_name=str(ev_name),
                    total=counters["fallbacks"],
                )
            _check_max()

        @client.on(StatusTelemetry)
        async def _on_status(event: StatusTelemetry) -> None:
            now = datetime.now(UTC)
            ev_ts = getattr(event, "timestamp", None)
            store.record_observation(
                session_id=session_id,
                source_endpoint=SOURCE_ENDPOINT,
                hydrated_class=type(event).__name__,
                event_name="Status",
                is_generic_fallback=False,
                event_timestamp=str(ev_ts) if ev_ts else None,
                received_at=now.isoformat(),
                latency_ms=_compute_latency_ms(ev_ts, now),
                field_count=_count_fields(event),
            )
            store.record_event_count(session_id, "StatusTelemetry", "telemetry.status")
            counters["total"] += 1
            counters["status"] += 1
            _check_max()

        @client.on(StreamConnectedEvent)
        async def _on_connected(event: StreamConnectedEvent) -> None:
            now = datetime.now(UTC)
            store.record_observation(
                session_id=session_id,
                source_endpoint=SOURCE_ENDPOINT,
                hydrated_class="StreamConnectedEvent",
                event_name="connected",
                is_generic_fallback=False,
                event_timestamp=event.timestamp or None,
                received_at=now.isoformat(),
                latency_ms=None,
                field_count=_count_fields(event),
            )
            store.record_event_count(session_id, "StreamConnectedEvent", "control.connected")
            counters["total"] += 1
            counters["control"] += 1
            reporter.info("connected", session_id=session_id)
            _check_max()

        @client.on(FileDeltaEvent)
        async def _on_file_delta(event: FileDeltaEvent) -> None:
            now = datetime.now(UTC)
            store.record_observation(
                session_id=session_id,
                source_endpoint=SOURCE_ENDPOINT,
                hydrated_class="FileDeltaEvent",
                event_name=f"{event.target}:{event.action}",
                is_generic_fallback=False,
                event_timestamp=event.timestamp or None,
                received_at=now.isoformat(),
                latency_ms=_compute_latency_ms(event.timestamp, now),
                field_count=_count_fields(event),
            )
            store.record_event_count(session_id, "FileDeltaEvent", "telemetry.file_delta")
            counters["total"] += 1
            counters["control"] += 1
            _check_max()

        @client.on(TelemetryAuditEvent)
        async def _on_audit(event: TelemetryAuditEvent) -> None:
            now = datetime.now(UTC)
            store.record_observation(
                session_id=session_id,
                source_endpoint=SOURCE_ENDPOINT,
                hydrated_class="TelemetryAuditEvent",
                event_name=event.action,
                is_generic_fallback=False,
                event_timestamp=event.timestamp or None,
                received_at=now.isoformat(),
                latency_ms=_compute_latency_ms(event.timestamp, now),
                field_count=_count_fields(event),
            )
            store.record_event_count(session_id, "TelemetryAuditEvent", "telemetry.audit")
            counters["total"] += 1
            counters["control"] += 1
            if event.action in ANOMALY_AUDIT_ACTIONS:
                store.record_anomaly(
                    session_id=session_id,
                    category="control_audit",
                    detail=(
                        f"Audit action={event.action!r} "
                        f"target={event.target_path}: {event.detail}"
                    ),
                )
                reporter.warn("control_audit", action=event.action, detail=event.detail)
            _check_max()

        async def _heartbeat_loop() -> None:
            interval = max(0.1, args.heartbeat_interval)
            while not stop_event.is_set():
                try:
                    await asyncio.wait_for(stop_event.wait(), timeout=interval)
                    break
                except TimeoutError:
                    reporter.info(
                        "heartbeat",
                        total=counters["total"],
                        journal=counters["journal"],
                        status=counters["status"],
                        control=counters["control"],
                        fallbacks=counters["fallbacks"],
                    )

        exit_status = "clean"
        hb_task = asyncio.create_task(_heartbeat_loop())
        try:
            await client.start()
            await stop_event.wait()
        except Exception as exc:  # pragma: no cover - defensive cleanup path
            exit_status = "error"
            store.record_anomaly(
                session_id=session_id,
                category="stream_error",
                detail=str(exc),
            )
            reporter.error("stream_error", error=str(exc))
            raise
        finally:
            stop_event.set()
            hb_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await hb_task
            await client.stop()
            for sig in installed:
                with contextlib.suppress(NotImplementedError, RuntimeError):
                    loop.remove_signal_handler(sig)
            store.close_session(
                session_id=session_id,
                exit_status=exit_status,
                last_cursor_id=counters["total"],
            )
            reporter.info(
                "stopped",
                session_id=session_id,
                total=counters["total"],
                fallbacks=counters["fallbacks"],
                status=exit_status,
            )

    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint for `python -m ed_smoke_harness.workers.event_client_harvester`."""
    args = _build_parser().parse_args(argv)
    return asyncio.run(run_harvester(args))


if __name__ == "__main__":
    sys.exit(main())
