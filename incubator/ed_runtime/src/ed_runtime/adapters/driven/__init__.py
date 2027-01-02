"""Driven adapters (sidecar supervisor, remote SSE, pipeline, connector) for ed-runtime."""

from ed_runtime.adapters.driven.connector_router import ConnectorRouterAdapter
from ed_runtime.adapters.driven.event_pipeline import EventClientStreamAdapter, StateReducer
from ed_runtime.adapters.driven.managed_sidecar import ManagedSidecarAdapter
from ed_runtime.adapters.driven.remote_telemetry import RemoteTelemetryAdapter
from ed_runtime.adapters.driven.telemetry_http import TelemetryHttpClient

__all__ = [
    "ConnectorRouterAdapter",
    "EventClientStreamAdapter",
    "ManagedSidecarAdapter",
    "RemoteTelemetryAdapter",
    "StateReducer",
    "TelemetryHttpClient",
]
