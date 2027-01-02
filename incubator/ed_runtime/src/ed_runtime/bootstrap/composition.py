"""Composition root wiring ed-runtime ports, adapters, and orchestrator."""

from __future__ import annotations

from dataclasses import dataclass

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


def build_runtime_context(
    config: RuntimeConfig | None = None,
    *,
    telemetry_source: TelemetrySourcePort | None = None,
    connector_dispatch: ConnectorDispatchPort | None = None,
) -> RuntimeContext:
    """Assemble a RuntimeContext without binding concrete use-case adapters yet."""
    resolved_config = config or RuntimeConfig()
    orchestrator = RuntimeOrchestrator(
        config=resolved_config,
        telemetry_source=telemetry_source,
        connector_dispatch=connector_dispatch,
    )
    return RuntimeContext(config=resolved_config, orchestrator=orchestrator)
