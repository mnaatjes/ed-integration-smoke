"""Unit tests for UC-01: Single-Host Managed Sidecar Lifecycle."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import httpx
import pytest
from ed_runtime.adapters.driven import ManagedSidecarAdapter, TelemetryHttpClient
from ed_runtime.bootstrap import build_runtime_context
from ed_runtime.core.ports import RuntimeConfig, RuntimeLifecycleState, SidecarStartupError


class _FakePopen:
    def __init__(self, *, exit_code: int | None = None, stderr_text: str = "") -> None:
        self._exit_code = exit_code
        self.terminated = False
        self.killed = False
        self.stderr = io.StringIO(stderr_text)

    def poll(self) -> int | None:
        return self._exit_code

    def terminate(self) -> None:
        self.terminated = True
        self._exit_code = 0

    def wait(self, timeout: float | None = None) -> int:
        del timeout
        return 0 if self._exit_code is None else self._exit_code

    def kill(self) -> None:
        self.killed = True
        self._exit_code = -9


@pytest.mark.asyncio
async def test_uc01_spawns_waits_for_health_and_terminates_cleanly(tmp_path: Path) -> None:
    """Fresh start spawns ed-telemetry, passes flags, reaches RUNNING, and terminates on stop."""
    calls = 0
    spawned: list[list[str]] = []
    fake_proc = _FakePopen()

    def _handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        assert request.headers.get("X-API-Key") == "secret-key"
        calls += 1
        if calls == 1:
            return httpx.Response(503, json={"status": "starting"})
        return httpx.Response(200, json={"data": {"status": "ok"}})

    def _factory(cmd: list[str]) -> Any:
        spawned.append(cmd)
        return fake_proc

    cfg = RuntimeConfig(
        sidecar_host="127.0.0.1",
        sidecar_port=8091,
        api_key="secret-key",
        journal_dir=tmp_path,
        startup_timeout_s=1.0,
    )
    http = TelemetryHttpClient(
        "http://127.0.0.1:8091",
        api_key=cfg.api_key,
        transport=httpx.MockTransport(_handler),
    )
    adapter = ManagedSidecarAdapter(
        cfg,
        http_client=http,
        process_factory=_factory,
        poll_interval_s=0.01,
    )
    ctx = build_runtime_context(cfg, telemetry_source=adapter)

    await ctx.orchestrator.start()
    started_state = ctx.orchestrator.state
    assert started_state is RuntimeLifecycleState.RUNNING
    assert adapter.owns_process is True
    assert len(spawned) == 1
    assert "--api-key" in spawned[0]
    assert "--journal-dir" in spawned[0]
    assert str(tmp_path) in spawned[0]

    await ctx.orchestrator.stop()
    stopped_state = ctx.orchestrator.state
    assert stopped_state is RuntimeLifecycleState.STOPPED
    assert fake_proc.terminated is True


@pytest.mark.asyncio
async def test_uc01_attaches_to_existing_healthy_sidecar_without_spawning() -> None:
    """2a: Existing healthy local sidecar is attached without spawning or killing it."""
    spawned: list[list[str]] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        del request
        return httpx.Response(200, json={"status": "ok"})

    cfg = RuntimeConfig(sidecar_port=8092)
    http = TelemetryHttpClient("http://127.0.0.1:8092", transport=httpx.MockTransport(_handler))
    adapter = ManagedSidecarAdapter(
        cfg,
        http_client=http,
        process_factory=lambda cmd: spawned.append(cmd),  # type: ignore[arg-type, return-value]
    )
    ctx = build_runtime_context(cfg, telemetry_source=adapter)

    await ctx.orchestrator.start()
    started_state = ctx.orchestrator.state
    assert started_state is RuntimeLifecycleState.RUNNING
    assert adapter.owns_process is False
    assert spawned == []

    await ctx.orchestrator.stop()
    stopped_state = ctx.orchestrator.state
    assert stopped_state is RuntimeLifecycleState.STOPPED


@pytest.mark.asyncio
async def test_uc01_startup_timeout_terminates_orphan_process() -> None:
    """3a: Unresponsive sidecar is terminated on timeout and state becomes DEGRADED."""
    fake_proc = _FakePopen(stderr_text="bind failed")

    def _handler(request: httpx.Request) -> httpx.Response:
        del request
        raise httpx.ConnectError("connection refused")

    cfg = RuntimeConfig(sidecar_port=8093, startup_timeout_s=0.03)
    http = TelemetryHttpClient("http://127.0.0.1:8093", transport=httpx.MockTransport(_handler))
    adapter = ManagedSidecarAdapter(
        cfg,
        http_client=http,
        process_factory=lambda _cmd: fake_proc,  # type: ignore[arg-type, return-value]
        poll_interval_s=0.01,
    )
    ctx = build_runtime_context(cfg, telemetry_source=adapter)

    with pytest.raises(SidecarStartupError, match="bind failed"):
        await ctx.orchestrator.start()

    assert fake_proc.terminated is True
    assert ctx.orchestrator.state is RuntimeLifecycleState.DEGRADED
    await ctx.orchestrator.stop()
