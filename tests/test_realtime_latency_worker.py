"""Unit tests for realtime_latency_worker LatencyTracker."""

from __future__ import annotations

from ed_monitor import MonitorBus, RecordingSink

from ed_smoke_harness.workers.realtime_latency_worker import LatencyTracker


def test_latency_tracker_emits_stages_transitions_and_gaps() -> None:
    bus = MonitorBus()
    sink = RecordingSink()
    bus.subscribe(sink)
    tracker = LatencyTracker(bus=bus)

    tracker.record_event(
        event_name="StartJump",
        source_id=10,
        sse_ingest_ms=0.5,
        hydrate_ms=0.2,
        apply_event_ms=0.3,
        evaluate_rules_ms=0.1,
        state_mutated=True,
    )
    tracker.record_event(
        event_name="FSDJump",
        source_id=13,
        sse_ingest_ms=0.4,
        hydrate_ms=0.1,
        apply_event_ms=0.2,
        evaluate_rules_ms=0.1,
        state_mutated=False,
    )

    assert tracker.mutated_count == 1
    assert tracker.noop_count == 1
    assert tracker.gap_count == 2
    assert any(
        r.name == "inter_event_delta_ms" and r.detail == "StartJump->FSDJump"
        for r in sink.records
    )
    assert any(r.name == "sequence_gap" and r.value == 2 for r in sink.records)
    p50, p95, p99 = tracker.percentiles()
    assert p50 > 0.0 and p95 >= p50 and p99 >= p95
