"""Unit tests for ed-smoke-harness observability wiring (ed-monitor + ed-probes)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from ed_monitor import RecordingSink

from ed_smoke_harness.observability import HarnessMonitor


def test_harness_monitor_emits_probes_and_worker_metrics(tmp_path: Path) -> None:
    metrics_file = tmp_path / "metrics.jsonl"
    rec_sink = RecordingSink()
    monitor = HarnessMonitor(
        metrics_path=metrics_file,
        console_output=False,
        extra_sinks=(rec_sink,),
        loop_interval_s=0.01,
        resource_interval_s=0.01,
    )

    async def _run() -> None:
        monitor.start()
        await asyncio.sleep(0.03)
        monitor.record_worker_exit("demo_worker", 0, 0.25)
        monitor.stop()

    asyncio.run(_run())

    assert any(r.name == "loop_lag_ms" for r in rec_sink.records)
    assert any(r.name == "rss_mb" for r in rec_sink.records)
    assert any(
        r.name == "worker_duration_ms" and r.detail == "demo_worker" for r in rec_sink.records
    )
    assert any(r.name == "worker_exit" and r.detail == "demo_worker:0" for r in rec_sink.records)

    lines = metrics_file.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == len(rec_sink.records)
    first = json.loads(lines[0])
    assert "timestamp_ns" in first and "value" in first
