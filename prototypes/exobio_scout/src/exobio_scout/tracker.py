"""Headless per-system tracker wrapping the exobio Bayesian pipeline and body counters."""

from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass
from typing import Any

from bayesian_pipeline import PipelineEngine, PipelineSpec

from exobio_scout.bayesian_regimes import build_exobio_pipeline

BIO_SIGNAL_TYPE = "$SAA_SignalType_Biological;"


def event_to_payload(ev: Any) -> dict[str, Any]:
    """Convert an ed-models event (dataclass, dict, or wrapper) to a plain dict."""
    if isinstance(ev, dict):
        return ev
    if dataclasses.is_dataclass(ev) and not isinstance(ev, type):
        return dataclasses.asdict(ev)
    payload = getattr(ev, "payload", None)
    return payload if isinstance(payload, dict) else {}


@dataclass(frozen=True)
class TrackerSnapshot:
    """Immutable resolution snapshot emitted after an event changes tracker state."""

    event_name: str
    event_timestamp: str
    star_system: str
    system_address: int | None
    regime: str
    posterior: float
    halted: bool
    evidence_updates: int
    priors_used: str
    evidence_log_json: str
    body_count: int | None
    scanned_count: int
    bio_bodies: int
    total_bio_signals: int


class ExobioSystemTracker:
    """Processes journal payloads and tracks regime, posterior, and body/bio counters."""

    def __init__(self, spec: PipelineSpec | None = None, *, initial_prior: float = 0.05) -> None:
        self.spec = spec or build_exobio_pipeline()
        self.initial_prior = initial_prior
        self.engine = PipelineEngine(self.spec, initial_prior=initial_prior)
        self.star_system = ""
        self.system_address: int | None = None
        self.body_count: int | None = None
        self.seeded_count = 0
        self.scanned_ids: set[int] = set()
        self.bio_by_body: dict[int, int] = {}

    @property
    def scanned_count(self) -> int:
        return max(len(self.scanned_ids), self.seeded_count)

    def _reset(self) -> None:
        self.engine = PipelineEngine(self.spec, initial_prior=self.initial_prior)
        self.body_count = None
        self.seeded_count = 0
        self.scanned_ids.clear()
        self.bio_by_body.clear()

    def _update_counters(self, payload: dict[str, Any]) -> None:
        name = payload.get("event")
        if name == "FSSDiscoveryScan" and payload.get("BodyCount") is not None:
            bc = int(payload["BodyCount"])
            self.body_count = bc
            prog = float(payload.get("Progress") or 0.0)
            self.seeded_count = max(self.seeded_count, round(prog * bc))
        elif name == "FSSAllBodiesFound" and payload.get("Count") is not None:
            cnt = int(payload["Count"])
            self.body_count = cnt
            self.seeded_count = cnt
        elif name == "Scan" and payload.get("BodyID") is not None:
            self.scanned_ids.add(int(payload["BodyID"]))
        elif name in ("FSSBodySignals", "SAASignalsFound"):
            bid = payload.get("BodyID")
            sigs = payload.get("Signals") or []
            b_cnt = sum(
                int(s.get("Count", 0))
                for s in sigs
                if isinstance(s, dict) and s.get("Type") == BIO_SIGNAL_TYPE
            )
            if bid is not None and b_cnt > 0:
                self.bio_by_body[int(bid)] = b_cnt

    def process(self, event_name: str, payload: dict[str, Any]) -> TrackerSnapshot | None:
        """Apply one event. Returns a snapshot when evidence or counters changed."""
        payload = {**payload, "event": payload.get("event") or event_name}
        if payload["event"] == "FSDJump":
            self._reset()
        if payload["event"] in ("FSDJump", "Location"):
            self.star_system = str(payload.get("StarSystem") or self.star_system)
            addr = payload.get("SystemAddress")
            self.system_address = int(addr) if addr is not None else self.system_address

        before_counters = (
            self.body_count,
            self.scanned_count,
            len(self.bio_by_body),
            sum(self.bio_by_body.values()),
        )
        before_n = len(self.engine.state.evidence_log)
        self._update_counters(payload)
        state = self.engine.process_event(payload)
        new_recs = state.evidence_log[before_n:]
        after_counters = (
            self.body_count,
            self.scanned_count,
            len(self.bio_by_body),
            sum(self.bio_by_body.values()),
        )
        if not new_recs and before_counters == after_counters:
            return None

        priors = ", ".join(
            self.spec.bindings[(r.regime, r.field)].source.name
            for r in new_recs
            if (r.regime, r.field) in self.spec.bindings
        )
        log = [
            {
                "regime": r.regime,
                "field": r.field,
                "value": r.value,
                "likelihood": r.likelihood,
                "posterior_before": r.posterior_before,
                "posterior_after": r.posterior_after,
            }
            for r in state.evidence_log
        ]
        return TrackerSnapshot(
            event_name=event_name,
            event_timestamp=str(payload.get("timestamp") or ""),
            star_system=self.star_system,
            system_address=self.system_address,
            regime=state.regime,
            posterior=state.posterior,
            halted=state.halted,
            evidence_updates=len(state.evidence_log),
            priors_used=priors,
            evidence_log_json=json.dumps(log, default=str),
            body_count=self.body_count,
            scanned_count=self.scanned_count,
            bio_bodies=len(self.bio_by_body),
            total_bio_signals=sum(self.bio_by_body.values()),
        )
