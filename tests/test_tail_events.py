"""Offline unit tests for scripts/tail_events.py exercising all 3 patterns + control DTOs."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Mapping
from io import StringIO
from typing import Any

import pytest
from rich.console import Console

from scripts.analytics.tail_events import resolve_event_class, run_tail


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
async def test_tail_events_observes_on_dynamic_wait_for_and_control_dtos() -> None:
    stop_event = asyncio.Event()
    frames: list[Mapping[str, Any]] = [
        {"event": "connected"},
        {
            "topic": "telemetry.audit",
            "timestamp": "2026-12-14T00:00:00Z",
            "payload": json.dumps(
                {
                    "timestamp": "2026-12-14T00:00:00Z",
                    "action": "selected",
                    "target_path": "/tmp/Journal.log",
                    "detail": "Selected active journal",
                }
            ),
        },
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
        show_control=True,
        max_status=1,
        wait_event="StreamConnectedEvent",
        wait_timeout=2.0,
        console=console,
        raw_stream=fake_stream,
        stop_event=stop_event,
    )

    output = buffer.getvalue()
    assert counts["on"] == 1
    assert counts["sub"] == 1
    assert counts["wait_for"] == 1
    assert counts["control"] == 2
    assert "[ON]" in output
    assert "[SUB]" in output
    assert "[CTRL]" in output
    assert "StreamConnectedEvent" in output
    assert "TelemetryAuditEvent" in output
    assert "Auto-unsubscribed StatusTelemetry" in output
    assert "[WAIT_FOR]" in output


def test_resolve_event_class_resolves_ed_models_and_control_dtos() -> None:
    assert resolve_event_class("StatusTelemetry").__name__ == "StatusTelemetry"
    assert resolve_event_class("StreamConnectedEvent").__name__ == "StreamConnectedEvent"
    assert resolve_event_class("TelemetryAuditEvent").__name__ == "TelemetryAuditEvent"
    assert resolve_event_class("FileDeltaEvent").__name__ == "FileDeltaEvent"
