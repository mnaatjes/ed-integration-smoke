"""Live (or replay) Rich cockpit consuming ed-harness IngressPort (ADR 0036)."""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
from collections import Counter, deque
from pathlib import Path
from typing import Any

from ed_harness import HarnessEnvelope, IngressPort
from ed_harness.adapters.driving.jsonl_replay_ingress import JsonlReplayIngressAdapter
from rich.console import Console
from rich.live import Live
from rich.table import Table


@dataclasses.dataclass
class CockpitSnapshot:
    """Aggregated view of envelopes observed from an IngressPort."""

    total_envelopes: int = 0
    topic_counts: Counter[str] = dataclasses.field(default_factory=Counter)
    recent_events: deque[tuple[str, str, str]] = dataclasses.field(
        default_factory=lambda: deque(maxlen=15)
    )


def _extract_summary(envelope: HarnessEnvelope[Any]) -> str:
    payload = envelope.payload
    if isinstance(payload, dict):
        for key in ("StarSystem", "BodyName", "event"):
            if key in payload:
                return f"{key}={payload[key]}"
    return repr(payload)[:60]


def render_cockpit_table(snapshot: CockpitSnapshot) -> Table:
    """Render a Rich table summarizing captured IngressPort envelopes."""
    table = Table(title=f"ED Harness Cockpit (Total: {snapshot.total_envelopes})")
    table.add_column("Source", style="cyan", no_wrap=True)
    table.add_column("Topic", style="bold white", no_wrap=True)
    table.add_column("Summary", style="green")
    for source, topic, summary in snapshot.recent_events:
        table.add_row(source, topic, summary)
    return table


async def run_cockpit(
    ingress: IngressPort[Any],
    *,
    console: Console | None = None,
    live_ui: bool = True,
) -> CockpitSnapshot:
    """Consume an IngressPort stream and return the resulting CockpitSnapshot."""
    snapshot = CockpitSnapshot()
    out_console = console or Console()

    async def _consume(live: Live | None = None) -> None:
        async for envelope in ingress.stream():
            snapshot.total_envelopes += 1
            snapshot.topic_counts[envelope.topic] += 1
            snapshot.recent_events.append(
                (envelope.source, envelope.topic, _extract_summary(envelope))
            )
            if live is not None:
                live.update(render_cockpit_table(snapshot))

    try:
        if live_ui:
            with Live(
                render_cockpit_table(snapshot),
                console=out_console,
                refresh_per_second=4,
            ) as live:
                await _consume(live)
        else:
            await _consume(None)
    finally:
        await ingress.close()

    return snapshot


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="live-cockpit",
        description="Read-only cockpit consuming ed-harness IngressPort.",
    )
    parser.add_argument("--replay", type=Path, required=True, help="JSONL corpus file to replay")
    args = parser.parse_args()

    ingress = JsonlReplayIngressAdapter(args.replay)
    snapshot = asyncio.run(run_cockpit(ingress, live_ui=True))
    Console().print(render_cockpit_table(snapshot))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
