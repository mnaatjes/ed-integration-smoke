"""Layer 1: Combinatorial CliRunner matrix tests for ed-runtime (RFC 0043)."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from ed_runtime.adapters.driven import RemoteTelemetryAdapter, TelemetryHttpClient
from ed_runtime.adapters.driving import cli
from ed_runtime.bootstrap import RuntimeContext, build_runtime_context
from ed_runtime.core.ports import RuntimeConfig
from typer.testing import CliRunner

runner = CliRunner()


def _healthy_handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path == "/api/v1/system/health":
        return httpx.Response(200, json={"data": {"status": "healthy"}})
    if path == "/api/v1/system/watcher":
        return httpx.Response(200, json={"data": {"active": True, "journal_dir": "/journals"}})
    if path == "/api/v1/system/game-process":
        return httpx.Response(200, json={"data": {"running": True}})
    if path == "/api/v1/system/control" and request.method == "POST":
        body = json.loads(request.content.decode("utf-8"))
        return httpx.Response(
            200,
            json={"data": {"action": body["action"], "result": f"{body['action']}ed"}},
        )
    return httpx.Response(404)


def _patch_http(monkeypatch: pytest.MonkeyPatch, handler: Any) -> None:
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


@pytest.mark.parametrize("mode_flag", [[], ["--plain"], ["--json"], ["-q"]])
@pytest.mark.parametrize(
    "subcommand",
    [
        [],
        ["help"],
        ["help", "status"],
        ["status", "--telemetry-url", "http://michael-desktop:8080"],
        ["watch", "start", "--telemetry-url", "http://michael-desktop:8080"],
        ["watch", "stop", "--telemetry-url", "http://michael-desktop:8080"],
        ["state", "--telemetry-url", "http://michael-desktop:8080"],
        ["connectors"],
    ],
)
def test_cli_matrix_all_modes_and_commands(
    monkeypatch: pytest.MonkeyPatch,
    mode_flag: list[str],
    subcommand: list[str],
) -> None:
    """Every command x output mode exits 0, stays ASCII-clean, and honors --json."""
    _patch_http(monkeypatch, _healthy_handler)
    args = [*mode_flag, *subcommand]
    result = runner.invoke(cli.app, args, env={"NO_COLOR": "1"})
    assert result.exit_code == 0, result.output
    assert result.output.isascii()

    if mode_flag == ["--json"] and subcommand and subcommand[0] != "help":
        payload = json.loads(result.output.strip())
        assert isinstance(payload, dict)


@pytest.mark.parametrize(
    ("flags", "expected_mode"),
    [
        (["--json", "--plain", "-q"], "json"),
        (["--plain", "-q"], "plain"),
        (["-q"], "quiet"),
        ([], "rich"),
    ],
)
def test_cli_output_mode_precedence(
    monkeypatch: pytest.MonkeyPatch,
    flags: list[str],
    expected_mode: str,
) -> None:
    """CLI-04: Output mode precedence is strictly --json > --plain > --quiet > rich."""
    _patch_http(monkeypatch, _healthy_handler)
    result = runner.invoke(
        cli.app,
        [*flags, "status", "--telemetry-url", "http://michael-desktop:8080"],
    )
    assert result.exit_code == 0
    if expected_mode == "json":
        assert json.loads(result.output)["reachable"] is True
    elif expected_mode == "plain":
        assert "reachable=true" in result.output
    elif expected_mode == "quiet":
        assert result.output == ""
    else:
        assert "[OK]" in result.output


@pytest.mark.parametrize("bad_args", [["--unknown-flag"], ["watch", "invalid-action"]])
def test_cli_invalid_usage_returns_exit_two(bad_args: list[str]) -> None:
    """CLI-09: Invalid CLI arguments return exit code 2."""
    result = runner.invoke(cli.app, bad_args)
    assert result.exit_code == 2
