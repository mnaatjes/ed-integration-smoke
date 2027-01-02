"""Unit tests for UC-02: Remote Telemetry Host Attach."""

from __future__ import annotations

import httpx
import pytest
from ed_runtime.adapters.driven import RemoteTelemetryAdapter, TelemetryHttpClient
from ed_runtime.bootstrap import build_runtime_context
from ed_runtime.core.ports import (
    RuntimeConfig,
    RuntimeLifecycleState,
    SidecarStartupError,
    TelemetryAuthError,
)


@pytest.mark.asyncio
async def test_uc02_attaches_to_remote_endpoint_and_detaches_cleanly() -> None:
    """Composition root selects RemoteTelemetryAdapter when telemetry_url is configured."""
    seen_headers: list[str | None] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        seen_headers.append(request.headers.get("X-API-Key"))
        return httpx.Response(200, json={"data": {"status": "ok"}})

    cfg = RuntimeConfig(telemetry_url="http://192.168.1.50:8080/", api_key="remote-secret")
    default_ctx = build_runtime_context(cfg)
    assert isinstance(default_ctx.telemetry_source, RemoteTelemetryAdapter)
    await default_ctx.orchestrator.stop()

    http = TelemetryHttpClient(
        "http://192.168.1.50:8080",
        api_key=cfg.api_key,
        transport=httpx.MockTransport(_handler),
    )
    adapter = RemoteTelemetryAdapter(cfg, http_client=http)
    ctx = build_runtime_context(cfg, telemetry_source=adapter)

    await ctx.orchestrator.start()
    started_state = ctx.orchestrator.state
    assert started_state is RuntimeLifecycleState.RUNNING
    assert seen_headers == ["remote-secret"]

    await ctx.orchestrator.stop()
    stopped_state = ctx.orchestrator.state
    assert stopped_state is RuntimeLifecycleState.STOPPED


@pytest.mark.asyncio
async def test_uc02_auth_rejection_fails_fast() -> None:
    """3b: 401/403 from remote ed-telemetry raises TelemetryAuthError immediately."""
    attempts = 0

    def _handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        del request
        attempts += 1
        return httpx.Response(401, json={"title": "Unauthorized"})

    cfg = RuntimeConfig(
        telemetry_url="http://192.168.1.50:8080",
        api_key="bad-key",
        startup_timeout_s=2.0,
    )
    http = TelemetryHttpClient(
        "http://192.168.1.50:8080",
        api_key=cfg.api_key,
        transport=httpx.MockTransport(_handler),
    )
    adapter = RemoteTelemetryAdapter(cfg, http_client=http)
    ctx = build_runtime_context(cfg, telemetry_source=adapter)

    with pytest.raises(TelemetryAuthError):
        await ctx.orchestrator.start()

    assert attempts == 1
    assert ctx.orchestrator.state is RuntimeLifecycleState.DEGRADED
    await ctx.orchestrator.stop()


@pytest.mark.asyncio
async def test_uc02_unreachable_timeout_surfaces_failure_reason() -> None:
    """3a: Remote connection failure includes underlying cause in SidecarStartupError."""

    def _handler(request: httpx.Request) -> httpx.Response:
        del request
        raise httpx.ConnectError("connection refused")

    cfg = RuntimeConfig(telemetry_url="http://192.168.1.50:8080", startup_timeout_s=0.03)
    http = TelemetryHttpClient(
        "http://192.168.1.50:8080",
        transport=httpx.MockTransport(_handler),
    )
    adapter = RemoteTelemetryAdapter(cfg, http_client=http, poll_interval_s=0.01)
    ctx = build_runtime_context(cfg, telemetry_source=adapter)

    with pytest.raises(SidecarStartupError, match="ConnectError: connection refused"):
        await ctx.orchestrator.start()

    assert ctx.orchestrator.state is RuntimeLifecycleState.DEGRADED
    await ctx.orchestrator.stop()
