"""Evaluate deterministic Spansh-to-ed-models equivalencies with scored candidates."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any

import ed_models.core.domain.bodies as ed_bodies
import ed_models.core.domain.events as ed_events

from exobio_scout.normalizers.collector import SpanshCorpusInventory

_PREFIX_RE = re.compile(r"^(is|has|avg|total|primary|surface|orbital|solar)_?")
_CODEX_RE = re.compile(r"^\$Codex_Ent_(.+?)(?:_Genus)?_Name;$")
_ATMO_PREFIX_RE = re.compile(r"^(Hot\s+|Thin\s+|Thick\s+)+", re.IGNORECASE)


@dataclass(frozen=True)
class FieldMatch:
    spansh_scope: str
    spansh_key: str
    spansh_type: str
    primary_field: str | None
    primary_score: float
    secondary_field: str | None
    secondary_score: float
    matched_models: tuple[str, ...]
    status: str  # "auto" | "hitl"


@dataclass(frozen=True)
class ValueMatch:
    category: str
    spansh_value: str
    spansh_type: str
    primary_suggestion: str
    primary_score: float
    secondary_suggestion: str
    status: str  # "hitl"


@dataclass
class EvaluationReport:
    field_matches: list[FieldMatch] = field(default_factory=list)
    value_matches: list[ValueMatch] = field(default_factory=list)


def _norm_token(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _extract_all_ed_fields() -> dict[str, tuple[str, set[str]]]:
    """Return {exact_field_name: (exact_field_name, {model_names})}."""
    fields_map: dict[str, tuple[str, set[str]]] = {}
    for mod in (ed_events, ed_bodies):
        for attr_name in dir(mod):
            cls: Any = getattr(mod, attr_name, None)
            if cls is None or not isinstance(cls, type):
                continue
            fdict = (
                getattr(cls, "model_fields", None)
                or getattr(cls, "__dataclass_fields__", None)
                or getattr(cls, "__annotations__", None)
            )
            if not fdict:
                continue
            for fname in fdict:
                entry = fields_map.get(fname)
                if entry is None:
                    fields_map[fname] = (fname, {attr_name})
                else:
                    entry[1].add(attr_name)
    return fields_map


def _score_field(spansh_key: str, ed_field: str) -> float:
    if spansh_key == ed_field:
        return 1.0
    if _norm_token(spansh_key) == _norm_token(ed_field):
        return 0.95
    s_stripped = _PREFIX_RE.sub("", spansh_key.lower())
    e_stripped = _PREFIX_RE.sub("", ed_field.lower())
    if _norm_token(s_stripped) == _norm_token(e_stripped) and s_stripped:
        return 0.85
    return round(SequenceMatcher(None, _norm_token(spansh_key), _norm_token(ed_field)).ratio(), 3)


def _suggest_value(category: str, val: str) -> tuple[str, float, str]:
    if category == "primary_star_type":
        m = re.match(r"^([A-Z]+)\s*\(", val)
        if m:
            return m.group(1), 0.90, val.split("(")[0].strip()
        return val, 0.50, "-"
    if category == "planet_class":
        if val.endswith(" world"):
            return val[:-6] + " body", 0.85, val
        return val, 0.60, "-"
    if category == "atmosphere_type":
        cleaned = _ATMO_PREFIX_RE.sub("", val).strip()
        pascal = "".join(w.capitalize() for w in re.split(r"[\s-]+", cleaned) if w)
        return pascal or val, 0.85 if pascal != val else 0.60, cleaned
    if category == "genuses":
        m = _CODEX_RE.match(val)
        if m:
            # Preserve raw $Codex_Ent_*_Name; token for ed-models Genus hydration (1.00)
            return val, 1.00, m.group(1).replace("_", " ")
        return val, 0.50, "-"
    return val, 0.50, "-"


def evaluate_normalization(inventory: SpanshCorpusInventory) -> EvaluationReport:
    """Compare collected Spansh keys/values against all ed-models fields with scoring."""
    ed_fields = _extract_all_ed_fields()
    field_matches: list[FieldMatch] = []

    scopes = (
        ("system", inventory.system_keys),
        ("star", inventory.star_keys),
        ("planet", inventory.planet_keys),
        ("signals", inventory.signal_keys),
    )
    for scope, keys in scopes:
        for key in keys:
            scored = sorted(
                (
                    (_score_field(key, fname), fname, models)
                    for fname, (_, models) in ed_fields.items()
                ),
                key=lambda x: (-x[0], x[1]),
            )
            p_score, p_field, p_models = scored[0] if scored else (0.0, None, set())
            s_score, s_field, _ = scored[1] if len(scored) > 1 else (0.0, None, set())
            status = "auto" if p_score >= 0.95 else "hitl"
            field_matches.append(
                FieldMatch(
                    spansh_scope=scope,
                    spansh_key=key,
                    spansh_type=inventory.key_types.get((scope, key), "unknown"),
                    primary_field=p_field,
                    primary_score=p_score,
                    secondary_field=s_field,
                    secondary_score=s_score,
                    matched_models=tuple(sorted(p_models))[:4],
                    status=status,
                )
            )

    value_matches: list[ValueMatch] = []
    for category, vals in inventory.categorical_values.items():
        for val in vals:
            p_sug, p_sc, s_sug = _suggest_value(category, val)
            value_matches.append(
                ValueMatch(
                    category=category,
                    spansh_value=val,
                    spansh_type="str",
                    primary_suggestion=p_sug,
                    primary_score=p_sc,
                    secondary_suggestion=s_sug,
                    status="hitl",
                )
            )

    return EvaluationReport(field_matches=field_matches, value_matches=value_matches)
