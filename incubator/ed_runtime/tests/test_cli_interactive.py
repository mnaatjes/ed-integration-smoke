"""Layer 3: Interactive pexpect human-session simulation tests (RFC 0043)."""

from __future__ import annotations

import json
import os
import sys
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pexpect

INCUBATOR_SRC = str(Path(__file__).resolve().parents[1] / "src")


class _HealthStubHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/api/v1/system/health":
            payload = json.dumps({"data": {"status": "ok"}}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        self.send_response(404)
        self.end_headers()

    def log_message(self, format: str, *args: object) -> None:
        del format, args


@contextmanager
def _ephemeral_health_server() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _HealthStubHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()


def test_pexpect_interactive_run_and_sigint_shutdown() -> None:
    """Spawn ed-runtime run in a PTY, wait for Connected banner, send Ctrl+C, verify exit 0."""
    with _ephemeral_health_server() as base_url:
        env = dict(os.environ)
        env["PYTHONPATH"] = INCUBATOR_SRC
        env["NO_COLOR"] = "1"
        child = pexpect.spawn(
            sys.executable,
            [
                "-m",
                "ed_runtime.adapters.driving.cli",
                "--no-color",
                "run",
                "--telemetry-url",
                base_url,
            ],
            env=env,
            encoding="utf-8",
            timeout=10,
        )
        try:
            child.expect(r"\[OK\] Connected ed-runtime to ")
            child.sendintr()
            child.expect(r"\[OK\] Stopped ed-runtime cleanly\.")
            child.expect(pexpect.EOF)
            child.close()
        finally:
            if child.isalive():
                child.terminate(force=True)

        assert child.exitstatus in (0, 130)
