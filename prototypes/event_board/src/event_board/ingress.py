"""ed-harness ingress builders for live ed-event-client streams and JSONL replays."""

from __future__ import annotations

import asyncio
import gzip
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any, Protocol, cast

from ed_harness import HarnessEnvelope


class EnvelopeIngress(Protocol):
    """Minimal protocol shared by ed-harness driving ingress adapters."""

    def stream(self) -> AsyncIterator[HarnessEnvelope[Any]]: ...

    async def close(self) -> None: ...


def count_replay_packets(path: Path) -> int:
    """Count non-empty lines in a .jsonl or .jsonl.gz capture file."""
    if not path.exists():
        raise FileNotFoundError(
            f"Replay file not found: {path}. Provide a valid .jsonl or .jsonl.gz capture."
        )
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as handle:
        return sum(1 for line in handle if line.strip())


def build_replay_ingress(path: Path) -> EnvelopeIngress:
    """Create a read-only JsonlReplayIngressAdapter for .jsonl or .jsonl.gz files."""
    from ed_harness.adapters.driving.jsonl_replay_ingress import JsonlReplayIngressAdapter

    if not path.exists():
        raise FileNotFoundError(
            f"Replay file not found: {path}. Provide a valid .jsonl or .jsonl.gz capture."
        )
    return cast(EnvelopeIngress, JsonlReplayIngressAdapter(path))


def build_live_ingress(
    *,
    base_url: str = "http://localhost:8080",
    api_key: str | None = None,
    filter_historical: bool = False,
) -> EnvelopeIngress:
    """Create an EdEventClientIngressAdapter backed by ed-event-client SSE."""
    from ed_event_client import StreamConfig, create_event_client
    from ed_harness.adapters.driving.event_client_ingress import EdEventClientIngressAdapter
    from ed_models import JournalEvent

    async def _event_stream() -> AsyncIterator[Any]:
        queue: asyncio.Queue[Any] = asyncio.Queue()
        cfg = StreamConfig(
            base_url=base_url,
            endpoint="/api/v1/stream",
            filter_historical=filter_historical,
            api_key=api_key,
        )
        client = create_event_client(config=cfg)

        @client.on(JournalEvent)
        async def _on_event(ev: JournalEvent) -> None:
            await queue.put(ev)

        async with client:
            while True:
                yield await queue.get()

    return cast(EnvelopeIngress, EdEventClientIngressAdapter(_event_stream))
