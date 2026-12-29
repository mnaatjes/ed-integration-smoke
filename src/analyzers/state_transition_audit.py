"""GameState Transition Audit analyzer (ADR 0050)."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from ed_harness import AnalyzerOutput, DataCategory, HarnessEnvelope
from ed_monitor import MetricRecord

from analyzers._property_extract import _lookup_dotted

_JUMP_TOPICS = frozenset({"FSDJump", "Location", "CarrierJump"})


class StateTransitionAuditAnalyzer:
    """Validates state-machine invariants across consecutive ed-state-client game_state frames."""

    def __init__(self, *, jump_grace_ms: float = 10_000.0) -> None:
        self._jump_grace_ns = int(jump_grace_ms * 1_000_000.0)
        self._last_jump_ts_ns: int | None = None
        self._prev_sequence: int | None = None
        self._prev_system: str | None = None
        self._frames_audited: int = 0
        self._violations_total: int = 0
        self._violations_by_rule: dict[str, int] = defaultdict(int)

    @property
    def name(self) -> str:
        return "state-transition-audit"

    @property
    def categories(self) -> frozenset[DataCategory]:
        return frozenset({"hydrated_model"})

    def process(self, envelope: HarnessEnvelope[Any]) -> AnalyzerOutput:
        if envelope.source == "ed-event-client" and envelope.topic in _JUMP_TOPICS:
            self._last_jump_ts_ns = envelope.timestamp_ns
            return AnalyzerOutput()

        if envelope.source != "ed-state-client" or envelope.topic != "game_state":
            return AnalyzerOutput()

        payload = envelope.payload
        if not isinstance(payload, dict):
            return AnalyzerOutput()

        self._frames_audited += 1
        findings: list[dict[str, Any]] = []

        seq = payload.get("sequence")
        if isinstance(seq, int):
            if self._prev_sequence is not None and seq < self._prev_sequence:
                findings.append(
                    self._record_violation(
                        "sequence_regression",
                        seq,
                        f"sequence decreased from {self._prev_sequence} to {seq}",
                    )
                )
            self._prev_sequence = seq

        docked = _lookup_dotted(payload, "location.docked")
        station = _lookup_dotted(payload, "location.station_name")
        market_id = _lookup_dotted(payload, "location.market_id")
        if docked is True and station is None and market_id is None:
            findings.append(
                self._record_violation(
                    "docked_without_station",
                    seq if isinstance(seq, int) else None,
                    "location.docked is True but station_name and market_id are null",
                )
            )

        curr_system = _lookup_dotted(payload, "location.star_system")
        if isinstance(curr_system, str) and curr_system:
            if (
                self._prev_system is not None
                and curr_system != self._prev_system
                and (
                    self._last_jump_ts_ns is None
                    or (envelope.timestamp_ns - self._last_jump_ts_ns) > self._jump_grace_ns
                )
            ):
                findings.append(
                    self._record_violation(
                        "unexplained_system_jump",
                        seq if isinstance(seq, int) else None,
                        f"star_system changed from {self._prev_system!r} "
                        f"to {curr_system!r} without recent jump event",
                    )
                )
            self._prev_system = curr_system

        metrics = [
            MetricRecord(
                timestamp_ns=envelope.timestamp_ns,
                source=f"analyzer.{self.name}",
                kind="counter",
                name="analyzer_state_audit_frames_total",
                value=float(self._frames_audited),
                detail=f"frames={self._frames_audited}",
            ),
            MetricRecord(
                timestamp_ns=envelope.timestamp_ns,
                source=f"analyzer.{self.name}",
                kind="counter",
                name="analyzer_state_audit_violations_total",
                value=float(self._violations_total),
                detail=f"violations={self._violations_total}",
            ),
        ]
        return AnalyzerOutput(metrics=metrics, findings=findings)

    def _record_violation(
        self, rule: str, sequence: int | None, detail: str
    ) -> dict[str, Any]:
        self._violations_total += 1
        self._violations_by_rule[rule] += 1
        finding: dict[str, Any] = {
            "analyzer": self.name,
            "event": "state_invariant_violation",
            "rule": rule,
            "detail": detail,
        }
        if sequence is not None:
            finding["sequence"] = sequence
        return finding

    def flush(self) -> AnalyzerOutput:
        return AnalyzerOutput()

    def summary(self) -> dict[str, Any]:
        return {
            "frames_audited": self._frames_audited,
            "violations_total": self._violations_total,
            "violations_by_rule": dict(self._violations_by_rule),
        }
