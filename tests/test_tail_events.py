"""Offline unit tests for scripts/tail_events.py exercising all 3 ed-event-client patterns."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Mapping
from io import StringIO
from typing import Any

import pytest
from rich.console import Console

from scripts.tail_events import resolve_event_class, run_tail


class _FakeRawFrameStream:
    """In-memory RawFrameStreamProtocol yielding raw SSE frames and signaling stop."""

    def __init__(self, frames: list[Mapping[str, Any]], stop_event: asyncio.Event) -> None:
        self._frames = frames
        self._stop_event = stop_event

    async def open_stream(
        self,
        endpoint: str = "/api/v1/stream",
        topic: str | None = None,
    ) -> AsyncIterator[Mapping[str, Any]]:
        _ = (endpoint, topic)
        for frame in self._frames:
            await asyncio.sleep(0)
            yield frame
        await asyncio.sleep(0.05)
        self._stop_event.set()


@pytest.mark.asyncio
async def test_tail_events_observes_on_dynamic_auto_unsubscribe_and_wait_for() -> None:
    stop_event = asyncio.Event()
    frames: list[Mapping[str, Any]] = [
        {
            "timestamp": "2026-12-13T23:30:00Z",
            "event": "FSDJump",
            "StarSystem": "Sol",
            "SystemAddress": 10477373803,
            "StarPos": [0.0, 0.0, 0.0],
            "JumpDist": 11.4,
            "FuelUsed": 1.1,
            "FuelLevel": 29.0,
        },
        {
            "timestamp": "2026-12-13T23:30:01Z",
            "event": "Status",
            "Flags": 1,
            "Flags2": 0,
            "Pips": [4, 4, 4],
            "FireGroup": 0,
            "GuiFocus": 0,
        },
        {
            "timestamp": "2026-12-13T23:30:02Z",
            "event": "Status",
            "Flags": 3,
            "Flags2": 0,
            "Pips": [2, 4, 6],
            "FireGroup": 0,
            "GuiFocus": 0,
        },
    ]

    buffer = StringIO()
    console = Console(file=buffer, force_terminal=False, width=120)
    fake_stream = _FakeRawFrameStream(frames, stop_event)

    counts = await run_tail(
        base_url="http://offline.test",
        filter_historical=False,
        max_status=1,
        wait_event="StatusTelemetry",
        wait_timeout=2.0,
        console=console,
        raw_stream=fake_stream,
        stop_event=stop_event,
    )

    output = buffer.getvalue()
    assert counts["on"] == 1
    assert counts["sub"] == 1
    assert counts["wait_for"] == 1
    assert "[ON]" in output
    assert "[SUB]" in output
    assert "Auto-unsubscribed StatusTelemetry" in output
    assert "[WAIT_FOR]" in output


def test_resolve_event_class_resolves_known_ed_models() -> None:
    cls = resolve_event_class("StatusTelemetry")
    assert cls.__name__ == "StatusTelemetry"
