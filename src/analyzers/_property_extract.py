"""Shared canonical property extraction for domain envelope analyzers."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from ed_harness import HarnessEnvelope


@dataclass(frozen=True)
class PropertySpec:
    """Maps source-specific dotted paths to a canonical property key."""

    canonical_name: str
    window_ms: float
    source_paths: dict[str, tuple[str, ...]]


DEFAULT_PROPERTY_SPECS: tuple[PropertySpec, ...] = (
    PropertySpec(
        canonical_name="ship_type",
        window_ms=2000.0,
        source_paths={
            "ed-telemetry": ("Ship",),
            "ed-event-client": ("Ship", "ship", "ship_type"),
            "ed-state-client": ("ship.ship_type",),
        },
    ),
    PropertySpec(
        canonical_name="star_system",
        window_ms=2000.0,
        source_paths={
            "ed-telemetry": ("StarSystem",),
            "ed-event-client": ("StarSystem", "star_system"),
            "ed-state-client": ("location.star_system",),
        },
    ),
    PropertySpec(
        canonical_name="docked",
        window_ms=2000.0,
        source_paths={
            "ed-telemetry": ("Docked",),
            "ed-event-client": ("Docked", "docked"),
            "ed-state-client": ("location.docked",),
        },
    ),
)


def _unwrap_payload(payload: Any) -> Any:
    """Unwrap stringified inner JSON in ed-telemetry telemetry.journal envelopes."""
    if isinstance(payload, dict) and isinstance(payload.get("payload"), str):
        raw = payload["payload"].strip()
        if raw.startswith("{"):
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    return parsed
            except json.JSONDecodeError:
                return payload
    return payload


def _lookup_dotted(obj: Any, dotted_path: str) -> Any:
    current = obj
    for part in dotted_path.split("."):
        if isinstance(current, dict):
            if part not in current:
                return None
            current = current[part]
        elif hasattr(current, part):
            current = getattr(current, part)
        else:
            return None
    return current


def normalize_property_value(value: Any) -> Any:
    """Normalize scalar values for cross-model equality comparison."""
    if isinstance(value, str):
        return value.strip().casefold()
    return value


def extract_canonical_properties(
    envelope: HarnessEnvelope[Any],
    specs: tuple[PropertySpec, ...] = DEFAULT_PROPERTY_SPECS,
) -> list[tuple[PropertySpec, Any]]:
    """Extract all mapped canonical (PropertySpec, value) pairs present in envelope.payload."""
    root = _unwrap_payload(envelope.payload)
    extracted: list[tuple[PropertySpec, Any]] = []
    for spec in specs:
        paths = spec.source_paths.get(envelope.source, ())
        for path in paths:
            val = _lookup_dotted(root, path)
            if val is not None:
                extracted.append((spec, val))
                break
    return extracted
