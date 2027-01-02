"""Managed local ed-telemetry sidecar adapter (UC-01 & UC-03)."""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable
from typing import Any, Literal

from ed_runtime.adapters.driven.telemetry_http import TelemetryHttpClient
from ed_runtime.core.ports.telemetry_source import (
    RuntimeConfig,
    SidecarStartupError,
    TelemetryStatusSnapshot,
    WatcherControlResult,
)

ProcessFactory = Callable[[list[str]], subprocess.Popen[Any]]


def _default_process_factory(cmd: list[str]) -> subprocess.Popen[Any]:
    return subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )


class ManagedSidecarAdapter:
    """Spawns and supervises a local 127.0.0.1 ed-telemetry child process."""

    def __init__(
        self,
        config: RuntimeConfig,
        *,
        http_client: TelemetryHttpClient | None = None,
        process_factory: ProcessFactory | None = None,
        poll_interval_s: float = 0.2,
    ) -> None:
        self._config = config
        self._endpoint_url = f"http://{config.sidecar_host}:{config.sidecar_port}"
        self._http = http_client or TelemetryHttpClient(
            self._endpoint_url,
            api_key=config.api_key,
        )
        self._process_factory = process_factory or _default_process_factory
        self._poll_interval_s = poll_interval_s
        self._process: subprocess.Popen[Any] | None = None
        self._owns_process = False

    @property
    def endpoint_url(self) -> str:
        """Return local sidecar base HTTP URL."""
        return self._endpoint_url

    @property
    def owns_process(self) -> bool:
        """Return True when this adapter spawned the active sidecar process."""
        return self._owns_process

    def build_command(self) -> list[str]:
        """Build the CLI command used to launch the ed-telemetry sidecar."""
        cmd = [
            sys.executable,
            "-m",
            "ed_telemetry",
            "serve",
            "--host",
            self._config.sidecar_host,
            "--port",
            str(self._config.sidecar_port),
        ]
        if self._config.api_key:
            cmd.extend(["--api-key", self._config.api_key])
        if self._config.journal_dir is not None:
            cmd.extend(["--journal-dir", str(self._config.journal_dir)])
        return cmd

    async def start(self) -> None:
        """Attach to an existing healthy local sidecar or spawn a new one."""
        if await self._http.check_health():
            self._owns_process = False
            return

        self._process = self._process_factory(self.build_command())
        self._owns_process = True
        try:
            await self._http.wait_until_healthy(
                timeout_s=self._config.startup_timeout_s,
                poll_interval_s=self._poll_interval_s,
            )
        except BaseException as exc:
            stderr_msg = self._terminate_owned_process()
            if isinstance(exc, SidecarStartupError) and stderr_msg:
                raise SidecarStartupError(f"{exc}: {stderr_msg}") from exc
            raise

    def _terminate_owned_process(self) -> str:
        proc = self._process
        self._process = None
        owns = self._owns_process
        self._owns_process = False
        if proc is None or not owns:
            return ""

        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2.0)

        if proc.stderr is not None:
            try:
                return str(proc.stderr.read()).strip()
            except Exception:
                return ""
        return ""

    async def stop(self) -> None:
        """Terminate owned sidecar process (if any) and close HTTP client."""
        try:
            self._terminate_owned_process()
        finally:
            await self._http.aclose()

    async def is_healthy(self) -> bool:
        """Return True when the local sidecar responds healthy."""
        return await self._http.check_health()

    async def get_status(self) -> TelemetryStatusSnapshot:
        """Query local sidecar health, watcher, and game-process status."""
        return await self._http.get_status()

    async def control_watcher(self, action: Literal["start", "stop"]) -> WatcherControlResult:
        """Start or stop journal watching on the local sidecar."""
        return await self._http.control_watcher(action)
