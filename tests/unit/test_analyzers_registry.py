"""Unit tests for src/analyzers/ registry, TimingSkewAnalyzer, and ValueDivergenceAnalyzer."""

from __future__ import annotations

import pytest
from ed_harness import HarnessEnvelope

from analyzers import (
    EventCountsAnalyzer,
    SequenceLatencyAnalyzer,
    TimingSkewAnalyzer,
    ValueDivergenceAnalyzer,
    build_analyzers,
    list_analyzers,
)


def test_registry_lists_and_builds_canonical_analyzers() -> None:
    """Registry lists canonical names, expands 'all', and rejects unknown names."""
    expected = ["event-counts", "sequence-latency", "timing-skew", "value-divergence"]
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
