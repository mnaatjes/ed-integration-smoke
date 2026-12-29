"""Semantic / Value Divergence analyzer (RFC 0026 / ADR 0047)."""

from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from typing import Any

from ed_harness import AnalyzerOutput, DataCategory, HarnessEnvelope
from ed_monitor import MetricRecord

from analyzers._property_extract import (
    extract_canonical_properties,
    normalize_property_value,
)


@dataclass(frozen=True)
class _ValueObservation:
    source: str
    timestamp_ns: int
    raw_value: Any
    normalized_value: Any


class ValueDivergenceAnalyzer:
    """Scores cross-source agreement and logs value conflicts within confluence windows."""

    def __init__(self, *, max_window_items: int = 64) -> None:
        self._max_window_items = max_window_items
        self._recent: dict[str, deque[_ValueObservation]] = defaultdict(
            lambda: deque(maxlen=self._max_window_items)
        )
        self._pair_counts: dict[tuple[str, str, str], list[int]] = defaultdict(lambda: [0, 0])
        self._total_conflicts = 0

    @property
    def name(self) -> str:
        return "value-divergence"

    @property
    def categories(self) -> frozenset[DataCategory]:
        return frozenset({"raw_telemetry", "hydrated_model"})

    def process(self, envelope: HarnessEnvelope[Any]) -> AnalyzerOutput:
        metrics: list[MetricRecord] = []
        findings: list[dict[str, Any]] = []

        for spec, raw_val in extract_canonical_properties(envelope):
            prop = spec.canonical_name
            norm_val = normalize_property_value(raw_val)
            buf = self._recent[prop]

            for prev in buf:
                if prev.source == envelope.source:
                    continue
                delta_ms = abs(envelope.timestamp_ns - prev.timestamp_ns) / 1_000_000.0
                if delta_ms > spec.window_ms:
                    continue
                pair_key = (prop, prev.source, envelope.source)
                counts = self._pair_counts[pair_key]
                counts[0] += 1
                matched = prev.normalized_value == norm_val
                if matched:
                    counts[1] += 1
                else:
                    self._total_conflicts += 1
                    detail_str = (
                        f"property={prop} source_a={prev.source} source_b={envelope.source}"
                    )
                    metrics.append(
                        MetricRecord(
                            timestamp_ns=envelope.timestamp_ns,
                            source=f"analyzer.{self.name}",
                            kind="counter",
                            name="property_confluence_conflict_total",
                            value=float(self._total_conflicts),
                            detail=detail_str,
                        )
                    )
                    findings.append(
                        {
                            "analyzer": self.name,
                            "property": prop,
                            "source_a": prev.source,
                            "value_a": prev.raw_value,
                            "source_b": envelope.source,
                            "value_b": raw_val,
                            "delta_ms": round(delta_ms, 3),
                        }
                    )
                score = counts[1] / counts[0]
                metrics.append(
                    MetricRecord(
                        timestamp_ns=envelope.timestamp_ns,
                        source=f"analyzer.{self.name}",
                        kind="gauge",
                        name="property_confluence_agreement_score",
                        value=score,
                        detail=f"property={prop} source_a={prev.source} source_b={envelope.source}",
                    )
                )

            buf.append(
                _ValueObservation(
                    source=envelope.source,
                    timestamp_ns=envelope.timestamp_ns,
                    raw_value=raw_val,
                    normalized_value=norm_val,
                )
            )

        return AnalyzerOutput(metrics=metrics, findings=findings)

    def flush(self) -> AnalyzerOutput:
        return AnalyzerOutput()

    def summary(self) -> dict[str, Any]:
        pairs: dict[str, dict[str, Any]] = {}
        for (prop, src_a, src_b), (total, matches) in sorted(self._pair_counts.items()):
            key = f"{prop}:{src_a}->{src_b}"
            pairs[key] = {
                "comparisons": total,
                "matches": matches,
                "conflicts": total - matches,
                "agreement_score": round(matches / total, 4) if total else 1.0,
            }
        return {"analyzer": self.name, "pairs": pairs}
