"""Application orchestrator for ed-runtime."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from typing import Any

from ed_runtime.adapters.driven.event_pipeline import StateReducer
from ed_runtime.core.ports.telemetry_source import (
    ConnectorDeliveryStatus,
    ConnectorDispatchPort,
    EventStreamPort,
    RuntimeConfig,
    RuntimeEventDelta,
    RuntimeLifecycleState,
    TelemetryRuntimeError,
    TelemetrySourcePort,
    TelemetryStatusSnapshot,
    WatcherControlResult,
)

logger = logging.getLogger(__name__)


def _extract_event_meta(event: Any) -> tuple[str, str]:
    if isinstance(event, dict):
        return str(event.get("event", "Unknown")), str(event.get("timestamp", ""))
    name = str(getattr(event, "event", type(event).__name__))
    ts = str(getattr(event, "timestamp", ""))
    return name, ts


class RuntimeOrchestrator:
    """Coordinates telemetry lifecycle, state reduction, subscriptions, and connectors."""

    def __init__(
        self,
        config: RuntimeConfig,
        telemetry_source: TelemetrySourcePort | None = None,
        connector_dispatch: ConnectorDispatchPort | None = None,
        event_stream: EventStreamPort | None = None,
        state_reducer: StateReducer | None = None,
    ) -> None:
        self._config = config
        self._telemetry_source = telemetry_source
        self._connector_dispatch = connector_dispatch
        self._event_stream = event_stream
        self._state_reducer = state_reducer or StateReducer()
        self._state = RuntimeLifecycleState.IDLE
        self._subscribers: list[Callable[[RuntimeEventDelta], None]] = []
        self._stream_unsub: Callable[[], None] | None = None
        self._dispatch_tasks: set[asyncio.Task[None]] = set()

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

    def get_state(self) -> Any:
        """Return current reduced Commander GameState (UC-04)."""
        return self._state_reducer.state

    def subscribe(self, callback: Callable[[RuntimeEventDelta], None]) -> Callable[[], None]:
        """Register a UC-04 subscriber for live RuntimeEventDelta updates."""
        self._subscribers.append(callback)

        def _unsubscribe() -> None:
            if callback in self._subscribers:
                self._subscribers.remove(callback)

        return _unsubscribe

    def ingest_event(self, event: Any) -> RuntimeEventDelta | None:
        """Apply an inbound event to state, notify subscribers, and schedule connector dispatch."""
        try:
            reduced = self._state_reducer.apply(event)
        except Exception as exc:
            logger.warning("Skipping malformed/unreducible event %r: %s", event, exc)
            return None

        event_name, timestamp = _extract_event_meta(event)
        delta = RuntimeEventDelta(
            event_name=event_name,
            timestamp=timestamp,
            raw_event=event,
            state=reduced,
        )
        for sub in list(self._subscribers):
            sub(delta)

        if self._connector_dispatch is not None:
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = None
            if loop is not None:
                task = loop.create_task(self._connector_dispatch.dispatch(event, reduced))
                self._dispatch_tasks.add(task)
                task.add_done_callback(self._dispatch_tasks.discard)

        return delta

    async def ingest_event_async(self, event: Any) -> RuntimeEventDelta | None:
        """Apply an inbound event and await connector dispatch deterministically."""
        try:
            reduced = self._state_reducer.apply(event)
        except Exception as exc:
            logger.warning("Skipping malformed/unreducible event %r: %s", event, exc)
            return None

        event_name, timestamp = _extract_event_meta(event)
        delta = RuntimeEventDelta(
            event_name=event_name,
            timestamp=timestamp,
            raw_event=event,
            state=reduced,
        )
        for sub in list(self._subscribers):
            sub(delta)

        if self._connector_dispatch is not None:
            await self._connector_dispatch.dispatch(event, reduced)
        return delta

    async def start(self) -> None:
        """Start or attach to telemetry source and optional event stream."""
        source = self._require_source()
        self._state = RuntimeLifecycleState.STARTING
        try:
            await source.start()
            if self._event_stream is not None:
                def _on_event(event: Any) -> None:
                    self.ingest_event(event)

                self._stream_unsub = self._event_stream.subscribe(_on_event)
                await self._event_stream.start()
        except BaseException:
            self._state = RuntimeLifecycleState.DEGRADED
            raise
        self._state = RuntimeLifecycleState.RUNNING

    async def stop(self) -> None:
        """Stop event stream, drain pending dispatch tasks, and stop telemetry source."""
        self._state = RuntimeLifecycleState.STOPPING
        try:
            if self._stream_unsub is not None:
                self._stream_unsub()
                self._stream_unsub = None
            if self._event_stream is not None:
                await self._event_stream.stop()
            if self._dispatch_tasks:
                await asyncio.gather(*list(self._dispatch_tasks), return_exceptions=True)
            if self._telemetry_source is not None:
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

    def get_connector_statuses(self) -> list[ConnectorDeliveryStatus]:
        """Return current connector delivery counts and errors (UC-05)."""
        if self._connector_dispatch is None:
            return []
        return self._connector_dispatch.get_statuses()

    def set_connector_enabled(self, provider: str, endpoint: str, enabled: bool) -> None:
        """Toggle a connector target on or off (UC-05)."""
        if self._connector_dispatch is None:
            raise TelemetryRuntimeError("No ConnectorDispatchPort configured.")
        self._connector_dispatch.set_target_enabled(provider, endpoint, enabled)
