"""Application orchestrator skeleton for ed-runtime."""

from __future__ import annotations

from ed_runtime.core.ports.telemetry_source import (
    ConnectorDispatchPort,
    RuntimeConfig,
    RuntimeLifecycleState,
    TelemetrySourcePort,
)


class RuntimeOrchestrator:
    """Coordinates Domain Pipeline lifecycle against injected driven ports.

    Use-case behaviors (UC-01..UC-05) will be implemented incrementally
    following RFC 0042.
    """

    def __init__(
        self,
        config: RuntimeConfig,
        telemetry_source: TelemetrySourcePort | None = None,
        connector_dispatch: ConnectorDispatchPort | None = None,
    ) -> None:
        self._config = config
        self._telemetry_source = telemetry_source
        self._connector_dispatch = connector_dispatch
        self._state = RuntimeLifecycleState.IDLE

    @property
    def config(self) -> RuntimeConfig:
        """Return immutable runtime configuration."""
        return self._config

    @property
    def state(self) -> RuntimeLifecycleState:
        """Return current orchestrator lifecycle state."""
        return self._state
