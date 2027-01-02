"""Port contracts for telemetry ingestion and outbound connector dispatch."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol


class RuntimeLifecycleState(StrEnum):
    """Lifecycle states for the ed-runtime orchestrator."""

    IDLE = "idle"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    STOPPED = "stopped"
    DEGRADED = "degraded"


@dataclass(frozen=True, slots=True)
class RuntimeConfig:
    """Configuration for ed-runtime composition and sidecar attachment."""

    telemetry_url: str | None = None
    sidecar_host: str = "127.0.0.1"
    sidecar_port: int = 8080
    api_key: str | None = None
    journal_dir: Path | None = None
    startup_timeout_s: float = 10.0


class TelemetrySourcePort(Protocol):
    """Driven port abstracting local sidecar, remote SSE, or replay telemetry sources."""

    async def start(self) -> None:
        """Prepare or attach to the underlying telemetry source."""
        ...

    async def stop(self) -> None:
        """Detach from or terminate the underlying telemetry source cleanly."""
        ...

    async def is_healthy(self) -> bool:
        """Return True when the telemetry source is ready to stream events."""
        ...


class ConnectorDispatchPort(Protocol):
    """Driven port abstracting outbound connector delivery or dry-run recording."""

    async def dispatch(self, payload: dict[str, Any]) -> None:
        """Deliver a translated event payload to configured destinations."""
        ...
