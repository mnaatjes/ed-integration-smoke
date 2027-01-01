"""Unit tests for src/analyzers/ registry, TimingSkewAnalyzer, and ValueDivergenceAnalyzer."""

from __future__ import annotations

import pytest
from ed_harness import HarnessEnvelope

from analyzers import (
    EddnContextReadinessAnalyzer,
    EventCountsAnalyzer,
    FileDeltaCadenceAnalyzer,
    HydrationCoverageAnalyzer,
    SequenceLatencyAnalyzer,
    StateTransitionAuditAnalyzer,
    StatusJournalDriftAnalyzer,
    TimingSkewAnalyzer,
    ValueDivergenceAnalyzer,
    build_analyzers,
    list_analyzers,
)


def test_registry_lists_and_builds_canonical_analyzers() -> None:
    """Registry lists canonical names, expands 'all', and rejects unknown names."""
    expected = [
        "canonical-key-catalog",
        "eddn-context-readiness",
        "event-counts",
        "file-delta-cadence",
        "hydration-coverage",
        "sequence-latency",
        "state-transition-audit",
        "status-journal-drift",
        "timing-skew",
        "value-divergence",
    ]
    assert list_analyzers() == expected
    all_instances = build_analyzers(["all"])
    assert [inst.name for inst in all_instances] == expected

    single = build_analyzers(["timing-skew,value-divergence"])
    assert len(single) == 2

    with pytest.raises(ValueError, match="Unknown analyzer"):
        build_analyzers(["nonexistent"])


def test_timing_skew_analyzer_computes_cross_source_delta_ms() -> None:
    """TimingSkewAnalyzer emits property_confluence_delta_ms and findings within window."""
    analyzer = TimingSkewAnalyzer()
    t0 = 1_000_000_000
    t1 = 1_250_000_000  # +250 ms

    out0 = analyzer.process(
        HarnessEnvelope(
            category="raw_telemetry",
            topic="FSDJump",
            timestamp_ns=t0,
            source="ed-telemetry",
            payload={"StarSystem": "Sol"},
        )
    )
    assert out0.metrics == []
    assert out0.findings == []

    out1 = analyzer.process(
        HarnessEnvelope(
            category="hydrated_model",
            topic="FSDJump",
            timestamp_ns=t1,
            source="ed-event-client",
            payload={"star_system": "Sol"},
        )
    )
    assert len(out1.metrics) == 1
    assert out1.metrics[0].name == "property_confluence_delta_ms"
    assert out1.metrics[0].value == pytest.approx(250.0)
    assert out1.findings == [
        {
            "analyzer": "timing-skew",
            "property": "star_system",
            "source_a": "ed-telemetry",
            "source_b": "ed-event-client",
            "delta_ms": 250.0,
        }
    ]
    summary = analyzer.summary()
    assert summary["properties"]["star_system"]["pairs"] == 1


def test_value_divergence_analyzer_scores_matches_and_conflicts() -> None:
    """ValueDivergenceAnalyzer scores normalized matches (1.0) and logs conflicts."""
    analyzer = ValueDivergenceAnalyzer()
    t0 = 1_000_000_000

    analyzer.process(
        HarnessEnvelope(
            category="raw_telemetry",
            topic="Loadout",
            timestamp_ns=t0,
            source="ed-telemetry",
            payload={"Ship": "Anaconda"},
        )
    )
    # Case-insensitive match
    out_match = analyzer.process(
        HarnessEnvelope(
            category="hydrated_model",
            topic="Loadout",
            timestamp_ns=t0 + 100_000_000,
            source="ed-event-client",
            payload={"ship": "anaconda"},
        )
    )
    assert len(out_match.metrics) == 1
    assert out_match.metrics[0].name == "property_confluence_agreement_score"
    assert out_match.metrics[0].value == pytest.approx(1.0)
    assert out_match.findings == []

    # Value conflict from state-client
    out_conflict = analyzer.process(
        HarnessEnvelope(
            category="hydrated_model",
            topic="GameState",
            timestamp_ns=t0 + 200_000_000,
            source="ed-state-client",
            payload={"ship": {"ship_type": "Sidewinder"}},
        )
    )
    names = [m.name for m in out_conflict.metrics]
    assert "property_confluence_conflict_total" in names
    assert "property_confluence_agreement_score" in names
    conflict_vals = [
        m.value for m in out_conflict.metrics if m.name == "property_confluence_conflict_total"
    ]
    assert conflict_vals == [1.0, 2.0]
    assert len(out_conflict.findings) == 2
    assert analyzer.summary()["pairs"]["ship_type:ed-telemetry->ed-event-client"]["matches"] == 1


