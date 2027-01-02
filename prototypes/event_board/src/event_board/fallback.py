"""Non-TTY / --plain / --json fallback renderer honoring RFC 0031 CLI-04..CLI-07."""

from __future__ import annotations

import json
import sys
from typing import TextIO

from event_board.groups import CONCEPT_GROUPS
from event_board.ingress import EnvelopeIngress
from event_board.state import PropertyStore


async def run_snapshot_fallback(
    ingress: EnvelopeIngress,
    *,
    mode: str,
    group_key: str = "all",
    query: str = "",
    out: TextIO | None = None,
) -> int:
    """Consume available envelopes from ingress and emit --json or --plain output."""
    stream = out if out is not None else sys.stdout
    store = PropertyStore()
    try:
        async for envelope in ingress.stream():
            store.ingest(envelope)
    finally:
        await ingress.close()

    records = store.records_for_group(group_key, query=query)
    if mode == "json":
        payload = {
            "envelope_count": store.envelope_count,
            "group": group_key,
            "properties": [
                {
                    "group": rec.group,
                    "property": rec.prop_name,
                    "model_event": rec.model_event,
                    "value": rec.value,
                    "canonical_key": rec.canonical_key,
                    "localised_value": rec.localised_value,
                    "last_updated": rec.formatted_time(),
                    "timestamp_ns": rec.timestamp_ns,
                    "update_count": rec.update_count,
                }
                for rec in records
            ],
        }
        stream.write(json.dumps(payload, indent=2) + "\n")
        return 0

    if mode == "quiet":
        return 0

    group_labels = {g.key: g.label for g in CONCEPT_GROUPS}
    label = group_labels.get(group_key, group_key)
    stream.write(
        f"[INFO] group={label} envelopes={store.envelope_count} properties={len(records)}\n"
    )
    for rec in records:
        canon = f" key={rec.canonical_key!r}" if rec.canonical_key else ""
        stream.write(
            f"{rec.formatted_time()} [{rec.group}] {rec.model_event}.{rec.prop_name}"
            f" value={rec.value!r}{canon} updates={rec.update_count}\n"
        )
    return 0
