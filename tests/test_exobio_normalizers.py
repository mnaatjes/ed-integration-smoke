"""Offline unit tests for exobio_scout.normalizers."""

from __future__ import annotations

import json
from pathlib import Path

from exobio_scout.normalizers import (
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