def test_wrapped_telemetry_journal_and_event_counts_analyzer() -> None:
    """Wrapped telemetry.journal unwraps cleanly and EventCountsAnalyzer counts all categories."""
    skew = TimingSkewAnalyzer()
    counts = EventCountsAnalyzer(milestone_interval=2)

    wrapped = HarnessEnvelope(
        category="raw_telemetry",
        topic="telemetry.journal",
        timestamp_ns=1_000_000_000,
        source="ed-telemetry",
        payload={"payload": '{"event": "FSDJump", "StarSystem": "Arara"}\r\n'},
    )
    hydrated = HarnessEnvelope(
        category="hydrated_model",
        topic="FSDJump",
        timestamp_ns=1_050_000_000,
        source="ed-event-client",
        payload={"StarSystem": "Arara"},
    )

    skew.process(wrapped)
    out = skew.process(hydrated)
    assert len(out.metrics) == 1
    assert out.metrics[0].value == pytest.approx(50.0)

    c1 = counts.process(wrapped)
    c2 = counts.process(hydrated)
    c3 = counts.process(wrapped)
    assert c1.findings[0]["event"] == "new_source_topic"
    assert c2.findings[0]["event"] == "new_source_topic"
    assert c3.findings == []
    assert counts.summary()["total"] == 3
    assert counts.summary()["by_category"] == {"hydrated_model": 1, "raw_telemetry": 2}


def test_sequence_latency_analyzer_computes_stats_and_spikes() -> None:
    """SequenceLatencyAnalyzer tracks inter-event deltas, p95_ms, and latency spikes."""
    seq = SequenceLatencyAnalyzer(spike_threshold_ms=500.0)
    t0 = 1_000_000_000

    out1 = seq.process(
        HarnessEnvelope(
            category="hydrated_model",
            topic="game_state",
            timestamp_ns=t0,
            source="ed-state-client",
            payload={"sequence": 1},
        )
    )
    assert out1.metrics == ()

    out2 = seq.process(
        HarnessEnvelope(
            category="hydrated_model",
            topic="game_state",
            timestamp_ns=t0 + 100_000_000,  # +100ms
            source="ed-state-client",
            payload={"sequence": 2},
        )
    )
    assert len(out2.metrics) == 1
    assert out2.metrics[0].name == "analyzer_sequence_latency_ms"
    assert out2.metrics[0].value == pytest.approx(100.0)
    assert out2.findings == []

    out3 = seq.process(
        HarnessEnvelope(
            category="hydrated_model",
            topic="game_state",
            timestamp_ns=t0 + 700_000_000,  # +600ms -> spike
            source="ed-state-client",
            payload={"sequence": 3},
        )
    )
    assert len(out3.findings) == 1
    assert out3.findings[0]["event"] == "latency_spike"
    assert out3.findings[0]["sequence"] == 3

    stats = seq.summary()["streams"]["ed-state-client:game_state"]
    assert stats == {
        "intervals": 2,
        "min_ms": 100.0,
        "avg_ms": 350.0,
        "p95_ms": 600.0,
        "max_ms": 600.0,
        "spikes": 1,
    }


def test_hydration_coverage_analyzer_tracks_missing_events() -> None:
    """HydrationCoverageAnalyzer compares telemetry.journal events to ed-event-client."""
    analyzer = HydrationCoverageAnalyzer()
    analyzer.process(
        HarnessEnvelope(
            category="raw_telemetry",
            topic="telemetry.journal",
            timestamp_ns=1_000_000,
            source="ed-telemetry",
            payload={"payload": '{"event":"FSDJump","StarSystem":"Sol"}\r\n'},
        )
    )
    analyzer.process(
        HarnessEnvelope(
            category="raw_telemetry",
            topic="telemetry.journal",
            timestamp_ns=2_000_000,
            source="ed-telemetry",
            payload={"payload": '{"event":"Music","MusicTrack":"NoTrack"}\r\n'},
        )
    )
    out = analyzer.process(
        HarnessEnvelope(
            category="hydrated_model",
            topic="FSDJump",
            timestamp_ns=3_000_000,
            source="ed-event-client",
            payload={"event": "FSDJump"},
        )
    )
    assert out.metrics[0].name == "analyzer_hydration_coverage_ratio"
    assert out.metrics[0].value == pytest.approx(0.5)
    flushed = analyzer.flush()
    assert len(flushed.findings) == 1
    assert flushed.findings[0]["journal_event"] == "Music"
    assert analyzer.summary()["unhydrated_by_event"] == {"Music": 1}


