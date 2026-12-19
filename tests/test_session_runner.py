"""Unit & integration tests for preflight, registry, CLI subcommands, and ForegroundSupervisor."""

from __future__ import annotations

import asyncio
import io
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest

from ed_smoke_harness.cli import main as cli_main
from ed_smoke_harness.preflight import resolve_expected_telemetry_version, run_preflight
from ed_smoke_harness.registry import (
    RegistryValidationError,
    WorkerSpec,
    load_registry,
    select_workers,
)
from ed_smoke_harness.store import DiagnosticsStore
from ed_smoke_harness.supervisor import ForegroundSupervisor


def _start_mock_health_server(payload: dict[str, Any], status: int = 200) -> tuple[HTTPServer, str]:
    body = json.dumps(payload).encode("utf-8")

    class _Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            return

    server = HTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{port}"


def test_resolve_expected_telemetry_version_from_repo_pyproject() -> None:
    ver = resolve_expected_telemetry_version(Path("pyproject.toml"))
    assert ver
    assert len(ver.split(".")) >= 3


def test_preflight_passes_on_matching_healthy_target() -> None:
    server, base_url = _start_mock_health_server(
        {
            "status": "ok",
            "service": "ed-telemetry",
            "version": "1.1.0",
            "db": {"ok": True},
            "journal_dir": {"configured": True},
        }
    )
    try:
        result = run_preflight(base_url=base_url, expected_version="1.1.0")
        assert result.ok is True
        assert result.observed_version == "1.1.0"
        assert result.db_ok is True
        assert result.journal_dir_configured is True
        assert result.errors == ()
    finally:
        server.shutdown()


def test_preflight_fails_fast_on_version_mismatch_and_unhealthy_db() -> None:
    server, base_url = _start_mock_health_server(
        {
            "status": "ok",
            "service": "ed-telemetry",
            "version": "1.0.8",
            "db": {"ok": False},
            "journal_dir": {"configured": True},
        }
    )
    try:
        result = run_preflight(base_url=base_url, expected_version="1.1.0")
        assert result.ok is False
        assert result.observed_version == "1.0.8"
        assert any("Version mismatch" in e for e in result.errors)
        assert any("db.ok" in e for e in result.errors)
    finally:
        server.shutdown()


def test_preflight_fails_fast_on_unreachable_host() -> None:
    result = run_preflight(base_url="http://127.0.0.1:1", expected_version="1.1.0", timeout_s=0.5)
    assert result.ok is False
    assert result.observed_version is None
    assert len(result.errors) == 1


def test_registry_rejects_illegal_module_and_unknown_placeholder(tmp_path: Path) -> None:
    bad_module = tmp_path / "bad_mod.toml"
    bad_module.write_text(
        """
[[workers]]
name = "evil"
module = "scripts.tail_events"
args = []
""",
        encoding="utf-8",
    )
    with pytest.raises(RegistryValidationError, match="must start with"):
        load_registry(bad_module)

    bad_placeholder = tmp_path / "bad_ph.toml"
    bad_placeholder.write_text(
        """
[[workers]]
name = "ok_name"
module = "ed_smoke_harness.workers.test_worker"
args = ["--secret", "{forbidden_var}"]
""",
        encoding="utf-8",
    )
    with pytest.raises(RegistryValidationError, match="disallowed placeholder"):
        load_registry(bad_placeholder)


def test_supervisor_runs_test_worker_and_shuts_down_cleanly(tmp_path: Path) -> None:
    db_path = tmp_path / "db" / "diagnostics.db"
    log_dir = tmp_path / "logs"
    spec = WorkerSpec(
        name="test_worker",
        module="ed_smoke_harness.workers.test_worker",
        enabled=True,
        profiles=("default",),
        args=(
            "--base-url",
            "{base_url}",
            "--db-path",
            "{db_dir}/diagnostics.db",
            "--telemetry-version",
            "1.1.0",
            "--interval",
            "0.1",
            "--emit-test-anomaly",
        ),
        restart_on_failure=False,
    )

    async def _run() -> None:
        stop_event = asyncio.Event()
        buf = io.StringIO()
        supervisor = ForegroundSupervisor(
            workers=(spec,),
            context={
                "base_url": "http://127.0.0.1:8080",
                "api_key": "",
                "log_dir": str(log_dir),
                "db_dir": str(tmp_path / "db"),
            },
            log_dir=log_dir,
            db_dir=tmp_path / "db",
            mirror_logs=True,
            grace_timeout_s=5.0,
            output_stream=buf,
        )

        async def _stop_soon() -> None:
            await asyncio.sleep(0.6)
            stop_event.set()

        stopper = asyncio.create_task(_stop_soon())
        summaries = await supervisor.run(shutdown_event=stop_event)
        await stopper

        assert len(summaries) == 1
        assert summaries[0].exit_code == 0
        assert summaries[0].log_path.exists()
        assert "INFO [test_worker] started" in buf.getvalue()

    asyncio.run(_run())

    with DiagnosticsStore(db_path) as store:
        summary = store.get_summary()
        assert summary["total_sessions"] == 1
        assert summary["total_event_counts"] >= 1
        assert summary["total_anomalies"] == 1
        assert summary["latest_telemetry_version"] == "1.1.0"


def test_cli_list_check_and_db_subcommands(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # 1. list
    assert cli_main(["list", "--registry", "smoke_registry.toml"]) == 0
    out_list = capsys.readouterr().out
    assert "test_worker" in out_list

    # 2. check against mock healthy server
    expected_ver = resolve_expected_telemetry_version(Path("pyproject.toml"))
    server, base_url = _start_mock_health_server(
        {
            "status": "ok",
            "service": "ed-telemetry",
            "version": expected_ver,
            "db": {"ok": True},
            "journal_dir": {"configured": True},
        }
    )
    try:
        assert cli_main(["check", "--base-url", base_url, "--json"]) == 0
        out_check = json.loads(capsys.readouterr().out)
        assert out_check["ok"] is True
        assert out_check["observed_version"] == expected_ver
    finally:
        server.shutdown()

    # 3. db status & anomalies on empty temp DB
    db_file = tmp_path / "diagnostics.db"
    assert cli_main(["db", "status", "--db-path", str(db_file), "--json"]) == 0
    out_db = json.loads(capsys.readouterr().out)
    assert out_db["total_sessions"] == 0

    # 4. select_workers verification
    reg = load_registry(Path("smoke_registry.toml"))
    selected = select_workers(reg, profile="default")
    assert {w.name for w in selected} == {
        "raw_corpus_harvester",
        "event_client_harvester",
        "game_state_worker",
        "reducer_audit_worker",
        "exobio_bayesian_worker",
    }
    assert [w.name for w in select_workers(reg, only=("test_worker",))] == ["test_worker"]
