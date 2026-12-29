"""Multi-ingress live runner composition for ed-integration-smoke (ADR 0041, SDD-017)."""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from scripts.lib.harness_events import (
    DEFAULT_HARNESS_LOG,
    HarnessLoggingHandler,
    emit_harness_event,
)

_REPO_ROOT = str(Path(__file__).resolve().parent.parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from ed_harness import (  # noqa: E402
    AnalyzerSinkAdapter,
    DataSinkPort,
    create_capture_pipeline,
    create_composite_sink,
    open_replay,
)
from ed_harness.adapters.driven.composite_sink import CompositeSinkAdapter  # noqa: E402
from ed_harness.adapters.driven.jsonl_sink import JsonlSinkAdapter  # noqa: E402
from ed_harness.adapters.driven.otlp_sink import OtlpSinkAdapter  # noqa: E402
from ed_harness.adapters.driven.sqlite_sink import SqliteSinkAdapter  # noqa: E402
from ed_harness.adapters.driving.ed_telemetry_ingress import (  # noqa: E402
    EdTelemetryHttpIngressAdapter,
    stream_telemetry_sse,
)

from analyzers import build_analyzers  # noqa: E402
from scripts.lib.ui import create_console, status_badge  # noqa: E402

INGRESS_KEYS: tuple[str, ...] = ("telemetry", "events", "state", "rules", "monitor")


def parse_ingress_arg(raw: str | None) -> tuple[str, ...]:
    """Parse --ingress CLI override ('all' or comma-separated keys) into validated tuple."""
    if raw is None or not raw.strip():
        return ("telemetry",)
    cleaned = raw.strip().lower()
    if cleaned == "all":
        return INGRESS_KEYS
    selected: list[str] = []
    for part in cleaned.split(","):
        key = part.strip()
        if not key:
            continue
        if key not in INGRESS_KEYS:
            valid = ", ".join(INGRESS_KEYS)
            raise ValueError(f"Unknown ingress '{key}'. Valid options: {valid}, or 'all'.")
        if key not in selected:
            selected.append(key)
    if not selected:
        raise ValueError("At least one ingress must be selected.")
    return tuple(selected)


def _build_ingress_adapter(key: str, *, base_url: str, api_key: str | None) -> Any:
    if key == "telemetry":
        return EdTelemetryHttpIngressAdapter(
            lambda: stream_telemetry_sse(base_url, api_key=api_key)
        )
    if key == "events":
        from ed_event_client import StreamConfig, create_event_client
        from ed_harness.adapters.driving.event_client_ingress import EdEventClientIngressAdapter
        from ed_models import JournalEvent

        async def _event_stream() -> Any:
            queue: asyncio.Queue[Any] = asyncio.Queue()
            cfg = StreamConfig(base_url=base_url, endpoint="/api/v1/stream", api_key=api_key)
            client = create_event_client(config=cfg)

            @client.on(JournalEvent)
            async def _on_event(ev: JournalEvent) -> None:
                await queue.put(ev)

            async with client:
                while True:
                    yield await queue.get()

        return EdEventClientIngressAdapter(_event_stream)
    if key == "state":
        from ed_event_client import StreamConfig, create_event_client
        from ed_harness.adapters.driving.ed_state_client_ingress import (
            EdStateClientIngressAdapter,
        )
        from ed_models import JournalEvent
        from ed_state_client import create_state_client

        async def _state_stream() -> Any:
            queue: asyncio.Queue[Any] = asyncio.Queue()
            state_client = create_state_client()
            cfg = StreamConfig(
                base_url=base_url,
                endpoint="/api/v1/stream",
                filter_historical=False,
                api_key=api_key,
            )
            event_client = create_event_client(config=cfg)

            @event_client.on(JournalEvent)
            async def _on_event(ev: JournalEvent) -> None:
                state_client.apply(ev)
                await queue.put(state_client.state)

            async with event_client:
                while True:
                    yield await queue.get()

        return EdStateClientIngressAdapter(_state_stream)
    if key == "rules":
        from ed_harness.adapters.driving.ed_rules_ingress import EdRulesIngressAdapter

        return EdRulesIngressAdapter()
    if key == "monitor":
        from ed_harness.adapters.driving.monitor_bus_ingress import MonitorBusIngressAdapter

        return MonitorBusIngressAdapter()
    raise ValueError(f"Unsupported ingress key: {key}")


async def _run_single_ingress(
    key: str,
    adapter: Any,
    sink: CompositeSinkAdapter,
    *,
    err_console: Any,
    harness_log_path: Path = DEFAULT_HARNESS_LOG,
) -> int:
    count = 0
    emit_harness_event(
        "ingress_started",
        source=f"ingress.{key}",
        ingress=key,
        log_path=harness_log_path,
    )
    try:
        async for envelope in adapter.stream():
            sink.write(envelope)
            count += 1
    except asyncio.CancelledError:
        raise
    except Exception as exc:  # noqa: BLE001
        err_console.print(status_badge("warn", f"Ingress '{key}' stopped: {exc}"))
        emit_harness_event(
            "ingress_error",
            level="err",
            source=f"ingress.{key}",
            ingress=key,
            error=str(exc),
            log_path=harness_log_path,
        )
    finally:
        emit_harness_event(
            "ingress_stopped",
            source=f"ingress.{key}",
            ingress=key,
            envelopes=count,
            log_path=harness_log_path,
        )
        close = getattr(adapter, "close", None)
        if callable(close):
            await close()
    return count


async def run_multi_ingress(
    *,
    ingresses: Sequence[str],
    base_url: str,
    api_key: str | None,
    sink: CompositeSinkAdapter,
    adapter_factory: Any = None,
    harness_log_path: Path = DEFAULT_HARNESS_LOG,
) -> int:
    """Run all enabled live ingress adapters concurrently with fault isolation."""
    err_console = create_console(stderr=True)
    ed_harness_logger = logging.getLogger("ed_harness")
    handler = HarnessLoggingHandler(log_path=harness_log_path)
    ed_harness_logger.addHandler(handler)
    factory = adapter_factory or (
        lambda key: _build_ingress_adapter(key, base_url=base_url, api_key=api_key)
    )
    tasks = [
        asyncio.create_task(
            _run_single_ingress(
                key,
                factory(key),
                sink,
                err_console=err_console,
                harness_log_path=harness_log_path,
            )
        )
        for key in ingresses
    ]
    try:
        results = await asyncio.gather(*tasks, return_exceptions=True)
    except asyncio.CancelledError:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        raise
    finally:
        ed_harness_logger.removeHandler(handler)
        sink.flush()
        sink.close()

    total = 0
    for res in results:
        if isinstance(res, int):
            total += res
    return total


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ingress_runners")
    parser.add_argument("--url", default=None)
    parser.add_argument("--api-key", default=None)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--sqlite", type=Path, default=None)
    parser.add_argument("--otlp", default=None)
    parser.add_argument("--ingress", default="telemetry")
    parser.add_argument("--replay-file", type=Path, default=None)
    parser.add_argument("--max-events", type=int, default=None)
    parser.add_argument("--speed", type=float, default=None)
    parser.add_argument("--max-gap", type=float, default=None)
    parser.add_argument("--analyzer", action="append", default=[])
    parser.add_argument("--report-dir", type=Path, default=Path(".local/reports"))
    args = parser.parse_args(argv)

    if args.replay_file is None and not args.url:
        parser.error("--url is required unless --replay-file is provided.")

    domain_sinks: list[DataSinkPort[Any]] = []
    obs_sinks: list[DataSinkPort[Any]] = []
    otlp_sink: OtlpSinkAdapter | None = None
    if args.out is not None:
        j_sink = JsonlSinkAdapter(args.out)
        domain_sinks.append(j_sink)
        obs_sinks.append(j_sink)
    if args.sqlite is not None:
        domain_sinks.append(SqliteSinkAdapter(args.sqlite))
    if args.otlp is not None:
        otlp_sink = OtlpSinkAdapter(endpoint=args.otlp)
        obs_sinks.append(otlp_sink)

    if args.analyzer:
        resolved_analyzers = build_analyzers(args.analyzer)
        regime = "replay" if args.replay_file is not None else "live"
        domain_sinks.append(
            AnalyzerSinkAdapter(
                resolved_analyzers,
                observability_sink=otlp_sink,
                report_dir=args.report_dir,
                regime=regime,
                flush_interval_events=50,
            )
        )

    sink = create_composite_sink(domain_sinks=domain_sinks, observability_sinks=obs_sinks)
    try:
        if args.replay_file is not None:
            replay_ingress = open_replay(
                args.replay_file,
                speed=args.speed,
                max_gap_s=args.max_gap,
            )
            count = create_capture_pipeline(
                replay_ingress,
                sink,
                max_events=args.max_events,
            ).start()
        else:
            ingresses = parse_ingress_arg(args.ingress)
            count = asyncio.run(
                run_multi_ingress(
                    ingresses=ingresses,
                    base_url=str(args.url),
                    api_key=args.api_key,
                    sink=sink,
                )
            )
    except KeyboardInterrupt:
        return 0
    print(f"processed={count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
