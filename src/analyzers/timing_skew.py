"""Timing / Race Skew analyzer (RFC 0026 / ADR 0047)."""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Any

from ed_harness import AnalyzerOutput, DataCategory, HarnessEnvelope
from ed_monitor import MetricRecord

from analyzers._property_extract import PropertySpec, extract_canonical_properties


@dataclass(frozen=True)
class _Observation:
    source: str
    timestamp_ns: int


class TimingSkewAnalyzer:
    """Measures arrival-time skew (ms) when multiple sources populate the same property."""

    def __init__(self, *, max_window_items: int = 64) -> None:
        self._max_window_items = max_window_items
        self._recent: dict[str, deque[_Observation]] = defaultdict(
            lambda: deque(maxlen=self._max_window_items)
        )
        self._deltas_by_prop: dict[str, list[float]] = defaultdict(list)

    @property
    def name(self) -> str:
        return "timing-skew"

    @property
    def categories(self) -> frozenset[DataCategory]:
        return frozenset({"raw_telemetry", "hydrated_model"})

    def process(self, envelope: HarnessEnvelope[Any]) -> AnalyzerOutput:
        metrics: list[MetricRecord] = []
        findings: list[dict[str, Any]] = []

        for spec, _val in extract_canonical_properties(envelope):
            prop = spec.canonical_name
            buf = self._recent[prop]
            for prev in buf:
                if prev.source == envelope.source:
                    continue
                delta_ms = abs(envelope.timestamp_ns - prev.timestamp_ns) / 1_000_000.0
                if delta_ms <= spec.window_ms:
                    self._deltas_by_prop[prop].append(delta_ms)
                    detail_str = (
                        f"property={prop} source_a={prev.source} source_b={envelope.source}"
                    )
                    metrics.append(
                        MetricRecord(
                            timestamp_ns=envelope.timestamp_ns,
                            source=f"analyzer.{self.name}",
                            kind="timing",
                            name="property_confluence_delta_ms",
                            value=delta_ms,
                            detail=detail_str,
                        )
                    )
                    findings.append(
                        {
                            "analyzer": self.name,
                            "property": prop,
                            "source_a": prev.source,
                            "source_b": envelope.source,
                            "delta_ms": round(delta_ms, 3),
                        }
                    )
            buf.append(_Observation(source=envelope.source, timestamp_ns=envelope.timestamp_ns))

        return AnalyzerOutput(metrics=metrics, findings=findings)

    def flush(self) -> AnalyzerOutput:
        return AnalyzerOutput()

    def summary(self) -> dict[str, Any]:
        per_prop: dict[str, dict[str, Any]] = {}
        for prop in sorted(self._deltas_by_prop):
            vals = self._deltas_by_prop[prop]
            per_prop[prop] = {
                "pairs": len(vals),
                "avg_delta_ms": round(sum(vals) / len(vals), 3),
                "max_delta_ms": round(max(vals), 3),
            }
        return {"analyzer": self.name, "properties": per_prop}


def _spec_unused(_: PropertySpec) -> None:  # pragma: no cover
    return None
