"""Port contracts, DTOs, and domain exceptions for ed-runtime."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal, Protocol


class TelemetryRuntimeError(RuntimeError):
    """Base error for ed-runtime telemetry lifecycle and control failures."""


class SidecarStartupError(TelemetryRuntimeError):
    """Raised when the managed sidecar or remote endpoint fails readiness."""


class TelemetryAuthError(TelemetryRuntimeError):
    """Raised when ed-telemetry rejects credentials (401/403)."""


class TelemetryControlError(TelemetryRuntimeError):
    """Raised when a telemetry control command fails."""


class RuntimeLifecycleState(StrEnum):
    """Lifecycle states for the ed-runtime orchestrator."""

    IDLE = "idle"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    STOPPED = "stopped"
    DEGRADED = "degraded"


@dataclass(frozen=True, slots=True)
class ConnectorRoutingConfig:
    """Configuration for outbound translation and connector dispatch (UC-05)."""

    enabled_targets: tuple[tuple[str, str], ...] = (("eddn", "journal"),)
    dry_run: bool = True


@dataclass(frozen=True, slots=True)
class RuntimeConfig:
    """Configuration for ed-runtime composition and sidecar attachment."""

    telemetry_url: str | None = None
    sidecar_host: str = "127.0.0.1"
    sidecar_port: int = 8080
    api_key: str | None = None
    journal_dir: Path | None = None
    startup_timeout_s: float = 10.0
    routing: ConnectorRoutingConfig = field(default_factory=ConnectorRoutingConfig)


@dataclass(frozen=True, slots=True)
class TelemetryStatusSnapshot:
    """Normalized telemetry health, watcher, and game-process status."""

    endpoint_url: str
    reachable: bool
    health_status: str = "unknown"
    watcher_active: bool | None = None
    journal_dir: str | None = None
    game_running: bool | None = None
    error: str | None = None


@dataclass(frozen=True, slots=True)
class WatcherControlResult:
    """Result of a watcher start/stop control command."""

    action: Literal["start", "stop"]
    result: str
    endpoint_url: str


@dataclass(frozen=True, slots=True)
class RuntimeEventDelta:
    """Event + reduced Commander state snapshot delivered to UC-04 subscribers."""

    event_name: str
    timestamp: str
    raw_event: Any
    state: Any


@dataclass(frozen=True, slots=True)
class ConnectorDeliveryStatus:
    """Observable delivery counters and last error per connector target (UC-05)."""

    provider: str
    endpoint: str
    enabled: bool
    delivered_count: int = 0
    dry_run_count: int = 0
    filtered_count: int = 0
    failed_count: int = 0
    last_error: str | None = None


class TelemetrySourcePort(Protocol):
    """Driven port abstracting local sidecar, remote SSE, or replay telemetry sources."""

    @property
    def endpoint_url(self) -> str:
        """Return the base HTTP URL of the active telemetry endpoint."""
        ...

    async def start(self) -> None:
        """Prepare or attach to the underlying telemetry source."""
        ...

    async def stop(self) -> None:
        """Detach from or terminate the underlying telemetry source cleanly."""
        ...

    async def is_healthy(self) -> bool:
        """Return True when the telemetry source is ready to stream events."""
        ...

    async def get_status(self) -> TelemetryStatusSnapshot:
        """Return normalized health, watcher, and game-process status."""
        ...

    async def control_watcher(self, action: Literal["start", "stop"]) -> WatcherControlResult:
        """Start or stop telemetry journal watching."""
        ...


class EventStreamPort(Protocol):
    """Driven port abstracting live SSE or offline replay event streams (UC-04/UC-06)."""

    def subscribe(self, callback: Callable[[Any], None]) -> Callable[[], None]:
        """Register an inbound event callback and return an unsubscribe handle."""
        ...

    async def start(self) -> None:
        """Begin streaming inbound events."""
        ...

    async def stop(self) -> None:
        """Stop streaming inbound events cleanly."""
        ...


class ConnectorDispatchPort(Protocol):
    """Driven port abstracting outbound connector delivery or dry-run recording."""

    @property
    def recorded_payloads(self) -> list[dict[str, Any]]:
        """Return payloads captured in dry-run mode."""
        ...

    async def dispatch(self, event: Any, state: Any = None) -> None:
        """Translate and deliver an eligible event to enabled connector targets."""
        ...

    def get_statuses(self) -> list[ConnectorDeliveryStatus]:
        """Return per-target delivery status summaries."""
        ...

    def set_target_enabled(self, provider: str, endpoint: str, enabled: bool) -> None:
        """Enable or disable a connector target at runtime."""
        ...
