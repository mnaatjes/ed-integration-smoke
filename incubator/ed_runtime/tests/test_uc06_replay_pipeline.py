"""Unit tests for UC-06: Offline ed-harness Replay Driver (RFC 0042)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from ed_harness import iter_envelopes
from ed_harness.core.domain.envelope import HarnessEnvelope
from ed_models import parse_journal_event
from ed_runtime.adapters.driven import ConnectorRouterAdapter
from ed_runtime.bootstrap import build_runtime_context
from ed_runtime.core.ports import (
    ConnectorRoutingConfig,
    RuntimeConfig,
    RuntimeEventDelta,
    TelemetryStatusSnapshot,
    WatcherControlResult,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
SAMPLE_CORPUS = REPO_ROOT / ".local" / "captures" / "session_20261228_024040.jsonl"


class _ReplayTelemetrySource:
    endpoint_url = "replay://offline"

    async def start(self) -> None:
        return None

    async def stop(self) -> None:
        return None

    async def is_healthy(self) -> bool:
        return True

    async def get_status(self) -> TelemetryStatusSnapshot:
        return TelemetryStatusSnapshot(
            endpoint_url=self.endpoint_url,
            reachable=True,
            health_status="replay",
        )

    async def control_watcher(self, action: Any) -> WatcherControlResult:
        return WatcherControlResult(action=action, result="noop", endpoint_url=self.endpoint_url)


class _ReplayEventStream:
    """Test-only EventStreamPort reading HarnessEnvelope records via ed-harness."""

    def __init__(self, envelopes: list[HarnessEnvelope[Any]]) -> None:
        self._envelopes = envelopes
        self._callbacks: list[Callable[[Any], None]] = []

    def subscribe(self, callback: Callable[[Any], None]) -> Callable[[], None]:
        self._callbacks.append(callback)

        def _unsub() -> None:
            if callback in self._callbacks:
                self._callbacks.remove(callback)

        return _unsub

    async def start(self) -> None:
        for env in self._envelopes:
            payload = env.payload
            if isinstance(payload, dict) and "event" in payload:
                try:
                    event_obj = parse_journal_event(payload)
                except Exception:
                    continue
                for cb in list(self._callbacks):
                    cb(event_obj)

    async def stop(self) -> None:
        return None


@pytest.mark.asyncio
async def test_uc06_replay_synthetic_envelopes_through_pipeline(make_envelope: Any) -> None:
    """UC-06: Synthetic ed-harness envelopes drive UC-04 state + UC-05 dry-run offline."""
    envelopes = [
        make_envelope(
            category="hydrated_model",
            payload={
                "timestamp": "2026-12-28T02:41:00Z",
                "event": "FSDJump",
                "StarSystem": "Sol",
                "StarPos": [0.0, 0.0, 0.0],
                "SystemAddress": 10477373803,
            },
        ),
    ]
    router = ConnectorRouterAdapter(
        ConnectorRoutingConfig(enabled_targets=(("eddn", "journal"),), dry_run=True)
    )
    ctx = build_runtime_context(
        RuntimeConfig(),
        telemetry_source=_ReplayTelemetrySource(),
        event_stream=_ReplayEventStream(envelopes),
        connector_dispatch=router,
    )
    deltas: list[RuntimeEventDelta] = []
    ctx.orchestrator.subscribe(deltas.append)

    await ctx.orchestrator.start()
    await ctx.orchestrator.stop()

    assert len(deltas) == 1
    assert deltas[0].event_name == "FSDJump"
    assert len(router.recorded_payloads) == 1


@pytest.mark.asyncio
async def test_uc06_replay_captured_session_slice() -> None:
    """UC-06: Replay first 50 envelopes of captured session if present locally."""
    if not SAMPLE_CORPUS.exists():
        pytest.skip("Local capture corpus not present")

    slice_envelopes = []
    for idx, env in enumerate(iter_envelopes(SAMPLE_CORPUS)):
        slice_envelopes.append(env)
        if idx >= 49:
            break

    router = ConnectorRouterAdapter(
        ConnectorRoutingConfig(enabled_targets=(("eddn", "journal"),), dry_run=True)
    )
    ctx = build_runtime_context(
        RuntimeConfig(),
        telemetry_source=_ReplayTelemetrySource(),
        event_stream=_ReplayEventStream(slice_envelopes),
        connector_dispatch=router,
    )
    deltas: list[RuntimeEventDelta] = []
    ctx.orchestrator.subscribe(deltas.append)

    await ctx.orchestrator.start()
    await ctx.orchestrator.stop()
    assert len(deltas) > 0
