"""Evaluate deterministic Spansh-to-ed-models equivalencies and flag HiTL items."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import ed_models.core.domain.events as ed_events

from exobio_scout.normalizers.collector import SpanshCorpusInventory

TARGET_MODELS = (
    "Scan",
    "FSDTarget",
    "StartJump",
    "FSSDiscoveryScan",
    "FSSBodySignals",
    "FSDJump",
    "Location",
)


@dataclass(frozen=True)
class FieldMatch:
    spansh_scope: str
    spansh_key: str
    ed_model_field: str | None
    matched_models: tuple[str, ...]
    status: str  # "auto" | "hitl"


@dataclass(frozen=True)
class ValueMatch:
    category: str
    spansh_value: str
    status: str  # "hitl"


@dataclass
class EvaluationReport:
    field_matches: list[FieldMatch] = field(default_factory=list)
    value_matches: list[ValueMatch] = field(default_factory=list)


def _extract_ed_model_fields() -> dict[str, list[tuple[str, str]]]:
    """Return {lowercase_field_name: [(model_name, exact_field_name), ...]}."""
    index: dict[str, list[tuple[str, str]]] = {}
    for model_name in TARGET_MODELS:
        cls: Any = getattr(ed_events, model_name, None)
        if cls is None:
            continue
        fields = (
            getattr(cls, "model_fields", None)
            or getattr(cls, "__dataclass_fields__", None)
            or getattr(cls, "__annotations__", None)
        )
        if not fields:
            continue
        for fname in fields:
            index.setdefault(fname.lower(), []).append((model_name, fname))
    return index


def evaluate_normalization(inventory: SpanshCorpusInventory) -> EvaluationReport:
    """Compare collected Spansh keys/values against ed-models fields."""
    ed_index = _extract_ed_model_fields()
    field_matches: list[FieldMatch] = []

    scopes = (
        ("system", inventory.system_keys),
        ("star", inventory.star_keys),
        ("planet", inventory.planet_keys),
        ("signals", inventory.signal_keys),
    )
    for scope, keys in scopes:
        for key in keys:
            hits = ed_index.get(key.lower(), [])
            if hits:
                exact_names = {h[1] for h in hits}
                models = tuple(sorted({h[0] for h in hits}))
                field_matches.append(
                    FieldMatch(
                        spansh_scope=scope,
                        spansh_key=key,
                        ed_model_field=next(iter(exact_names)),
                        matched_models=models,
                        status="auto",
                    )
                )
            else:
                field_matches.append(
                    FieldMatch(
                        spansh_scope=scope,
                        spansh_key=key,
                        ed_model_field=None,
                        matched_models=(),
                        status="hitl",
                    )
                )

    value_matches: list[ValueMatch] = []
    for category, vals in inventory.categorical_values.items():
        for val in vals:
            value_matches.append(ValueMatch(category=category, spansh_value=val, status="hitl"))

    return EvaluationReport(field_matches=field_matches, value_matches=value_matches)
