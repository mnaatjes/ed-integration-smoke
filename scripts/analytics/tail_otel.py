"""Start and tail the local OpenTelemetry Collector with compact rich formatting."""

from __future__ import annotations

import re
import signal
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from rich.console import Console
from rich.panel import Panel

REPO_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = REPO_ROOT / ".local" / "otel-collector.yaml"

_NAME_RE = re.compile(r"^\s*-> Name:\s*(\S+)")
_SRC_RE = re.compile(r"^\s*-> source:\s*Str\(([^)]+)\)")
_VAL_RE = re.compile(r"^\s*Value:\s*([0-9eE.+\-]+)")


def main() -> int:
    console = Console(highlight=False)
    if not CONFIG_PATH.exists():
        console.print(f"[red]Missing {CONFIG_PATH}[/red]")
        return 1

    console.print(
        Panel(
            f"Config: {CONFIG_PATH}\nEndpoints: gRPC :4317 | HTTP :4318\nScope: ed_monitor",
            title="ed-monitor OTLP Collector Tailer",
            border_style="cyan",
        )
    )

    proc = subprocess.Popen(
        [
            "docker",
            "run",
            "--rm",
            "-p",
            "4317:4317",
            "-p",
            "4318:4318",
            "-v",
            f"{CONFIG_PATH}:/etc/otelcol/config.yaml:ro",
            "otel/opentelemetry-collector:latest",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )

    def _stop(_signum: int, _frame: object) -> None:
        proc.terminate()

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    cur_name: str | None = None
    cur_src: str | None = None

    assert proc.stdout is not None
    try:
        for line in proc.stdout:
            if m := _NAME_RE.match(line):
                cur_name = m.group(1)
                cur_src = None
            elif m := _SRC_RE.match(line):
                cur_src = m.group(1)
            elif m := _VAL_RE.match(line):
                val = m.group(1)
                ts = datetime.now(tz=UTC).strftime("%H:%M:%S")
                src = cur_src or "ed_monitor"
                name = cur_name or "metric"
                console.print(f"[dim]{ts}[/dim] [cyan][OTLP][/cyan] {src} {name}={val}")
    finally:
        proc.terminate()
        proc.wait()

    console.print("[dim]Stopped OTLP tailer cleanly.[/dim]")
    return 0


if __name__ == "__main__":
    sys.exit(main())
