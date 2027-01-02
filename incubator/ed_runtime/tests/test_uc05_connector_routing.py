"""Unit tests for UC-05: Outbound Translation and Connector Routing Controls."""

from __future__ import annotations

from typing import Any

import httpx
import pytest
from ed_models._generated.events.models import FSDJump, Shutdown
from ed_runtime.adapters.driven import (
    ConnectorRouterAdapter,
    RemoteTelemetryAdapter,
    TelemetryHttpClient,
)
from ed_runtime.bootstrap import build_runtime_context
from ed_runtime.core.ports import ConnectorRoutingConfig, RuntimeConfig


class _FailingConnector:
    async def dispatch_async(
        self,
        source: Any,
        provider: str,
        endpoint: str,
        *,
        buffered: bool = False,
        validate: bool = False,
    ) -> dict[str, Any]:
        del source, provider, endpoint, buffered, validate
        raise RuntimeError("upstream 429 rate limited")


@pytest.mark.asyncio
async def test_uc05_dry_run_translates_eligible_events_and_skips_ineligible() -> None:
    """UC-05: Dry-run records translated EDDN payloads and filters ineligible events."""
    jump = FSDJump(
        timestamp="2026-12-28T02:41:00Z",
        event="FSDJump",
        StarSystem="Sol",
        StarPos=(0.0, 0.0, 0.0),
        SystemAddress=10477373803,
    )
    shutdown = Shutdown(timestamp="2026-12-28T02:42:00Z", event="Shutdown")

    router = ConnectorRouterAdapter(
        ConnectorRoutingConfig(enabled_targets=(("eddn", "journal"),), dry_run=True)
    )
    cfg = RuntimeConfig(
        telemetry_url="http://127.0.0.1:8080",
        routing=ConnectorRoutingConfig(enabled_targets=(("eddn", "journal"),), dry_run=True),
    )
    http = TelemetryHttpClient(
        "http://127.0.0.1:8080",
        transport=httpx.MockTransport(lambda _r: httpx.Response(200)),
    )
    ctx = build_runtime_context(
        cfg,
        telemetry_source=RemoteTelemetryAdapter(cfg, http_client=http),
        connector_dispatch=router,
    )

    await ctx.orchestrator.ingest_event_async(jump)
    await ctx.orchestrator.ingest_event_async(shutdown)

    assert len(router.recorded_payloads) == 1
    assert router.recorded_payloads[0]["provider"] == "eddn"
    statuses = ctx.orchestrator.get_connector_statuses()
    assert statuses[0].dry_run_count == 1
    assert statuses[0].filtered_count == 1

    ctx.orchestrator.set_connector_enabled("eddn", "journal", False)
    await ctx.orchestrator.ingest_event_async(jump)
    assert len(router.recorded_payloads) == 1
    await ctx.orchestrator.stop()


@pytest.mark.asyncio
async def test_uc05_live_connector_failure_is_isolated() -> None:
    """3a: Outbound connector failure increments failed_count without crashing orchestrator."""
    jump = FSDJump(
        timestamp="2026-12-28T02:41:00Z",
        event="FSDJump",
        StarSystem="Sol",
        StarPos=(0.0, 0.0, 0.0),
        SystemAddress=10477373803,
    )
    router = ConnectorRouterAdapter(
        ConnectorRoutingConfig(enabled_targets=(("eddn", "journal"),), dry_run=False),
        connector=_FailingConnector(),  # type: ignore[arg-type]
    )
    await router.dispatch(jump)
    statuses = router.get_statuses()
    assert statuses[0].failed_count == 1
    assert statuses[0].last_error == "RuntimeError: upstream 429 rate limited"
