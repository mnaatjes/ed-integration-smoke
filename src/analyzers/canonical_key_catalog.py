"""Canonical Key & Localised Pair Catalog analyzer for Elite Dangerous envelopes."""

from __future__ import annotations

import dataclasses
import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ed_harness import AnalyzerOutput, DataCategory, HarnessEnvelope, MetricRecord

from analyzers._property_extract import _unwrap_payload


def _to_plain_value(obj: Any) -> Any:
    """Convert dataclasses or Pydantic models into plain dicts/lists for traversal."""
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return dataclasses.asdict(obj)
    if hasattr(obj, "__dict__") and not isinstance(obj, type):
        return {k: v for k, v in vars(obj).items() if not k.startswith("_")}
    return obj


def _classify_token(value: str) -> str:
    if value.startswith("$"):
        if ":#" in value:
            return "decorated_token"
        return "dollar_token"
    return "unwrapped_id"


@dataclass
class _CatalogEntry:
    canonical_key: str
    token_kind: str
    value_type: str
    count: int = 0
    unpaired_count: int = 0
    first_seen_ns: int = 0
    last_seen_ns: int = 0
    localised_values: set[str] = field(default_factory=set)
    field_paths: set[str] = field(default_factory=set)
    events: set[str] = field(default_factory=set)
    sources: set[str] = field(default_factory=set)
    categories: set[str] = field(default_factory=set)

    def to_dict(self) -> dict[str, Any]:
        return {
            "canonical_key": self.canonical_key,
            "token_kind": self.token_kind,
            "value_type": self.value_type,
            "count": self.count,
            "unpaired_count": self.unpaired_count,
            "localised_values": sorted(self.localised_values),
            "field_paths": sorted(self.field_paths),
            "events": sorted(self.events),
            "sources": sorted(self.sources),
            "categories": sorted(self.categories),
            "first_seen_ns": self.first_seen_ns,
            "last_seen_ns": self.last_seen_ns,
        }


