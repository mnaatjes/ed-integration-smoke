"""Composition root wiring ed-runtime ports, adapters, and orchestrator."""

from __future__ import annotations

from dataclasses import dataclass

from ed_runtime.adapters.driven.connector_router import ConnectorRouterAdapter
from ed_runtime.adapters.driven.event_pipeline import EventClientStreamAdapter, StateReducer
from ed_runtime.adapters.driven.managed_sidecar import ManagedSidecarAdapter
from ed_runtime.adapters.driven.remote_telemetry import RemoteTelemetryAdapter
from ed_runtime.core.application.orchestrator import RuntimeOrchestrator
from ed_runtime.core.ports.telemetry_source import (
    ConnectorDispatchPort,
    EventStreamPort,
    RuntimeConfig,
    TelemetrySourcePort,
)


@dataclass(frozen=True, slots=True)
class RuntimeContext:
    """Assembled runtime container produced by the composition root."""

    config: RuntimeConfig
    orchestrator: RuntimeOrchestrator
    telemetry_source: TelemetrySourcePort
    event_stream: EventStreamPort | None = None
    connector_dispatch: ConnectorDispatchPort | None = None


def build_runtime_context(
    config: RuntimeConfig | None = None,
    *,
    telemetry_source: TelemetrySourcePort | None = None,
    event_stream: EventStreamPort | None = None,
    connector_dispatch: ConnectorDispatchPort | None = None,
    enable_event_stream: bool = False,
) -> RuntimeContext:
    """Assemble a RuntimeContext selecting remote, local sidecar, or injected adapters."""
    resolved_config = config or RuntimeConfig()
    resolved_source = telemetry_source or (
        RemoteTelemetryAdapter(resolved_config)
        if resolved_config.telemetry_url
        else ManagedSidecarAdapter(resolved_config)
    )
    resolved_stream = event_stream or (
        EventClientStreamAdapter(
            resolved_source.endpoint_url,
            api_key=resolved_config.api_key,
        )
        if enable_event_stream
        else None
    )
    resolved_dispatch = connector_dispatch or ConnectorRouterAdapter(resolved_config.routing)
    orchestrator = RuntimeOrchestrator(
        config=resolved_config,
        telemetry_source=resolved_source,
        connector_dispatch=resolved_dispatch,
        event_stream=resolved_stream,
        state_reducer=StateReducer(),
    )
    return RuntimeContext(
        config=resolved_config,
        orchestrator=orchestrator,
        telemetry_source=resolved_source,
        event_stream=resolved_stream,
        connector_dispatch=resolved_dispatch,
    )
