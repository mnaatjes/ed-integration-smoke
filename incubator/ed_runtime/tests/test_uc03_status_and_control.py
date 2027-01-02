"""Unit tests for UC-03: Telemetry Watcher Status and Stream Control."""

from __future__ import annotations

import json

import httpx
import pytest
from ed_runtime.adapters.driven import RemoteTelemetryAdapter, TelemetryHttpClient
from ed_runtime.bootstrap import build_runtime_context
from ed_runtime.core.ports import RuntimeConfig, TelemetryControlError


@pytest.mark.asyncio
async def test_uc03_status_and_control_start_stop() -> None:
    """get_status normalizes health/watcher/game-process and control_watcher dispatches actions."""
    posted_actions: list[str] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/api/v1/system/health":
            return httpx.Response(200, json={"data": {"status": "healthy"}})
        if path == "/api/v1/system/watcher":
            return httpx.Response(
                200,
                json={"data": {"is_active": True, "monitored_directory": "/tmp/journals"}},
            )
        if path == "/api/v1/system/game-process":
            return httpx.Response(200, json={"data": {"running": True}})
        if path == "/api/v1/system/control" and request.method == "POST":
            body = json.loads(request.content.decode("utf-8"))
            posted_actions.append(body["action"])
            return httpx.Response(
                200,
                json={"data": {"action": body["action"], "result": f"{body['action']}ed"}},
            )
        return httpx.Response(404)

    cfg = RuntimeConfig(telemetry_url="http://127.0.0.1:8080")
    http = TelemetryHttpClient("http://127.0.0.1:8080", transport=httpx.MockTransport(_handler))
    ctx = build_runtime_context(cfg, telemetry_source=RemoteTelemetryAdapter(cfg, http_client=http))

    status = await ctx.orchestrator.get_status()
    assert status.reachable is True
    assert status.health_status == "healthy"
    assert status.watcher_active is True
    assert status.journal_dir == "/tmp/journals"
    assert status.game_running is True

    stop_res = await ctx.orchestrator.stop_watching()
    start_res = await ctx.orchestrator.start_watching()
    assert posted_actions == ["stop", "start"]
    assert stop_res.action == "stop"
    assert start_res.action == "start"
    await ctx.orchestrator.stop()


@pytest.mark.asyncio
async def test_uc03_offline_status_and_control_error() -> None:
    """2a/4a: Unreachable endpoint returns offline status; HTTP 503 raises control error."""

    def _handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/system/control":
            return httpx.Response(503, json={"title": "Service Unavailable"})
        raise httpx.ConnectError("connection refused")

    cfg = RuntimeConfig(telemetry_url="http://127.0.0.1:8080")
    http = TelemetryHttpClient("http://127.0.0.1:8080", transport=httpx.MockTransport(_handler))
    ctx = build_runtime_context(cfg, telemetry_source=RemoteTelemetryAdapter(cfg, http_client=http))

    status = await ctx.orchestrator.get_status()
    assert status.reachable is False
    assert status.health_status == "unreachable"
    assert status.error is not None

    with pytest.raises(TelemetryControlError, match="503"):
        await ctx.orchestrator.stop_watching()

    await ctx.orchestrator.stop()
