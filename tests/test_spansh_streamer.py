"""Offline unit tests for exobio_scout.spansh_streamer."""

from __future__ import annotations

import gzip
import io
import json
import sqlite3
from pathlib import Path

from exobio_scout.spansh_streamer import stream_spansh_stream


def _make_gz_stream(systems: list[dict[str, object]]) -> io.BytesIO:
    lines = ["["]
    for i, sys_obj in enumerate(systems):
        suffix = "," if i < len(systems) - 1 else ""
        lines.append(json.dumps(sys_obj) + suffix)
    lines.append("]")
    raw = "\n".join(lines).encode("utf-8")
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb") as gz:
        gz.write(raw)
    buf.seek(0)
    return buf


def test_stream_spansh_stream_aggregates_and_retains(tmp_path: Path) -> None:
    systems = [
        {
            "id64": 1001,
            "name": "Test Sys A",
            "bodyCount": 3,
            "bodies": [
                {
                    "id64": 10010,
                    "type": "Star",
                    "mainStar": True,
                    "subType": "G (White-Yellow) Star",
                    "spectralClass": "G2",
                    "solarMasses": 1.0,
                    "surfaceTemperature": 5778.0,
                    "luminosity": "V",
                },
                {
                    "id64": 10011,
                    "type": "Planet",
                    "name": "Test Sys A 1",
                    "subType": "Rocky body",
                    "isLandable": True,
                    "atmosphereType": "CarbonDioxide",
                    "surfaceTemperature": 240.0,
                    "gravity": 0.45,
                    "distanceToArrival": 500.0,
                    "semiMajorAxis": 1.0,
                    "signals": {
                        "signals": {"$SAA_SignalType_Biological;": 3},
                        "genuses": ["$Codex_Ent_Stratum_Genus_Name;"],
                    },
                },
                {
                    "id64": 10012,
                    "type": "Planet",
                    "name": "Test Sys A 2",
                    "subType": "Icy body",
                    "isLandable": False,
                },
            ],
        },
        {
            "id64": 1002,
            "name": "Test Sys B",
            "bodyCount": 1,
            "bodies": [
                {
                    "id64": 10020,
                    "type": "Star",
                    "mainStar": True,
                    "subType": "M (Red dwarf) Star",
                }
            ],
        },
    ]

    gz_stream = _make_gz_stream(systems)
    db_path = tmp_path / "priors.db"
    summary_path = tmp_path / "summary.json"

    stats = stream_spansh_stream(
        gz_stream,
        db_path=db_path,
        summary_path=summary_path,
        total_compressed_bytes=gz_stream.getbuffer().nbytes,
        batch_size=1,
        chunk_size=64,
        show_live=False,
    )

    assert stats.systems_processed == 2
    assert stats.planets_retained == 2
    assert stats.bio_bodies_found == 1
    assert stats.parse_errors == 0
    assert stats.star_planet_counts["G (White-Yellow) Star"]["Rocky body"] == 1
    assert stats.star_bio_counts["G (White-Yellow) Star"]["Rocky body"] == 1
    assert stats.genus_counts["$Codex_Ent_Stratum_Genus_Name;"] == 1

    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    assert summary["systems_processed"] == 2
    assert summary["bio_bodies_found"] == 1

    with sqlite3.connect(db_path) as conn:
        sys_rows = conn.execute("SELECT COUNT(*) FROM systems").fetchone()[0]
        bio_rows = conn.execute("SELECT bio_signals FROM planets WHERE bio_signals > 0").fetchall()
    assert sys_rows == 2
    assert bio_rows == [(3,)]


def test_stream_spansh_stream_respects_max_systems(tmp_path: Path) -> None:
    systems = [
        {"id64": i, "name": f"Sys {i}", "bodies": []}
        for i in range(1, 6)
    ]
    gz_stream = _make_gz_stream(systems)
    stats = stream_spansh_stream(
        gz_stream,
        db_path=tmp_path / "priors.db",
        summary_path=tmp_path / "summary.json",
        max_systems=2,
        show_live=False,
    )
    assert stats.systems_processed == 2
