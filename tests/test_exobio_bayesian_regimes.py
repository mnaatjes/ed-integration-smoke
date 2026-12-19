"""Offline unit tests for exobio_scout.bayesian_regimes."""

from __future__ import annotations

from bayesian_pipeline import PipelineEngine
from exobio_scout.bayesian_regimes import build_exobio_pipeline


def test_exobio_bayesian_pipeline_progression() -> None:
    spec = build_exobio_pipeline()
    engine = PipelineEngine(spec, initial_prior=0.05)

    s1 = engine.process_event({"event": "FSDTarget", "StarClass": "G"})
    assert s1.regime == "pre_jump"
    assert s1.posterior > 0.05

    s2 = engine.process_event({"event": "FSSDiscoveryScan", "BodyCount": 14})
    assert s2.regime == "honked"
    assert s2.posterior > s1.posterior

    s3 = engine.process_event(
        {
            "event": "Scan",
            "BodyName": "Sys A 1 a",
            "PlanetClass": "Rocky body",
        }
    )
    assert s3.regime == "fss_body"
    assert len(s3.evidence_log) >= 3

    s4 = engine.process_event(
        {
            "event": "FSSBodySignals",
            "Signals": [{"Type": "$SAA_SignalType_Biological;", "Count": 3}],
        }
    )
    assert s4.regime == "bio_confirmed"
    assert s4.posterior > 0.60