def test_status_journal_drift_analyzer_detects_docked_mismatch() -> None:
    """StatusJournalDriftAnalyzer flags docked mismatches exceeding drift_threshold_ms."""
    analyzer = StatusJournalDriftAnalyzer(drift_threshold_ms=500.0)
    analyzer.process(
        HarnessEnvelope(
            category="raw_telemetry",
            topic="telemetry.status",
            timestamp_ns=1_000_000_000,
            source="ed-telemetry",
            payload={"payload": '{"event":"Status","Flags":1}'},
        )
    )
    out = analyzer.process(
        HarnessEnvelope(
            category="hydrated_model",
            topic="game_state",
            timestamp_ns=2_000_000_000,
            source="ed-state-client",
            payload={"location": {"docked": False}},
        )
    )
    assert len(out.findings) == 1
    assert out.findings[0]["event"] == "docked_state_drift"
    assert analyzer.summary()["drift_events"] == 1


def test_state_transition_audit_analyzer_catches_invariants() -> None:
    """StateTransitionAuditAnalyzer catches sequence, station, and jump invariants."""
    analyzer = StateTransitionAuditAnalyzer(jump_grace_ms=1000.0)
    analyzer.process(
        HarnessEnvelope(
            category="hydrated_model",
            topic="game_state",
            timestamp_ns=1_000_000_000,
            source="ed-state-client",
            payload={"sequence": 5, "location": {"docked": False, "star_system": "Sol"}},
        )
    )
    out = analyzer.process(
        HarnessEnvelope(
            category="hydrated_model",
            topic="game_state",
            timestamp_ns=5_000_000_000,
            source="ed-state-client",
            payload={
                "sequence": 4,
                "location": {
                    "docked": True,
                    "station_name": None,
                    "market_id": None,
                    "star_system": "Achenar",
                },
            },
        )
    )
    rules = {f["rule"] for f in out.findings}
    assert rules == {"sequence_regression", "docked_without_station", "unexplained_system_jump"}
    assert analyzer.summary()["violations_total"] == 3


def test_file_delta_cadence_analyzer_measures_lag() -> None:
    """FileDeltaCadenceAnalyzer measures lag between journal trigger and file_delta."""
    analyzer = FileDeltaCadenceAnalyzer(spike_threshold_ms=500.0)
    analyzer.process(
        HarnessEnvelope(
            category="raw_telemetry",
            topic="telemetry.journal",
            timestamp_ns=1_000_000_000,
            source="ed-telemetry",
            payload={"payload": '{"event":"Market"}\r\n'},
        )
    )
    out = analyzer.process(
        HarnessEnvelope(
            category="raw_telemetry",
            topic="telemetry.file_delta",
            timestamp_ns=1_250_000_000,
            source="ed-telemetry",
            payload={"action": "modified", "target": "Market.json"},
        )
    )
    assert len(out.metrics) == 1
    assert out.metrics[0].name == "analyzer_file_delta_lag_ms"
    assert out.metrics[0].value == pytest.approx(250.0)
    assert analyzer.summary()["matched_count"] == 1


def test_eddn_context_readiness_analyzer_scores_completeness() -> None:
    """EddnContextReadinessAnalyzer scores complete vs incomplete EDDN-eligible events."""
    analyzer = EddnContextReadinessAnalyzer()
    out_missing = analyzer.process(
        HarnessEnvelope(
            category="hydrated_model",
            topic="Scan",
            timestamp_ns=1_000_000_000,
            source="ed-event-client",
            payload={"BodyName": "Sol 1"},
        )
    )
    assert len(out_missing.findings) == 1
    assert set(out_missing.findings[0]["missing_fields"]) == {
        "star_system",
        "system_address",
        "ship_type",
    }

    analyzer.process(
        HarnessEnvelope(
            category="hydrated_model",
            topic="game_state",
            timestamp_ns=2_000_000_000,
            source="ed-state-client",
            payload={
                "location": {"star_system": "Sol", "system_address": 10477373803},
                "ship": {"ship_type": "krait_mkii"},
            },
        )
    )
    out_ready = analyzer.process(
        HarnessEnvelope(
            category="hydrated_model",
            topic="Docked",
            timestamp_ns=3_000_000_000,
            source="ed-event-client",
            payload={"StationName": "Abraham Lincoln"},
        )
    )
    assert out_ready.findings == []
    assert analyzer.summary()["readiness_ratio"] == pytest.approx(0.5)

