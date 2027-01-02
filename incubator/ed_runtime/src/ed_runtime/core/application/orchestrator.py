"""Application orchestrator for ed-runtime."""

from __future__ import annotations

from ed_runtime.core.ports.telemetry_source import (
    ConnectorDispatchPort,
    RuntimeConfig,
    RuntimeLifecycleState,
    TelemetryRuntimeError,
    TelemetrySourcePort,
    TelemetryStatusSnapshot,
    WatcherControlResult,
)


class RuntimeOrchestrator:
    """Coordinates Domain Pipeline lifecycle against injected driven ports."""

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

    def _require_source(self) -> TelemetrySourcePort:
        if self._telemetry_source is None:
            raise TelemetryRuntimeError("No TelemetrySourcePort configured on RuntimeOrchestrator.")
        return self._telemetry_source

    async def start(self) -> None:
        """Start or attach to the configured telemetry source."""
        source = self._require_source()
        self._state = RuntimeLifecycleState.STARTING
        try:
            await source.start()
        except Exception:
            self._state = RuntimeLifecycleState.DEGRADED
            raise
        self._state = RuntimeLifecycleState.RUNNING

    async def stop(self) -> None:
        """Stop or detach from the configured telemetry source cleanly."""
        if self._telemetry_source is None:
            self._state = RuntimeLifecycleState.STOPPED
            return
        self._state = RuntimeLifecycleState.STOPPING
        try:
            await self._telemetry_source.stop()
        finally:
            self._state = RuntimeLifecycleState.STOPPED

    async def get_status(self) -> TelemetryStatusSnapshot:
        """Inspect current health, watcher, and game-process status."""
        return await self._require_source().get_status()

    async def start_watching(self) -> WatcherControlResult:
        """Resume or start journal watching on the active telemetry source."""
        return await self._require_source().control_watcher("start")

    async def stop_watching(self) -> WatcherControlResult:
        """Pause or stop journal watching on the active telemetry source."""
        return await self._require_source().control_watcher("stop")