class CanonicalKeyCatalogAnalyzer:
    """Scrapes canonical keys, *_Localised pairs, frequencies, and source/type metadata."""

    def __init__(self, *, catalog_path: Path | None = None) -> None:
        self._catalog_path = catalog_path
        self._entries: dict[str, _CatalogEntry] = {}
        self._seen_occurrences: set[tuple[str, str, str]] = set()
        self._by_token_kind: Counter[str] = Counter()
        self._by_source: Counter[str] = Counter()
        self._by_event: Counter[str] = Counter()
        self._occurrences_total = 0
        self._unpaired_total = 0
        self._unwrapped_total = 0
        self._envelopes_processed = 0

    @property
    def name(self) -> str:
        return "canonical-key-catalog"

    @property
    def categories(self) -> frozenset[DataCategory]:
        return frozenset({"raw_telemetry", "hydrated_model"})

    def _scan_node(
        self,
        node: Any,
        *,
        prefix: str,
        out: list[tuple[str, str, str, str | None, str]],
    ) -> None:
        plain = _to_plain_value(node)
        if isinstance(plain, dict):
            for key, raw_val in plain.items():
                if not isinstance(key, str) or key.endswith("_Localised"):
                    continue
                field_path = f"{prefix}.{key}" if prefix else key
                loc_key = f"{key}_Localised"
                loc_val = plain.get(loc_key)
                loc_str = str(loc_val) if isinstance(loc_val, str) and loc_val else None

                if isinstance(raw_val, str) and raw_val:
                    if raw_val.startswith("$") or loc_str is not None:
                        out.append(
                            (
                                field_path,
                                raw_val,
                                _classify_token(raw_val),
                                loc_str,
                                type(raw_val).__name__,
                            )
                        )
                elif isinstance(raw_val, (dict, list)) or dataclasses.is_dataclass(raw_val):
                    self._scan_node(raw_val, prefix=field_path, out=out)
        elif isinstance(plain, list):
            list_prefix = f"{prefix}[]" if prefix else "[]"
            for item in plain:
                if isinstance(item, (dict, list)) or dataclasses.is_dataclass(item):
                    self._scan_node(item, prefix=list_prefix, out=out)

    def process(self, envelope: HarnessEnvelope[Any]) -> AnalyzerOutput:
        if envelope.category not in self.categories:
            return AnalyzerOutput()

        self._envelopes_processed += 1
        root = _to_plain_value(_unwrap_payload(envelope.payload))
        event_name = str(
            root.get("event") if isinstance(root, dict) and root.get("event") else envelope.topic
        )

        matches: list[tuple[str, str, str, str | None, str]] = []
        self._scan_node(root, prefix="", out=matches)
        if not matches:
            return AnalyzerOutput()

        findings: list[dict[str, Any]] = []
        ts_ns = int(envelope.timestamp_ns)

        for field_path, canonical_key, token_kind, loc_str, value_type in matches:
            self._occurrences_total += 1
            self._by_token_kind[token_kind] += 1
            self._by_source[envelope.source] += 1
            self._by_event[event_name] += 1
            if loc_str is None:
                self._unpaired_total += 1
            if token_kind == "unwrapped_id":
                self._unwrapped_total += 1

            entry = self._entries.get(canonical_key)
            if entry is None:
                entry = _CatalogEntry(
                    canonical_key=canonical_key,
                    token_kind=token_kind,
                    value_type=value_type,
                    first_seen_ns=ts_ns,
                    last_seen_ns=ts_ns,
                )
                self._entries[canonical_key] = entry

            entry.count += 1
            entry.last_seen_ns = max(entry.last_seen_ns, ts_ns)
            if loc_str is not None:
                entry.localised_values.add(loc_str)
            else:
                entry.unpaired_count += 1
            entry.field_paths.add(field_path)
            entry.events.add(event_name)
            entry.sources.add(envelope.source)
            entry.categories.add(envelope.category)

            occ_key = (canonical_key, event_name, field_path)
            if occ_key not in self._seen_occurrences:
                self._seen_occurrences.add(occ_key)
                findings.append(
                    {
                        "analyzer": self.name,
                        "event": "new_canonical_key",
                        "canonical_key": canonical_key,
                        "token_kind": token_kind,
                        "localised": loc_str,
                        "field_path": field_path,
                        "source_event": event_name,
                        "source": envelope.source,
                        "category": envelope.category,
                        "value_type": value_type,
                    }
                )

        metrics = [
            MetricRecord(
                timestamp_ns=ts_ns,
                source=f"analyzer.{self.name}",
                kind="counter",
                name="canonical_key_occurrences_total",
                value=float(self._occurrences_total),
                detail=f"source={envelope.source} event={event_name}",
            ),
            MetricRecord(
                timestamp_ns=ts_ns,
                source=f"analyzer.{self.name}",
                kind="gauge",
                name="canonical_key_unique_total",
                value=float(len(self._entries)),
                detail=f"source={envelope.source}",
            ),
            MetricRecord(
                timestamp_ns=ts_ns,
                source=f"analyzer.{self.name}",
                kind="counter",
                name="canonical_key_unpaired_total",
                value=float(self._unpaired_total),
                detail=f"source={envelope.source}",
            ),
            MetricRecord(
                timestamp_ns=ts_ns,
                source=f"analyzer.{self.name}",
                kind="counter",
                name="canonical_key_unwrapped_total",
                value=float(self._unwrapped_total),
                detail=f"source={envelope.source}",
            ),
        ]
        return AnalyzerOutput(metrics=metrics, findings=findings)

    def flush(self) -> AnalyzerOutput:
        if self._catalog_path is not None:
            self._catalog_path.parent.mkdir(parents=True, exist_ok=True)
            self._catalog_path.write_text(
                json.dumps(self.summary(), indent=2) + "\n",
                encoding="utf-8",
            )
        return AnalyzerOutput()

    def summary(self) -> dict[str, Any]:
        catalog = [
            entry.to_dict()
            for entry in sorted(
                self._entries.values(),
                key=lambda item: (-item.count, item.canonical_key),
            )
        ]
        return {
            "analyzer": self.name,
            "envelopes_processed": self._envelopes_processed,
            "occurrences_total": self._occurrences_total,
            "unique_canonical_keys": len(self._entries),
            "unpaired_total": self._unpaired_total,
            "unwrapped_total": self._unwrapped_total,
            "by_token_kind": dict(sorted(self._by_token_kind.items())),
            "by_source": dict(sorted(self._by_source.items())),
            "by_event": dict(sorted(self._by_event.items())),
            "catalog": catalog,
        }
