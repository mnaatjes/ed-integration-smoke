"""Status vs. GameState Drift analyzer (ADR 0050)."""

from __future__ import annotations

from typing import Any

from ed_harness import AnalyzerOutput, DataCategory, HarnessEnvelope
from ed_monitor import MetricRecord

from analyzers._property_extract import _lookup_dotted, _unwrap_payload

_FLAG_DOCKED = 0x1


class StatusJournalDriftAnalyzer:
    """Detects lag/desync between telemetry.status Flags and game_state.location.docked."""

    def __init__(self, *, drift_threshold_ms: float = 2000.0) -> None:
        self._drift_threshold_ms = drift_threshold_ms
        self._status_docked: bool | None = None
        self._status_ts_ns: int | None = None
        self._state_docked: bool | None = None
        self._state_ts_ns: int | None = None
        self._comparisons: int = 0
        self._drift_events: int = 0
        self._currently_drifted: bool = False

    @property
    def name(self) -> str:
        return "status-journal-drift"

    @property
    def categories(self) -> frozenset[DataCategory]:
        return frozenset({"raw_telemetry", "hydrated_model"})

    def process(self, envelope: HarnessEnvelope[Any]) -> AnalyzerOutput:
        updated = False
        if envelope.source == "ed-telemetry" and envelope.topic == "telemetry.status":
            payload = _unwrap_payload(envelope.payload)
            flags = payload.get("Flags") if isinstance(payload, dict) else None
            if isinstance(flags, int):
                self._status_docked = bool(flags & _FLAG_DOCKED)
                self._status_ts_ns = envelope.timestamp_ns
                updated = True
        elif envelope.source == "ed-state-client" and envelope.topic == "game_state":
            docked = _lookup_dotted(envelope.payload, "location.docked")
            if isinstance(docked, bool):
                self._state_docked = docked
                self._state_ts_ns = envelope.timestamp_ns
                updated = True

        if (
            not updated
            or self._status_docked is None
            or self._state_docked is None
            or self._status_ts_ns is None
            or self._state_ts_ns is None
        ):
            return AnalyzerOutput()

        self._comparisons += 1
        drifted = self._status_docked != self._state_docked
        lag_ms = abs(self._status_ts_ns - self._state_ts_ns) / 1_000_000.0

        findings: list[dict[str, Any]] = []
        if drifted and lag_ms >= self._drift_threshold_ms:
            if not self._currently_drifted:
                self._drift_events += 1
                findings.append(
                    {
                        "analyzer": self.name,
                        "event": "docked_state_drift",
                        "status_docked": self._status_docked,
                        "state_docked": self._state_docked,
                        "lag_ms": round(lag_ms, 3),
                    }
                )
            self._currently_drifted = True
        elif not drifted:
            self._currently_drifted = False

        metrics = [
            MetricRecord(
                timestamp_ns=envelope.timestamp_ns,
                source=f"analyzer.{self.name}",
                kind="counter",
                name="analyzer_status_drift_total",
                value=float(self._drift_events),
                detail=f"comparisons={self._comparisons}",
            ),
            MetricRecord(
                timestamp_ns=envelope.timestamp_ns,
                source=f"analyzer.{self.name}",
                kind="gauge",
                name="analyzer_status_drift_active",
                value=1.0 if drifted else 0.0,
                detail=f"status={self._status_docked} state={self._state_docked}",
            ),
        ]
        return AnalyzerOutput(metrics=metrics, findings=findings)

    def flush(self) -> AnalyzerOutput:
        return AnalyzerOutput()

    def summary(self) -> dict[str, Any]:
        return {
            "comparisons": self._comparisons,
            "drift_events": self._drift_events,
            "currently_drifted": self._currently_drifted,
            "last_status_docked": self._status_docked,
            "last_state_docked": self._state_docked,
        }
