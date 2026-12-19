"""Collect distinct Spansh property keys and categorical values."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_SAMPLE = Path("data/spansh/sample_galaxy_1month.jsonl")
DEFAULT_ANALYTICS_DIR = Path("data/spansh/analytics")


@dataclass
class SpanshCorpusInventory:
    """Collected Spansh keys by entity, observed value types, and distinct categorical values."""

    system_keys: list[str] = field(default_factory=list)
    star_keys: list[str] = field(default_factory=list)
    planet_keys: list[str] = field(default_factory=list)
    signal_keys: list[str] = field(default_factory=list)
    key_types: dict[tuple[str, str], str] = field(default_factory=dict)
    categorical_values: dict[str, list[str]] = field(default_factory=dict)


def collect_spansh_inventory(
    *,
    sample_path: Path = DEFAULT_SAMPLE,
    analytics_dir: Path = DEFAULT_ANALYTICS_DIR,
) -> SpanshCorpusInventory:
    """Collect Spansh property keys from sample JSONL and distinct values from analytics JSONs."""
    sys_keys: set[str] = set()
    star_keys: set[str] = set()
    planet_keys: set[str] = set()
    sig_keys: set[str] = set()
    type_sets: dict[tuple[str, str], set[str]] = {}

    def _record_types(scope: str, mapping: dict[str, Any]) -> None:
        for k, v in mapping.items():
            tname = type(v).__name__ if v is not None else "None"
            type_sets.setdefault((scope, k), set()).add(tname)

    if sample_path.exists():
        for line in sample_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            obj: dict[str, Any] = json.loads(line)
            sys_keys.update(obj.keys())
            _record_types("system", obj)
            for b in obj.get("bodies") or []:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "Star":
                    star_keys.update(b.keys())
                    _record_types("star", b)
                elif b.get("type") == "Planet":
                    planet_keys.update(b.keys())
                    _record_types("planet", b)
                if isinstance(b.get("signals"), dict):
                    sig_keys.update(b["signals"].keys())
                    _record_types("signals", b["signals"])

    cat_sets: dict[str, set[str]] = {
        "primary_star_type": set(),
        "planet_class": set(),
        "atmosphere_type": set(),
        "luminosity": set(),
        "genuses": set(),
    }

    def _load_json(name: str) -> dict[str, Any]:
        p = analytics_dir / f"{name}.json"
        if not p.exists():
            return {}
        return dict(json.loads(p.read_text(encoding="utf-8")))

    star_bio = _load_json("star_bio_prior")
    for row in star_bio.get("rows") or []:
        if row:
            cat_sets["primary_star_type"].add(str(row[0]))

    planet_bio = _load_json("planet_bio_genus")
    for row in planet_bio.get("rows") or []:
        if row:
            cat_sets["planet_class"].add(str(row[0]))

    atmo_bio = _load_json("atmosphere_bio_genus")
    for row in atmo_bio.get("rows") or []:
        if row:
            cat_sets["atmosphere_type"].add(str(row[0]))
    for g_map in (atmo_bio.get("constants") or {}).get("ATMO_GENUS_COUNTS", {}).values():
        if isinstance(g_map, dict):
            cat_sets["genuses"].update(str(k) for k in g_map.keys())

    star_body = _load_json("star_body_corr")
    for row in star_body.get("rows") or []:
        if len(row) >= 2:
            cat_sets["luminosity"].add(str(row[1]))

    return SpanshCorpusInventory(
        system_keys=sorted(sys_keys),
        star_keys=sorted(star_keys),
        planet_keys=sorted(planet_keys),
        signal_keys=sorted(sig_keys),
        key_types={k: " | ".join(sorted(v)) for k, v in type_sets.items()},
        categorical_values={k: sorted(v) for k, v in cat_sets.items()},
    )
