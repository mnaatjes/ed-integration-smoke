"""Shared async HTTP client for ed-telemetry health, status, and control."""

from __future__ import annotations

import asyncio
import time
from typing import Any, Literal

import httpx

from ed_runtime.core.ports.telemetry_source import (
    SidecarStartupError,
    TelemetryAuthError,
    TelemetryControlError,
    TelemetryStatusSnapshot,
    WatcherControlResult,
)


def _unwrap_payload(body: Any) -> dict[str, Any]:
    """Extract inner data dictionary from ed-telemetry response envelopes."""
    if isinstance(body, dict):
        inner = body.get("data")
        if isinstance(inner, dict):
            return inner
        return body
    return {}


class TelemetryHttpClient:
    """Async HTTP helper shared by local sidecar and remote telemetry adapters."""

    def __init__(
        self,
        base_url: str,
        *,
        api_key: str | None = None,
        timeout_s: float = 2.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        headers: dict[str, str] = {}
        if api_key:
            headers["X-API-Key"] = api_key
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            headers=headers,
            timeout=timeout_s,
            transport=transport,
        )

    @property
    def base_url(self) -> str:
        """Return normalized telemetry base URL."""
        return self._base_url

    async def aclose(self) -> None:
        """Close the underlying httpx async client."""
        await self._client.aclose()

    async def _probe_health(self) -> tuple[bool, str | None]:
        """Probe /api/v1/system/health and return (healthy, failure_reason)."""
        try:
            response = await self._client.get("/api/v1/system/health")
        except httpx.HTTPError as exc:
            return False, f"{type(exc).__name__}: {exc}"

        if response.status_code in (401, 403):
            raise TelemetryAuthError(
                f"Telemetry authentication rejected ({response.status_code}) at {self._base_url}"
            )
        if response.is_success:
            return True, None
        return False, f"HTTP {response.status_code}"

    async def check_health(self) -> bool:
        """Return True when /api/v1/system/health responds 2xx."""
        healthy, _ = await self._probe_health()
        return healthy

    async def wait_until_healthy(
        self,
        *,
        timeout_s: float,
        poll_interval_s: float = 0.2,
    ) -> None:
        """Poll /api/v1/system/health until ready or raise SidecarStartupError."""
        deadline = time.monotonic() + timeout_s
        last_reason: str | None = None
        while True:
            healthy, reason = await self._probe_health()
            if healthy:
                return
            last_reason = reason
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                detail = f" ({last_reason})" if last_reason else ""
                raise SidecarStartupError(
                    f"Telemetry endpoint {self._base_url} did not become healthy "
                    f"within {timeout_s:.1f}s{detail}"
                )
            await asyncio.sleep(min(poll_interval_s, remaining))

    async def _get_optional_json(self, path: str) -> tuple[bool, dict[str, Any], str | None]:
        try:
            response = await self._client.get(path)
        except httpx.HTTPError as exc:
            return False, {}, str(exc)

        if response.status_code in (401, 403):
            raise TelemetryAuthError(
                f"Telemetry authentication rejected ({response.status_code}) at {self._base_url}"
            )
        if not response.is_success:
            return False, {}, f"HTTP {response.status_code} from {path}"
        return True, _unwrap_payload(response.json()), None

    async def get_status(self) -> TelemetryStatusSnapshot:
        """Query health, watcher, and game-process endpoints into a normalized snapshot."""
        ok, health_data, err = await self._get_optional_json("/api/v1/system/health")
        if not ok:
            return TelemetryStatusSnapshot(
                endpoint_url=self._base_url,
                reachable=False,
                health_status="unreachable",
                error=err,
            )

        _, watcher_data, _ = await self._get_optional_json("/api/v1/system/watcher")
        _, game_data, _ = await self._get_optional_json("/api/v1/system/game-process")

        health_status = str(health_data.get("status", "ok"))
        watcher_active_raw = watcher_data.get(
            "is_active",
            watcher_data.get("active", watcher_data.get("running")),
        )
        watcher_active = bool(watcher_active_raw) if watcher_active_raw is not None else None
        journal_dir_raw = watcher_data.get(
            "monitored_directory",
            watcher_data.get("journal_dir", watcher_data.get("watch_dir")),
        )
        journal_dir = str(journal_dir_raw) if journal_dir_raw is not None else None
        game_running_raw = game_data.get("running", game_data.get("is_running"))
        game_running = bool(game_running_raw) if game_running_raw is not None else None

        return TelemetryStatusSnapshot(
            endpoint_url=self._base_url,
            reachable=True,
            health_status=health_status,
            watcher_active=watcher_active,
            journal_dir=journal_dir,
            game_running=game_running,
        )

    async def control_watcher(self, action: Literal["start", "stop"]) -> WatcherControlResult:
        """Send start/stop action to /api/v1/system/control."""
        try:
            response = await self._client.post("/api/v1/system/control", json={"action": action})
        except httpx.HTTPError as exc:
            raise TelemetryControlError(
                f"Failed to send watcher '{action}' to {self._base_url}: {exc}"
            ) from exc

        if response.status_code in (401, 403):
            raise TelemetryAuthError(
                f"Telemetry authentication rejected ({response.status_code}) on control '{action}'"
            )
        if not response.is_success:
            raise TelemetryControlError(
                f"Telemetry control '{action}' failed with HTTP {response.status_code}"
            )

        payload = _unwrap_payload(response.json())
        result = str(payload.get("result", action))
        return WatcherControlResult(
            action=action,
            result=result,
            endpoint_url=self._base_url,
        )

    async def fetch_recent_events(self, *, limit: int = 200) -> list[dict[str, Any]]:
        """Fetch recent journal event dicts from /api/v1/journal/events or /api/v1/state."""
        import json as _json

        events: list[dict[str, Any]] = []
        ok, data, _ = await self._get_optional_json(
            f"/api/v1/journal/events?limit={limit}&order=desc"
        )
        raw_records = (
            data.get("data", data.get("events", data.get("records", []))) if ok else []
        )
        if isinstance(raw_records, list):
            for rec in reversed(raw_records):
                if isinstance(rec, dict):
                    raw = rec.get("payload_json")
                    if isinstance(raw, str):
                        try:
                            parsed = _json.loads(raw)
                            if isinstance(parsed, dict):
                                events.append(parsed)
                        except _json.JSONDecodeError:
                            continue
                    elif "event" in rec:
                        events.append(rec)

        if events:
            return events

        ok_state, state_data, _ = await self._get_optional_json("/api/v1/state")
        if ok_state:
            latest = state_data.get("latest_journal_event")
            if isinstance(latest, dict) and isinstance(latest.get("payload_json"), str):
                try:
                    parsed = _json.loads(latest["payload_json"])
                    if isinstance(parsed, dict):
                        events.append(parsed)
                except _json.JSONDecodeError:
                    pass
        return events
