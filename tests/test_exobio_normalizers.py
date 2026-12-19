"""Offline unit tests for exobio_scout.normalizers."""

from __future__ import annotations

import json
from pathlib import Path

from exobio_scout.normalizers import (
    SpanshNormalizer,
    collect_spansh_inventory,
    evaluate_normalization,
    write_hitl_report,
)


def test_collect_evaluate_and_write_hitl(tmp_path: Path) -> None:
    sample_path = tmp_path / "sample.jsonl"
    sample_path.write_text(
        json.dumps(
            {
                "id64": 1,
                "name": "Sys A",
                "bodyCount": 3,
                "bodies": [
                    {"type": "Star", "subType": "G (White-Yellow) Star", "luminosity": "V"},
                    {
                        "type": "Planet",
                        "subType": "Rocky body",
                        "surfaceTemperature": 250.0,
                        "signals": {"signals": {"$SAA_SignalType_Biological;": 1}},
                    },
                ],
            }
        )
        + "\n",
        encoding="utf-8",
    )

    analytics_dir = tmp_path / "analytics"
    analytics_dir.mkdir()
    (analytics_dir / "star_bio_prior.json").write_text(
        json.dumps({"rows": [["G (White-Yellow) Star", 10, 1, 0.1, 1, 1]]}),
        encoding="utf-8",
    )

    inv = collect_spansh_inventory(sample_path=sample_path, analytics_dir=analytics_dir)
    assert "bodyCount" in inv.system_keys
    assert "surfaceTemperature" in inv.planet_keys
    assert "G (White-Yellow) Star" in inv.categorical_values["primary_star_type"]

    report = evaluate_normalization(inv)
    auto_keys = {f.spansh_key for f in report.field_matches if f.status == "auto"}
    hitl_keys = {f.spansh_key for f in report.field_matches if f.status == "hitl"}
    assert "bodyCount" in auto_keys
    assert "surfaceTemperature" in auto_keys
    assert "subType" in hitl_keys

    out_md = tmp_path / "hitl.md"
    write_hitl_report(report, out_path=out_md)
    text = out_md.read_text(encoding="utf-8")
    assert "# Spansh-to-`ed-models` Normalization HiTL Review" in text
    assert "`bodyCount`" in text
    assert "`G (White-Yellow) Star`" in text


def test_spansh_normalizer_system_body_station() -> None:
    norm = SpanshNormalizer()
    sys_out = norm.normalize_system(
        {
            "id64": 19365015,
            "name": "BD-12 1172",
            "bodyCount": 50,
            "allegiance": "Unknown",
            "coords": {"x": 1.0, "y": 2.0, "z": 3.0},
        }
    )
    assert sys_out["StarSystem"] == "BD-12 1172"
    assert sys_out["SystemAddress"] == 19365015
    assert sys_out["SystemAllegiance"] is None
    assert sys_out["StarPos"] == [1.0, 2.0, 3.0]

    star_out = norm.normalize_body(
        {
            "id64": (2 << 55) | 19365015,
            "type": "Star",
            "name": "BD-12 1172 A",
            "subType": "G (White-Yellow) Star",
            "spectralClass": "G2",
        }
    )
    assert star_out["SystemAddress"] == 19365015
    assert star_out["BodyID"] == 2
    assert star_out["StarType"] == "G"
    assert star_out["Subclass"] == 2

    planet_out = norm.normalize_body(
        {
            "id64": (5 << 55) | 19365015,
            "type": "Planet",
            "name": "BD-12 1172 1",
            "subType": "High metal content world",
            "atmosphereType": "Thin Carbon dioxide",
            "signals": {
                "signals": {"$SAA_SignalType_Biological;": 2},
                "genuses": ["$Codex_Ent_Stratum_Genus_Name;"],
            },
        }
    )
    assert planet_out["PlanetClass"] == "High metal content body"
    assert planet_out["AtmosphereType"] == "CarbonDioxide"
    assert planet_out["Genuses"] == [{"Genus": "$Codex_Ent_Stratum_Genus_Name;"}]

    st_out = norm.normalize_station({"name": "Explorer's Anchorage", "type": "Orbis Starport"})
    assert st_out["StationName"] == "Explorer's Anchorage"
    assert st_out["StationType"] == "Orbis Starport"
