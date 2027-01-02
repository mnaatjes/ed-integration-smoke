"""Layer 2: Real subprocess and PTY TTY-gating tests for ed-runtime (RFC 0043)."""

from __future__ import annotations

import os
import pty
import subprocess
import sys
from pathlib import Path

INCUBATOR_SRC = str(Path(__file__).resolve().parents[1] / "src")


def _run_cli(
    args: list[str],
    *,
    extra_env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = INCUBATOR_SRC
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        [sys.executable, "-m", "ed_runtime.adapters.driving.cli", *args],
        capture_output=True,
        text=True,
        env=env,
        timeout=10,
    )


def test_subprocess_exit_codes_zero_and_two() -> None:
    """Real OS process returns 0 on bare/-V and 2 on invalid arguments."""
    bare = _run_cli([])
    assert bare.returncode == 0
    assert "Examples:" in bare.stdout

    ver = _run_cli(["-V"])
    assert ver.returncode == 0
    assert ver.stdout.strip() == "ed-runtime 0.1.0"

    bad = _run_cli(["--no-such-option"])
    assert bad.returncode == 2
    assert "[ERR]" in bad.stderr


def test_subprocess_unreachable_status_returns_one() -> None:
    """Unreachable telemetry endpoint exits 1 with clean ASCII status."""
    res = _run_cli(
        ["--no-color", "status", "--telemetry-url", "http://127.0.0.1:1"],
    )
    assert res.returncode == 1
    assert "[ERR]" in res.stdout
    assert "Traceback" not in res.stderr


def test_subprocess_pipe_and_no_color_strip_ansi() -> None:
    """Piped stdout and NO_COLOR/TERM=dumb emit zero ANSI escape sequences."""
    piped = _run_cli([], extra_env={"NO_COLOR": "1", "TERM": "dumb"})
    assert piped.returncode == 0
    assert "\x1b[" not in piped.stdout


def test_pty_attached_invocation_renders_cleanly() -> None:
    """CLI executes cleanly when attached to a real pseudo-terminal (pty)."""
    master_fd, slave_fd = pty.openpty()
    env = dict(os.environ)
    env["PYTHONPATH"] = INCUBATOR_SRC
    try:
        proc = subprocess.Popen(
            [sys.executable, "-m", "ed_runtime.adapters.driving.cli", "--no-color"],
            stdin=slave_fd,
            stdout=slave_fd,
            stderr=slave_fd,
            env=env,
        )
    finally:
        os.close(slave_fd)

    chunks: list[bytes] = []
    try:
        while True:
            try:
                data = os.read(master_fd, 4096)
            except OSError:
                break
            if not data:
                break
            chunks.append(data)
    finally:
        os.close(master_fd)

    returncode = proc.wait(timeout=10)
    output = b"".join(chunks).decode("utf-8", errors="replace")
    assert returncode == 0
    assert "Examples:" in output
