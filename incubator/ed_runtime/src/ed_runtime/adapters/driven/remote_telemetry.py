"""Remote ed-telemetry attachment adapter (UC-02 & UC-03)."""

from __future__ import annotations

from typing import Literal

from ed_runtime.adapters.driven.telemetry_http import TelemetryHttpClient
from ed_runtime.core.ports.telemetry_source import (
    RuntimeConfig,
    TelemetryStatusSnapshot,
    WatcherControlResult,
)


class RemoteTelemetryAdapter:
    """Connects to an externally managed remote ed-telemetry instance."""

    def __init__(
        self,
        config: RuntimeConfig,
        *,
        http_client: TelemetryHttpClient | None = None,
        poll_interval_s: float = 0.2,
    ) -> None:
        if not config.telemetry_url:
            raise ValueError("RemoteTelemetryAdapter requires RuntimeConfig.telemetry_url")
        self._config = config
        self._endpoint_url = config.telemetry_url.rstrip("/")
        self._http = http_client or TelemetryHttpClient(
            self._endpoint_url,
            api_key=config.api_key,
        )
        self._poll_interval_s = poll_interval_s

    @property
    def endpoint_url(self) -> str:
        """Return remote telemetry base HTTP URL."""
        return self._endpoint_url

    async def start(self) -> None:
        """Verify remote endpoint health and credentials without spawning locally."""
        await self._http.wait_until_healthy(
            timeout_s=self._config.startup_timeout_s,
            poll_interval_s=self._poll_interval_s,
        )

    async def stop(self) -> None:
        """Close HTTP client without terminating the remote ed-telemetry server."""
        await self._http.aclose()

    async def is_healthy(self) -> bool:
        """Return True when the remote endpoint responds healthy."""
        return await self._http.check_health()

    async def get_status(self) -> TelemetryStatusSnapshot:
        """Query remote health, watcher, and game-process status."""
        return await self._http.get_status()

    async def control_watcher(self, action: Literal["start", "stop"]) -> WatcherControlResult:
        """Start or stop journal watching on the remote ed-telemetry server."""
        return await self._http.control_watcher(action)
