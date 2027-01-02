"""Composition root wiring ed-runtime ports, adapters, and orchestrator."""

from __future__ import annotations

from dataclasses import dataclass

from ed_runtime.adapters.driven.managed_sidecar import ManagedSidecarAdapter
from ed_runtime.adapters.driven.remote_telemetry import RemoteTelemetryAdapter
from ed_runtime.core.application.orchestrator import RuntimeOrchestrator
from ed_runtime.core.ports.telemetry_source import (
    ConnectorDispatchPort,
    RuntimeConfig,
    TelemetrySourcePort,
)


@dataclass(frozen=True, slots=True)
class RuntimeContext:
    """Assembled runtime container produced by the composition root."""

    config: RuntimeConfig
    orchestrator: RuntimeOrchestrator
    telemetry_source: TelemetrySourcePort


def build_runtime_context(
    config: RuntimeConfig | None = None,
    *,
    telemetry_source: TelemetrySourcePort | None = None,
    connector_dispatch: ConnectorDispatchPort | None = None,
) -> RuntimeContext:
    """Assemble a RuntimeContext selecting remote or local sidecar telemetry."""
    resolved_config = config or RuntimeConfig()
    resolved_source = telemetry_source or (
        RemoteTelemetryAdapter(resolved_config)
        if resolved_config.telemetry_url
        else ManagedSidecarAdapter(resolved_config)
    )
    orchestrator = RuntimeOrchestrator(
        config=resolved_config,
        telemetry_source=resolved_source,
        connector_dispatch=connector_dispatch,
    )
    return RuntimeContext(
        config=resolved_config,
        orchestrator=orchestrator,
        telemetry_source=resolved_source,
    )
