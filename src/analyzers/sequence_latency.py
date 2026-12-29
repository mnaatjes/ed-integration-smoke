"""Streaming Sequence / Cadence Latency analyzer (ADR 0049)."""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Any

from ed_harness import AnalyzerOutput, DataCategory, HarnessEnvelope
from ed_monitor import MetricRecord


def _percentile_95(sorted_vals: list[float]) -> float:
    if not sorted_vals:
        return 0.0
    idx = max(0, math.ceil(0.95 * len(sorted_vals)) - 1)
    return sorted_vals[idx]


class SequenceLatencyAnalyzer:
    """Measures inter-event cadence latency (ms) per (source, topic)."""

    def __init__(self, *, spike_threshold_ms: float = 5000.0) -> None:
        self._spike_threshold_ms = spike_threshold_ms
        self._last_ts_ns: dict[tuple[str, str], int] = {}
        self._deltas_ms: dict[tuple[str, str], list[float]] = defaultdict(list)
        self._spikes: dict[tuple[str, str], int] = defaultdict(int)

    @property
    def name(self) -> str:
        return "sequence-latency"

    @property
    def categories(self) -> frozenset[DataCategory]:
        return frozenset(
            {"raw_telemetry", "hydrated_model", "rule_outcome", "observability_metric"}
        )

    def process(self, envelope: HarnessEnvelope[Any]) -> AnalyzerOutput:
        key = (envelope.source, envelope.topic)
        prev_ts = self._last_ts_ns.get(key)
        self._last_ts_ns[key] = envelope.timestamp_ns
        if prev_ts is None:
            return AnalyzerOutput()

        delta_ms = max(0.0, (envelope.timestamp_ns - prev_ts) / 1_000_000.0)
        self._deltas_ms[key].append(delta_ms)

        seq = envelope.payload.get("sequence") if isinstance(envelope.payload, dict) else None
        seq_detail = f" sequence={seq}" if isinstance(seq, int) else ""
        metric = MetricRecord(
            timestamp_ns=envelope.timestamp_ns,
            source=f"analyzer.{self.name}",
            kind="timing",
            name="analyzer_sequence_latency_ms",
            value=delta_ms,
            detail=f"source={envelope.source} topic={envelope.topic}{seq_detail}",
        )

        findings: list[dict[str, Any]] = []
        if delta_ms >= self._spike_threshold_ms:
            self._spikes[key] += 1
            finding: dict[str, Any] = {
                "analyzer": self.name,
                "event": "latency_spike",
                "source": envelope.source,
                "topic": envelope.topic,
                "delta_ms": round(delta_ms, 3),
            }
            if isinstance(seq, int):
                finding["sequence"] = seq
            findings.append(finding)

        return AnalyzerOutput(metrics=[metric], findings=findings)

    def flush(self) -> AnalyzerOutput:
        return AnalyzerOutput()

    def summary(self) -> dict[str, Any]:
        streams: dict[str, dict[str, Any]] = {}
        for (source, topic), vals in sorted(self._deltas_ms.items()):
            ordered = sorted(vals)
            streams[f"{source}:{topic}"] = {
                "intervals": len(ordered),
                "min_ms": round(ordered[0], 3),
                "avg_ms": round(sum(ordered) / len(ordered), 3),
                "p95_ms": round(_percentile_95(ordered), 3),
                "max_ms": round(ordered[-1], 3),
                "spikes": self._spikes[(source, topic)],
            }
        return {"analyzer": self.name, "streams": streams}
