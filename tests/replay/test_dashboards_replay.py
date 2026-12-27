"""Replay tests for dashboards/ using ed-harness pytest11 fixtures (ADR 0036)."""

from __future__ import annotations

import asyncio
import dataclasses
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ed_harness import HarnessEnvelope
from ed_harness.adapters.driving.jsonl_replay_ingress import JsonlReplayIngressAdapter

from dashboards.live_cockpit import render_cockpit_table, run_cockpit
from dashboards.replay_explorer import load_bundle_summary, query_jsonl_topic_counts


def _write_envelopes_jsonl(path: Path, envelopes: list[HarnessEnvelope[Any]]) -> Path:
    lines = [json.dumps(dataclasses.asdict(env)) for env in envelopes]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_live_cockpit_consumes_replay_ingress(
    tmp_path: Path,
    make_envelope: Callable[..., HarnessEnvelope[Any]],
    make_replay_ingress: Callable[[Path], JsonlReplayIngressAdapter],
) -> None:
    envelopes = [
        make_envelope(
            category="raw_telemetry",
            topic="FSDJump",
            payload={"event": "FSDJump", "StarSystem": "Sol"},
        ),
        make_envelope(
            category="raw_telemetry",
            topic="Scan",
            payload={"event": "Scan", "BodyName": "Sol 3"},
        ),
    ]
    jsonl_path = _write_envelopes_jsonl(tmp_path / "events.jsonl", envelopes)
    ingress = make_replay_ingress(jsonl_path)
    snapshot = asyncio.run(run_cockpit(ingress, live_ui=False))

    assert snapshot.total_envelopes == 2
    assert snapshot.topic_counts["FSDJump"] == 1
    assert snapshot.topic_counts["Scan"] == 1
    table = render_cockpit_table(snapshot)
    assert table.row_count == 2


def test_replay_explorer_queries_jsonl_and_bundle(
    tmp_path: Path,
    make_envelope: Callable[..., HarnessEnvelope[Any]],
    make_bundle_exporter: Callable[..., Path],
) -> None:
    corpus_dir = tmp_path / "corpus"
    corpus_dir.mkdir()
    envelopes = [
        make_envelope(
            category="raw_telemetry",
            topic="FSDJump",
            payload={"event": "FSDJump", "StarSystem": "Achenar"},
        ),
        make_envelope(
            category="raw_telemetry",
            topic="FSDJump",
            payload={"event": "FSDJump", "StarSystem": "Lave"},
        ),
        make_envelope(
            category="raw_telemetry",
            topic="FSSDiscoveryScan",
            payload={"event": "FSSDiscoveryScan", "BodyCount": 12},
        ),
    ]
    jsonl_path = _write_envelopes_jsonl(corpus_dir / "events.jsonl", envelopes)
    rows = query_jsonl_topic_counts(jsonl_path)
    counts = {row.topic: row.count for row in rows}
    assert counts == {"FSDJump": 2, "FSSDiscoveryScan": 1}

    bundle_dir = make_bundle_exporter(corpus_dir, calculators=[])
    manifest_path = bundle_dir / "manifest.json"
    summary = load_bundle_summary(manifest_path)
    assert isinstance(summary, dict)
