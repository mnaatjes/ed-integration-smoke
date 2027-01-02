"""Unit tests for UC-04: Live Event Stream and Commander State Subscription."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx
import pytest
from ed_models._generated.events.models import FSDJump
from ed_runtime.adapters.driven import RemoteTelemetryAdapter, TelemetryHttpClient
from ed_runtime.bootstrap import build_runtime_context
from ed_runtime.core.ports import RuntimeConfig, RuntimeEventDelta, RuntimeLifecycleState
from ed_state_client import GameState


class _FakeEventStream:
    def __init__(self, events: list[Any]) -> None:
        self._events = events
        self._callbacks: list[Callable[[Any], None]] = []
        self.started = False
        self.stopped = False

    def subscribe(self, callback: Callable[[Any], None]) -> Callable[[], None]:
        self._callbacks.append(callback)

        def _unsub() -> None:
            if callback in self._callbacks:
                self._callbacks.remove(callback)

        return _unsub

    async def start(self) -> None:
        self.started = True
        for ev in self._events:
            for cb in list(self._callbacks):
                cb(ev)

    async def stop(self) -> None:
        self.stopped = True


@pytest.mark.asyncio
async def test_uc04_streams_events_reduces_state_and_notifies_subscribers() -> None:
    """UC-04: Event stream updates GameState, notifies subscribers, and unsubscribes cleanly."""

    def _health(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(200, json={"data": {"status": "ok"}})

    jump = FSDJump(
        timestamp="2026-12-28T02:41:00Z",
        event="FSDJump",
        StarSystem="Sol",
        StarPos=(0.0, 0.0, 0.0),
        SystemAddress=10477373803,
    )
    stream = _FakeEventStream([jump])
    cfg = RuntimeConfig(telemetry_url="http://127.0.0.1:8080")
    http = TelemetryHttpClient("http://127.0.0.1:8080", transport=httpx.MockTransport(_health))
    ctx = build_runtime_context(
        cfg,
        telemetry_source=RemoteTelemetryAdapter(cfg, http_client=http),
        event_stream=stream,
    )

    deltas: list[RuntimeEventDelta] = []
    unsub = ctx.orchestrator.subscribe(deltas.append)

    await ctx.orchestrator.start()
    assert ctx.orchestrator.state is RuntimeLifecycleState.RUNNING
    assert stream.started is True
    assert len(deltas) == 1
    assert deltas[0].event_name == "FSDJump"
    assert isinstance(ctx.orchestrator.get_state(), GameState)

    unsub()
    assert ctx.orchestrator.ingest_event("malformed-not-a-model") is None
    assert len(deltas) == 1

    await ctx.orchestrator.stop()
    assert stream.stopped is True
