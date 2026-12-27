"""Offline validation tests for observability/ stack configuration (ADR 0036)."""

from __future__ import annotations

import json
from pathlib import Path

OBSERVABILITY_DIR = Path(__file__).resolve().parents[2] / "observability"


def test_docker_compose_defines_otel_lgtm_ports() -> None:
    compose_path = OBSERVABILITY_DIR / "docker-compose.yml"
    assert compose_path.exists()
    text = compose_path.read_text(encoding="utf-8")
    assert "otel-lgtm:" in text
    assert "grafana/otel-lgtm" in text
    for port_mapping in ("3000:3000", "4317:4317", "4318:4318"):
        assert port_mapping in text


def test_otel_collector_has_otlp_receivers_and_pipelines() -> None:
    collector_path = OBSERVABILITY_DIR / "otel-collector.yaml"
    assert collector_path.exists()
    text = collector_path.read_text(encoding="utf-8")
    tokens = (
        "receivers:",
        "otlp:",
        "grpc:",
        "http:",
        "pipelines:",
        "traces:",
        "metrics:",
        "logs:",
    )
    for token in tokens:
        assert token in text


def test_grafana_overview_dashboard_is_valid_json() -> None:
    dash_path = OBSERVABILITY_DIR / "grafana" / "dashboards" / "ed_harness_overview.json"
    assert dash_path.exists()
    data = json.loads(dash_path.read_text(encoding="utf-8"))
    assert data["uid"] == "ed-harness-overview"
    assert len(data["panels"]) >= 3
