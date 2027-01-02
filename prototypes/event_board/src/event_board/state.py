"""Last-known property store fed by HarnessEnvelope records."""

from __future__ import annotations

import dataclasses
import json
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from ed_harness import HarnessEnvelope
from ed_models import resolve_display_name

from event_board.groups import resolve_group

_IGNORED_FIELDS = frozenset({"timestamp", "timestamp_ns", "event"})


@dataclass(frozen=True)
class PropertyRecord:
    """Single property entry showing the most recent observed value."""

    group: str
    prop_name: str
    model_event: str
    value: str
    timestamp_ns: int
    update_count: int = 1
    raw_value: Any = None
    canonical_key: str | None = None
    localised_value: str | None = None

    @property
    def key(self) -> tuple[str, str]:
        return (self.model_event, self.prop_name)

    def formatted_time(self) -> str:
        """Render UTC HH:MM:SS timestamp."""
        sec = self.timestamp_ns / 1_000_000_000
        return datetime.fromtimestamp(sec, tz=UTC).strftime("%H:%M:%S")

    def age_seconds(self, now_ns: int | None = None) -> float:
        """Return elapsed seconds since last update."""
        ref_ns = now_ns if now_ns is not None else time.time_ns()
        return max(0.0, (ref_ns - self.timestamp_ns) / 1_000_000_000)


def extract_payload_fields(payload: Any) -> dict[str, Any]:
    """Extract non-None fields from hydrated models, dataclasses, dicts, or JSON strings."""
    if isinstance(payload, dict):
        inner = payload.get("payload")
        if isinstance(inner, str) and inner.strip().startswith("{"):
            try:
                parsed = json.loads(inner)
                if isinstance(parsed, dict):
                    return {k: v for k, v in parsed.items() if v is not None}
            except json.JSONDecodeError:
                pass
        return {k: v for k, v in payload.items() if v is not None}
    if hasattr(payload, "model_dump"):
        dumped = payload.model_dump(exclude_none=True)
        if isinstance(dumped, dict):
            return dumped
    if dataclasses.is_dataclass(payload) and not isinstance(payload, type):
        return {k: v for k, v in dataclasses.asdict(payload).items() if v is not None}
    if hasattr(payload, "__dict__"):
        return {
            k: v
            for k, v in vars(payload).items()
            if not k.startswith("_") and v is not None
        }
    return {"value": payload}


def format_property_value(value: Any, *, max_len: int = 64) -> str:
    """Format a property value into a compact, ASCII-safe single-line string."""
    if isinstance(value, bool):
        text = "true" if value else "false"
    elif isinstance(value, float):
        text = f"{value:.4g}"
    elif isinstance(value, list):
        text = f"[{len(value)} items]" if len(value) > 3 else repr(value)
    elif isinstance(value, dict):
        text = f"{{{len(value)} keys}}" if len(value) > 2 else repr(value)
    else:
        text = str(value)
    if len(text) > max_len:
        return text[: max_len - 3] + "..."
    return text


class PropertyStore:
    """In-memory last-known property table updated from HarnessEnvelope streams."""

    def __init__(self) -> None:
        self._records: dict[tuple[str, str], PropertyRecord] = {}
        self.envelope_count: int = 0
        self.last_event_name: str = "-"
        self.last_update_ns: int = 0

    def get_record(self, model_event: str, prop_name: str) -> PropertyRecord | None:
        """Return the latest PropertyRecord for (model_event, prop_name) if present."""
        return self._records.get((model_event, prop_name))

    def ingest(self, envelope: HarnessEnvelope[Any]) -> int:
        """Ingest one HarnessEnvelope and return the number of updated properties."""
        fields = extract_payload_fields(envelope.payload)
        model_event = str(
            fields.get("event")
            or envelope.topic
            or type(envelope.payload).__name__
        )
        group = resolve_group(model_event)
        ts_ns = int(envelope.timestamp_ns)

        updated = 0
        for prop_name, raw_value in fields.items():
            if prop_name in _IGNORED_FIELDS:
                continue
            loc_raw = fields.get(f"{prop_name}_Localised")
            loc_str = str(loc_raw).strip() if isinstance(loc_raw, str) and loc_raw.strip() else None

            display_raw: Any = raw_value
            canonical_key: str | None = None
            if isinstance(raw_value, str) and raw_value:
                resolved = resolve_display_name(raw_value, localised=loc_str)
                if resolved != raw_value:
                    display_raw = resolved
                    canonical_key = raw_value
                elif raw_value.startswith("$"):
                    canonical_key = raw_value

            key = (model_event, prop_name)
            prev = self._records.get(key)
            count = (prev.update_count + 1) if prev is not None else 1
            self._records[key] = PropertyRecord(
                group=group,
                prop_name=prop_name,
                model_event=model_event,
                value=format_property_value(display_raw),
                timestamp_ns=ts_ns,
                update_count=count,
                raw_value=raw_value,
                canonical_key=canonical_key,
                localised_value=loc_str,
            )
            updated += 1

        self.envelope_count += 1
        self.last_event_name = model_event
        self.last_update_ns = max(self.last_update_ns, ts_ns)
        return updated

    def records_for_group(
        self,
        group_key: str,
        *,
        query: str = "",
    ) -> list[PropertyRecord]:
        """Return records for a group sorted by most recently updated, optionally filtered."""
        needle = query.strip().casefold()
        items = [
            rec
            for rec in self._records.values()
            if (group_key == "all" or rec.group == group_key)
            and (
                not needle
                or needle in rec.prop_name.casefold()
                or needle in rec.model_event.casefold()
                or needle in rec.value.casefold()
            )
        ]
        items.sort(key=lambda r: (-r.timestamp_ns, r.model_event, r.prop_name))
        return items

    def group_counts(self) -> dict[str, int]:
        """Return property counts keyed by concept group plus 'all'."""
        counts: dict[str, int] = {"all": len(self._records)}
        for rec in self._records.values():
            counts[rec.group] = counts.get(rec.group, 0) + 1
        return counts
