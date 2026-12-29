"""Companion File-Delta Cadence analyzer (ADR 0050)."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from ed_harness import AnalyzerOutput, DataCategory, HarnessEnvelope
from ed_monitor import MetricRecord

from analyzers._property_extract import _unwrap_payload

_TRIGGER_TO_FILE: dict[str, str] = {
    "Market": "Market.json",
    "Cargo": "Cargo.json",
    "NavRoute": "NavRoute.json",
    "Outfitting": "Outfitting.json",
    "Shipyard": "Shipyard.json",
    "Backpack": "Backpack.json",
    "ShipLocker": "ShipLocker.json",
    "ModulesInfo": "ModulesInfo.json",
}


class FileDeltaCadenceAnalyzer:
    """Measures lag (ms) between journal triggers and companion telemetry.file_delta writes."""

    def __init__(self, *, spike_threshold_ms: float = 5000.0) -> None:
        self._spike_threshold_ms = spike_threshold_ms
        self._pending_triggers: dict[str, int] = {}
        self._lags_ms: dict[str, list[float]] = defaultdict(list)
        self._delta_counts: dict[str, int] = defaultdict(int)

    @property
    def name(self) -> str:
        return "file-delta-cadence"

    @property
    def categories(self) -> frozenset[DataCategory]:
        return frozenset({"raw_telemetry", "hydrated_model"})

    def process(self, envelope: HarnessEnvelope[Any]) -> AnalyzerOutput:
        event_name = self._extract_trigger_event(envelope)
        if event_name is not None:
            target_file = _TRIGGER_TO_FILE.get(event_name)
            if target_file is not None:
                self._pending_triggers[target_file] = envelope.timestamp_ns
            return AnalyzerOutput()

        if envelope.source == "ed-telemetry" and envelope.topic == "telemetry.file_delta":
            payload = envelope.payload
            target = payload.get("target") if isinstance(payload, dict) else None
            if not isinstance(target, str) or not target:
                return AnalyzerOutput()
            self._delta_counts[target] += 1
            trigger_ts = self._pending_triggers.pop(target, None)
            if trigger_ts is None:
                return AnalyzerOutput()

            lag_ms = max(0.0, (envelope.timestamp_ns - trigger_ts) / 1_000_000.0)
            self._lags_ms[target].append(lag_ms)
            metric = MetricRecord(
                timestamp_ns=envelope.timestamp_ns,
                source=f"analyzer.{self.name}",
                kind="timing",
                name="analyzer_file_delta_lag_ms",
                value=lag_ms,
                detail=f"target={target}",
            )
            findings: list[dict[str, Any]] = []
            if lag_ms >= self._spike_threshold_ms:
                findings.append(
                    {
                        "analyzer": self.name,
                        "event": "file_delta_lag_spike",
                        "target": target,
                        "lag_ms": round(lag_ms, 3),
                    }
                )
            return AnalyzerOutput(metrics=[metric], findings=findings)

        return AnalyzerOutput()

    @staticmethod
    def _extract_trigger_event(envelope: HarnessEnvelope[Any]) -> str | None:
        if envelope.source == "ed-telemetry" and envelope.topic == "telemetry.journal":
            payload = _unwrap_payload(envelope.payload)
            ev = payload.get("event") if isinstance(payload, dict) else None
            return ev if isinstance(ev, str) else None
        if envelope.source == "ed-event-client":
            return envelope.topic or None
        return None

    def flush(self) -> AnalyzerOutput:
        return AnalyzerOutput()

    def summary(self) -> dict[str, Any]:
        all_lags = [v for vals in self._lags_ms.values() for v in vals]
        by_target = {
            target: {
                "matched": len(vals),
                "avg_ms": round(sum(vals) / len(vals), 3),
                "max_ms": round(max(vals), 3),
            }
            for target, vals in sorted(self._lags_ms.items())
        }
        return {
            "matched_count": len(all_lags),
            "avg_lag_ms": round(sum(all_lags) / len(all_lags), 3) if all_lags else 0.0,
            "max_lag_ms": round(max(all_lags), 3) if all_lags else 0.0,
            "by_target": by_target,
            "delta_counts": dict(sorted(self._delta_counts.items())),
            "unmatched_triggers": sorted(self._pending_triggers.keys()),
        }
