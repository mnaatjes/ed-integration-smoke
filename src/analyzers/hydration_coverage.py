"""Hydration Coverage analyzer (ADR 0050)."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from ed_harness import AnalyzerOutput, DataCategory, HarnessEnvelope
from ed_monitor import MetricRecord

from analyzers._property_extract import _unwrap_payload


class HydrationCoverageAnalyzer:
    """Compares raw telemetry.journal events against ed-event-client hydrated topics."""

    def __init__(self) -> None:
        self._raw_counts: dict[str, int] = defaultdict(int)
        self._hydrated_counts: dict[str, int] = defaultdict(int)
        self._total_raw: int = 0
        self._total_hydrated: int = 0

    @property
    def name(self) -> str:
        return "hydration-coverage"

    @property
    def categories(self) -> frozenset[DataCategory]:
        return frozenset({"raw_telemetry", "hydrated_model"})

    def process(self, envelope: HarnessEnvelope[Any]) -> AnalyzerOutput:
        updated = False
        if envelope.source == "ed-telemetry" and envelope.topic == "telemetry.journal":
            payload = _unwrap_payload(envelope.payload)
            event_name = payload.get("event") if isinstance(payload, dict) else None
            if isinstance(event_name, str) and event_name:
                self._raw_counts[event_name] += 1
                self._total_raw += 1
                updated = True
        elif envelope.source == "ed-event-client":
            event_name = envelope.topic
            if not event_name and isinstance(envelope.payload, dict):
                raw_ev = envelope.payload.get("event")
                event_name = raw_ev if isinstance(raw_ev, str) else ""
            if event_name:
                self._hydrated_counts[event_name] += 1
                self._total_hydrated += 1
                updated = True

        if not updated:
            return AnalyzerOutput()

        coverage = (
            min(1.0, self._total_hydrated / self._total_raw)
            if self._total_raw > 0
            else 1.0
        )
        unmatched = sum(
            max(0, raw_n - self._hydrated_counts.get(ev, 0))
            for ev, raw_n in self._raw_counts.items()
        )
        metrics = [
            MetricRecord(
                timestamp_ns=envelope.timestamp_ns,
                source=f"analyzer.{self.name}",
                kind="gauge",
                name="analyzer_hydration_coverage_ratio",
                value=round(coverage, 6),
                detail=f"raw={self._total_raw} hydrated={self._total_hydrated}",
            ),
            MetricRecord(
                timestamp_ns=envelope.timestamp_ns,
                source=f"analyzer.{self.name}",
                kind="counter",
                name="analyzer_hydration_unmatched_total",
                value=float(unmatched),
                detail=f"unmatched={unmatched}",
            ),
        ]
        return AnalyzerOutput(metrics=metrics)

    def flush(self) -> AnalyzerOutput:
        findings: list[dict[str, Any]] = []
        for event_name, raw_count in sorted(self._raw_counts.items()):
            hydrated_count = self._hydrated_counts.get(event_name, 0)
            if raw_count > hydrated_count:
                findings.append(
                    {
                        "analyzer": self.name,
                        "event": "unhydrated_journal_events",
                        "journal_event": event_name,
                        "raw_count": raw_count,
                        "hydrated_count": hydrated_count,
                        "missing_count": raw_count - hydrated_count,
                    }
                )
        return AnalyzerOutput(findings=findings)

    def summary(self) -> dict[str, Any]:
        unhydrated = {
            ev: raw_n - self._hydrated_counts.get(ev, 0)
            for ev, raw_n in sorted(self._raw_counts.items())
            if raw_n > self._hydrated_counts.get(ev, 0)
        }
        coverage = (
            round(min(1.0, self._total_hydrated / self._total_raw), 6)
            if self._total_raw > 0
            else 1.0
        )
        return {
            "total_raw": self._total_raw,
            "total_hydrated": self._total_hydrated,
            "coverage_ratio": coverage,
            "unhydrated_by_event": unhydrated,
        }
