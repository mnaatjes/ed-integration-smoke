"""Unit tests for CanonicalKeyCatalogAnalyzer and registry wiring."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from ed_harness import HarnessEnvelope

from analyzers import build_analyzers, list_analyzers
from analyzers.canonical_key_catalog import CanonicalKeyCatalogAnalyzer


@dataclass(frozen=True)
class _FakeLocation:
    event: str = "Location"
    SystemEconomy: str = "$economy_Industrial;"
    SystemEconomy_Localised: str = "Industrial"
    Ship: str = "diamondbackxl"
    Ship_Localised: str = "Diamondback Explorer"
    Body: str = "Szilard Ring"
    Body_Localised: str | None = None


def test_registry_includes_canonical_key_catalog() -> None:
    assert "canonical-key-catalog" in list_analyzers()
    built = build_analyzers(["canonical-key-catalog"])
    assert len(built) == 1
    assert built[0].name == "canonical-key-catalog"


def test_catalog_scrapes_tokens_pairs_nested_lists_and_dumps_file(tmp_path: Path) -> None:
    out_file = tmp_path / "catalog.json"
    analyzer = CanonicalKeyCatalogAnalyzer(catalog_path=out_file)

    raw_env = HarnessEnvelope(
        category="raw_telemetry",
        topic="telemetry.journal",
        timestamp_ns=1_000_000_000,
        source="ed-telemetry",
        payload={
            "payload": json.dumps(
                {
                    "event": "ReceiveText",
                    "From": "$npc_name_decorate:#name=Duke Kordus;",
                    "Message": "$Police_Arrived01;",
                    "Message_Localised": "Police arrived",
                    "Factions": [
                        {
                            "Government": "$government_Corporate;",
                            "Government_Localised": "Corporate",
                        }
                    ],
                }
            )
        },
    )
    model_env = HarnessEnvelope(
        category="hydrated_model",
        topic="Location",
        timestamp_ns=2_000_000_000,
        source="ed-event-client",
        payload=_FakeLocation(),
    )

    out1 = analyzer.process(raw_env)
    assert len(out1.findings) == 3
    assert {m.name for m in out1.metrics} == {
        "canonical_key_occurrences_total",
        "canonical_key_unique_total",
        "canonical_key_unpaired_total",
        "canonical_key_unwrapped_total",
    }

    out2 = analyzer.process(model_env)
    assert len(out2.findings) == 2

    analyzer.flush()
    assert out_file.exists()
    written = json.loads(out_file.read_text(encoding="utf-8"))

    assert written["occurrences_total"] == 5
    assert written["unique_canonical_keys"] == 5
    assert written["unpaired_total"] == 1
    assert written["unwrapped_total"] == 1
    assert written["by_token_kind"] == {
        "decorated_token": 1,
        "dollar_token": 3,
        "unwrapped_id": 1,
    }

    by_key = {item["canonical_key"]: item for item in written["catalog"]}
    assert by_key["$economy_Industrial;"]["localised_values"] == ["Industrial"]
    assert by_key["diamondbackxl"]["token_kind"] == "unwrapped_id"
    assert by_key["$government_Corporate;"]["field_paths"] == ["Factions[].Government"]
    assert by_key["$npc_name_decorate:#name=Duke Kordus;"]["unpaired_count"] == 1
