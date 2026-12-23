"""Observability wiring for ed-smoke-harness using ed-monitor and ed-probes."""

from __future__ import annotations

from pathlib import Path

from ed_monitor import ConsoleSink, JsonlSink, MetricSinkPort, MonitorBus
from ed_probes import LoopLagProbe, ResourceProbe, counter_record, timing_record


class HarnessMonitor:
    """Manages MonitorBus, sinks, and background probes for a smoke session."""

    def __init__(
        self,
        *,
        metrics_path: Path | None = Path(".local/metrics.jsonl"),
        console_output: bool = False,
        otlp: bool = False,
        extra_sinks: tuple[MetricSinkPort, ...] = (),
        loop_interval_s: float = 1.0,
        resource_interval_s: float = 5.0,
    ) -> None:
        self.bus = MonitorBus()
        if metrics_path is not None:
            self.bus.subscribe(JsonlSink(metrics_path))
        if console_output:
            self.bus.subscribe(ConsoleSink())
        if otlp:
            from ed_monitor.adapters.driven.otlp_sink import OtlpSink
            from opentelemetry import metrics
            from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import (
                OTLPMetricExporter,
            )
            from opentelemetry.sdk.metrics import MeterProvider
            from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader

            reader = PeriodicExportingMetricReader(
                OTLPMetricExporter(endpoint="http://localhost:4317", insecure=True),
                export_interval_millis=2000,
            )
            metrics.set_meter_provider(MeterProvider(metric_readers=[reader]))
            self.bus.subscribe(OtlpSink(), queued=False)
        for sink in extra_sinks:
            self.bus.subscribe(sink)

        self._loop_probe = LoopLagProbe(
            self.bus.emit, source="ed_smoke_harness.loop_lag", interval_s=loop_interval_s
        )
        self._resource_probe = ResourceProbe(
            self.bus.emit, source="ed_smoke_harness.resource", interval_s=resource_interval_s
        )

    def start(self) -> None:
        """Start background probes on the active asyncio event loop."""
        self._loop_probe.start()
        self._resource_probe.start()

    def record_worker_exit(self, worker_name: str, exit_code: int, duration_s: float) -> None:
        """Emit worker duration and exit counter metrics."""
        self.bus.emit(
            timing_record(
                "ed_smoke_harness.supervisor",
                "worker_duration_ms",
                duration_s * 1000.0,
                detail=worker_name,
            )
        )
        self.bus.emit(
            counter_record(
                "ed_smoke_harness.supervisor",
                "worker_exit",
                1,
                detail=f"{worker_name}:{exit_code}",
            )
        )

    def stop(self) -> None:
        """Stop background probes and flush/close MonitorBus."""
        self._loop_probe.stop()
        self._resource_probe.stop()
        self.bus.close()
