"""CLI compliance and behavior tests for ed-runtime (RFC 0031)."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from ed_runtime.adapters.driven import RemoteTelemetryAdapter, TelemetryHttpClient
from ed_runtime.adapters.driving import cli
from ed_runtime.bootstrap import RuntimeContext, build_runtime_context
from ed_runtime.core.ports import RuntimeConfig, TelemetryAuthError


def _patch_runtime_context(
    monkeypatch: pytest.MonkeyPatch,
    handler: Any,
) -> None:
    def _fake_builder(
        *,
        telemetry_url: str | None,
        host: str,
        port: int,
        api_key: str | None,
        journal_dir: Any,
        timeout: float,
        dry_run: bool = True,
        connectors: list[str] | None = None,
        enable_event_stream: bool = False,
    ) -> RuntimeContext:
        del journal_dir, dry_run, connectors, enable_event_stream
        target = telemetry_url or f"http://{host}:{port}"
        cfg = RuntimeConfig(
            telemetry_url=target,
            sidecar_host=host,
            sidecar_port=port,
            api_key=api_key,
            startup_timeout_s=timeout,
        )
        http = TelemetryHttpClient(
            target,
            api_key=api_key,
            transport=httpx.MockTransport(handler),
        )
        return build_runtime_context(
            cfg,
            telemetry_source=RemoteTelemetryAdapter(cfg, http_client=http),
        )

    monkeypatch.setattr(cli, "_build_context_from_flags", _fake_builder)


def test_cli_bare_invocation_exits_zero_with_examples(capsys: pytest.CaptureFixture[str]) -> None:
    """CLI-01: Bare invocation prints orientation + examples and exits 0."""
    code = cli.main([])
    captured = capsys.readouterr()
    assert code == 0
    assert "Examples:" in captured.out
    assert "ed-runtime run" in captured.out


def test_cli_version_flag(capsys: pytest.CaptureFixture[str]) -> None:
    """CLI-03: -V prints SSoT version and exits 0."""
    code = cli.main(["-V"])
    captured = capsys.readouterr()
    assert code == 0
    assert captured.out.strip() == "ed-runtime 0.1.0"


def test_cli_help_subcommand(capsys: pytest.CaptureFixture[str]) -> None:
    """CLI-02: help and help status print formatted help and exit 0."""
    assert cli.main(["help"]) == 0
    assert "Examples:" in capsys.readouterr().out
    assert cli.main(["help", "status"]) == 0
    assert "--telemetry-url" in capsys.readouterr().out


def test_cli_status_json_and_plain(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """CLI-04/CLI-06: status --json and --plain emit deterministic machine-readable output."""

    def _handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/system/health":
            return httpx.Response(200, json={"data": {"status": "healthy"}})
        if request.url.path == "/api/v1/system/watcher":
            return httpx.Response(200, json={"data": {"active": True, "journal_dir": "/journals"}})
        if request.url.path == "/api/v1/system/game-process":
            return httpx.Response(200, json={"data": {"running": False}})
        return httpx.Response(404)

    _patch_runtime_context(monkeypatch, _handler)
    assert cli.main(["--json", "status", "--telemetry-url", "http://michael-desktop:8080"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["reachable"] is True
    assert payload["watcher_active"] is True
    assert payload["journal_dir"] == "/journals"

    assert cli.main(["--plain", "status", "--telemetry-url", "http://michael-desktop:8080"]) == 0
    plain_out = capsys.readouterr().out
    assert "reachable=true" in plain_out
    assert "journal_dir=/journals" in plain_out


def test_cli_watch_start_json(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """CLI-08: watch start --json returns structured result."""

    def _handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/system/control"
        return httpx.Response(200, json={"data": {"action": "start", "result": "started"}})

    _patch_runtime_context(monkeypatch, _handler)
    code = cli.main(["--json", "watch", "start", "--telemetry-url", "http://michael-desktop:8080"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["action"] == "start"
    assert payload["result"] == "started"


def test_cli_operational_error_rewriting(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """CLI-09: Operational errors print concise [ERR] + Remediation to stderr and exit 1."""

    def _raise(**kwargs: Any) -> RuntimeContext:
        del kwargs
        raise TelemetryAuthError("Telemetry authentication rejected (401)")

    monkeypatch.setattr(cli, "_build_context_from_flags", _raise)
    code = cli.main(["--no-color", "status"])
    captured = capsys.readouterr()
    assert code == 1
    assert "[ERR]" in captured.err
    assert "Remediation:" in captured.err
    assert "Traceback" not in captured.err


def test_cli_help_preserves_multiline_epilog(capsys: pytest.CaptureFixture[str]) -> None:
    """CLI-02: Examples block preserves line breaks in --help / help output."""
    assert cli.main(["help"]) == 0
    out = capsys.readouterr().out
    assert "Examples:\n    ed-runtime run\n" in out


def test_cli_state_hydrates_from_journal_events(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """UC-04: One-shot state command hydrates from /api/v1/journal/events."""
    load_game = json.dumps(
        {
            "timestamp": "2026-12-28T02:40:00Z",
            "event": "LoadGame",
            "Commander": "Tester",
            "Ship": "Krait_MkII",
            "ShipName": "Artemis",
        }
    )

    def _handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/v1/journal/events":
            return httpx.Response(200, json={"data": [{"payload_json": load_game}]})
        return httpx.Response(404)

    _patch_runtime_context(monkeypatch, _handler)
    code = cli.main(["--json", "state", "--telemetry-url", "http://michael-desktop:8080"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ship"]["ship_type"] == "Krait_MkII"
    assert "location" in payload
    assert "exploration" in payload
