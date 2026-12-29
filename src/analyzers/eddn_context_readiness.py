"""EDDN Context Readiness analyzer (ADR 0050)."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from ed_harness import AnalyzerOutput, DataCategory, HarnessEnvelope
from ed_monitor import MetricRecord

from analyzers._property_extract import _lookup_dotted, _unwrap_payload

_EDDN_ELIGIBLE_EVENTS = frozenset(
    {
        "Scan",
        "FSSSignalDiscovered",
        "Docked",
        "Market",
        "Outfitting",
        "Shipyard",
        "FSDJump",
        "SAASignalsFound",
    }
)


class EddnContextReadinessAnalyzer:
    """Scores EDDN context completeness (star_system, system_address, ship_type)."""

    def __init__(self) -> None:
        self._star_system: str | None = None
        self._system_address: int | None = None
        self._ship_type: str | None = None
        self._eligible_total: int = 0
        self._ready_total: int = 0
        self._incomplete_total: int = 0
        self._missing_counts: dict[str, int] = defaultdict(int)

    @property
    def name(self) -> str:
        return "eddn-context-readiness"

    @property
    def categories(self) -> frozenset[DataCategory]:
        return frozenset({"raw_telemetry", "hydrated_model"})

    def process(self, envelope: HarnessEnvelope[Any]) -> AnalyzerOutput:
        if envelope.source == "ed-state-client" and envelope.topic == "game_state":
            self._update_from_game_state(envelope.payload)
            return AnalyzerOutput()

        if envelope.source != "ed-event-client":
            return AnalyzerOutput()

        payload = _unwrap_payload(envelope.payload)
        if isinstance(payload, dict):
            self._update_from_event(payload)

        event_name = envelope.topic
        if event_name not in _EDDN_ELIGIBLE_EVENTS:
            return AnalyzerOutput()

        self._eligible_total += 1
        star_sys = (
            payload.get("StarSystem") if isinstance(payload, dict) else None
        ) or self._star_system
        sys_addr = (
            payload.get("SystemAddress") if isinstance(payload, dict) else None
        ) or self._system_address
        ship = (
            payload.get("Ship") if isinstance(payload, dict) else None
        ) or self._ship_type

        missing: list[str] = []
        if not star_sys:
            missing.append("star_system")
        if sys_addr is None:
            missing.append("system_address")
        if not ship:
            missing.append("ship_type")

        findings: list[dict[str, Any]] = []
        if missing:
            self._incomplete_total += 1
            for field in missing:
                self._missing_counts[field] += 1
            findings.append(
                {
                    "analyzer": self.name,
                    "event": "eddn_incomplete_context",
                    "journal_event": event_name,
                    "missing_fields": missing,
                }
            )
        else:
            self._ready_total += 1

        ratio = self._ready_total / self._eligible_total
        metrics = [
            MetricRecord(
                timestamp_ns=envelope.timestamp_ns,
                source=f"analyzer.{self.name}",
                kind="gauge",
                name="analyzer_eddn_readiness_ratio",
                value=round(ratio, 6),
                detail=f"ready={self._ready_total} eligible={self._eligible_total}",
            ),
            MetricRecord(
                timestamp_ns=envelope.timestamp_ns,
                source=f"analyzer.{self.name}",
                kind="counter",
                name="analyzer_eddn_incomplete_total",
                value=float(self._incomplete_total),
                detail=f"incomplete={self._incomplete_total}",
            ),
        ]
        return AnalyzerOutput(metrics=metrics, findings=findings)

    def _update_from_game_state(self, payload: Any) -> None:
        if not isinstance(payload, dict):
            return
        star_sys = _lookup_dotted(payload, "location.star_system")
        if isinstance(star_sys, str) and star_sys:
            self._star_system = star_sys
        sys_addr = _lookup_dotted(payload, "location.system_address")
        if isinstance(sys_addr, int):
            self._system_address = sys_addr
        ship = _lookup_dotted(payload, "ship.ship_type")
        if isinstance(ship, str) and ship:
            self._ship_type = ship

    def _update_from_event(self, payload: dict[str, Any]) -> None:
        star_sys = payload.get("StarSystem")
        if isinstance(star_sys, str) and star_sys:
            self._star_system = star_sys
        sys_addr = payload.get("SystemAddress")
        if isinstance(sys_addr, int):
            self._system_address = sys_addr
        ship = payload.get("Ship")
        if isinstance(ship, str) and ship:
            self._ship_type = ship

    def flush(self) -> AnalyzerOutput:
        return AnalyzerOutput()

    def summary(self) -> dict[str, Any]:
        ratio = (
            round(self._ready_total / self._eligible_total, 6)
            if self._eligible_total > 0
            else 1.0
        )
        return {
            "eligible_total": self._eligible_total,
            "ready_total": self._ready_total,
            "incomplete_total": self._incomplete_total,
            "readiness_ratio": ratio,
            "missing_field_counts": dict(self._missing_counts),
        }
