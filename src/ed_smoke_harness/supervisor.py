"""Async foreground process supervisor managing headless workers with clean signal teardown."""

from __future__ import annotations

import asyncio
import contextlib
import signal
import sys
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TextIO

from rich.console import Console
from rich.text import Text

from ed_smoke_harness.console import format_logfmt_line
from ed_smoke_harness.registry import WorkerSpec, build_worker_command


@dataclass(frozen=True, slots=True)
class WorkerRunSummary:
    """Execution summary for a supervised worker upon session completion."""

    name: str
    module: str
    exit_code: int | None
    restarts: int
    duration_s: float
    log_path: Path


class ForegroundSupervisor:
    """Supervises registered headless workers in the foreground with unified signal teardown."""

    def __init__(
        self,
        workers: tuple[WorkerSpec, ...],
        context: dict[str, str],
        log_dir: Path,
        db_dir: Path,
        *,
        mirror_logs: bool = True,
        grace_timeout_s: float = 5.0,
        max_restarts: int = 3,
        output_stream: TextIO | None = None,
        monitor: object | None = None,
    ) -> None:
        self._workers = workers
        self._context = context
        self._log_dir = log_dir
        self._db_dir = db_dir
        self._mirror_logs = mirror_logs
        self._grace_timeout_s = grace_timeout_s
        self._max_restarts = max_restarts
        self._console = Console(file=output_stream or sys.stdout, highlight=False, soft_wrap=True)
        self._monitor = monitor

    def _emit_supervisor(self, message: str, *, style: str = "dim") -> None:
        line = Text()
        line.append("[supervisor] ", style="bold blue")
        line.append(message, style=style)
        self._console.print(line)

    async def run(
        self,
        shutdown_event: asyncio.Event | None = None,
    ) -> tuple[WorkerRunSummary, ...]:
        """Spawn all workers, stream logs, and tear down cleanly on SIGINT/SIGTERM."""
        self._log_dir.mkdir(parents=True, exist_ok=True)
        self._db_dir.mkdir(parents=True, exist_ok=True)

        stop_event = shutdown_event or asyncio.Event()
        loop = asyncio.get_running_loop()
        installed_signals: list[signal.Signals] = []

        def _trigger_shutdown() -> None:
            if not stop_event.is_set():
                self._emit_supervisor("Shutdown signal received; terminating workers...")
                stop_event.set()

        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, _trigger_shutdown)
                installed_signals.append(sig)
            except (NotImplementedError, RuntimeError):
                pass

        if self._monitor is not None and hasattr(self._monitor, "start"):
            self._monitor.start()
        try:
            tasks = [
                asyncio.create_task(self._supervise_worker(spec, stop_event))
                for spec in self._workers
            ]
            results = await asyncio.gather(*tasks)
            if self._monitor is not None and hasattr(self._monitor, "record_worker_exit"):
                for r in results:
                    self._monitor.record_worker_exit(r.name, r.exit_code, r.duration_s)
            return tuple(results)
        finally:
            if self._monitor is not None and hasattr(self._monitor, "stop"):
                self._monitor.stop()
            for sig in installed_signals:
                with contextlib.suppress(NotImplementedError, RuntimeError):
                    loop.remove_signal_handler(sig)

    async def _supervise_worker(
        self,
        spec: WorkerSpec,
        stop_event: asyncio.Event,
    ) -> WorkerRunSummary:
        ts_slug = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
        log_path = self._log_dir / f"{spec.name}_{ts_slug}.log"
        cmd = build_worker_command(spec, self._context)
        started = time.monotonic()
        restarts = 0
        last_exit: int | None = None

        with log_path.open("a", encoding="utf-8", buffering=1) as log_fh:
            while True:
                proc = await asyncio.create_subprocess_exec(
                    *cmd,
                    stdin=asyncio.subprocess.DEVNULL,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.STDOUT,
                    start_new_session=True,
                )
                stream_task = asyncio.create_task(
                    self._pump_output(spec.name, proc.stdout, log_fh)
                )
                wait_proc = asyncio.create_task(proc.wait())
                wait_stop = asyncio.create_task(stop_event.wait())

                done, _ = await asyncio.wait(
                    {wait_proc, wait_stop},
                    return_when=asyncio.FIRST_COMPLETED,
                )

                if wait_stop in done and proc.returncode is None:
                    proc.terminate()
                    try:
                        await asyncio.wait_for(wait_proc, timeout=self._grace_timeout_s)
                    except TimeoutError:
                        self._emit_supervisor(
                            f"Worker {spec.name!r} exceeded "
                            f"{self._grace_timeout_s:.1f}s grace window; sending SIGKILL.",
                            style="bold red",
                        )
                        proc.kill()
                        await wait_proc

                wait_stop.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await wait_stop

                await stream_task
                last_exit = proc.returncode

                if stop_event.is_set():
                    break

                if spec.restart_on_failure and last_exit != 0 and restarts < self._max_restarts:
                    restarts += 1
                    backoff = float(min(2 ** (restarts - 1), 4))
                    self._emit_supervisor(
                        f"Worker {spec.name!r} exited ({last_exit}); "
                        f"restarting ({restarts}/{self._max_restarts}) in {backoff:.1f}s...",
                        style="yellow",
                    )
                    try:
                        await asyncio.wait_for(stop_event.wait(), timeout=backoff)
                        break
                    except TimeoutError:
                        continue
                break

        return WorkerRunSummary(
            name=spec.name,
            module=spec.module,
            exit_code=last_exit,
            restarts=restarts,
            duration_s=round(time.monotonic() - started, 3),
            log_path=log_path,
        )

    async def _pump_output(
        self,
        worker_name: str,
        stream: asyncio.StreamReader | None,
        log_fh: TextIO,
    ) -> None:
        if stream is None:
            return
        while True:
            raw_line = await stream.readline()
            if not raw_line:
                break
            text = raw_line.decode("utf-8", errors="replace").rstrip("\r\n")
            log_fh.write(f"{text}\n")
            if self._mirror_logs:
                self._console.print(format_logfmt_line(worker_name, text))
