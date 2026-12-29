"""Unit tests for scripts/session.py (ADR 0038, SDD-015)."""

from __future__ import annotations

from pathlib import Path

import pytest
from rich.console import Console

from scripts.session import (
    SessionConfig,
    SessionPresenter,
    SessionStatus,
    build_capture_cmd,
    build_replay_cmd,
    load_bundle_profile,
    load_session_config,
    resolve_calculators,
)


def test_session_config_precedence(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    default_yaml = tmp_path / "session.yaml"
    local_yaml = tmp_path / "session.local.yaml"
    default_yaml.write_text(
        "telemetry:\n  url: 'http://default:8080'\notel:\n  enabled: true\n",
        encoding="utf-8",
    )
    local_yaml.write_text(
        "telemetry:\n  url: 'http://local:8080'\n  api_key: 'local-key'\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("ED_TELEMETRY_URL", raising=False)
    monkeypatch.delenv("ED_TELEMETRY_API_KEY", raising=False)

    cfg = load_session_config(default_path=default_yaml, local_path=local_yaml)
    assert cfg.telemetry_url == "http://local:8080"
    assert cfg.api_key == "local-key"
    assert cfg.otel_enabled is True
    assert cfg.sqlite_enabled is True

    monkeypatch.setenv("ED_TELEMETRY_URL", "http://env:8080")
    cfg_env = load_session_config(default_path=default_yaml, local_path=local_yaml)
    assert cfg_env.telemetry_url == "http://env:8080"

    cfg_cli = load_session_config(
        default_path=default_yaml,
        local_path=local_yaml,
        cli_url="http://cli:8080",
        cli_otel=False,
        cli_sqlite=False,
    )
    assert cfg_cli.telemetry_url == "http://cli:8080"
    assert cfg_cli.otel_enabled is False
    assert cfg_cli.sqlite_enabled is False


def test_build_capture_cmd_enables_jsonl_sqlite_otlp_by_default() -> None:
    cfg = SessionConfig(telemetry_url="http://michael-desktop:8080")
    cmd = build_capture_cmd(
        cfg,
        jsonl_path=Path(".local/captures/s.jsonl"),
        sqlite_path=Path(".local/captures/s.db"),
    )
    assert "scripts.lib.ingress_runners" in cmd
    assert "--url" in cmd and "http://michael-desktop:8080" in cmd
    assert "--out" in cmd and ".local/captures/s.jsonl" in cmd
    assert "--sqlite" in cmd and ".local/captures/s.db" in cmd
    assert "--otlp" in cmd and "http://localhost:4317" in cmd


def test_build_replay_cmd_flags() -> None:
    cmd = build_replay_cmd(
        Path("events.jsonl"), otlp_endpoint="http://localhost:4317", max_events=10
    )
    assert "replay" in cmd
    assert "--file" in cmd and "events.jsonl" in cmd
    assert "--otlp" in cmd and "http://localhost:4317" in cmd
    assert "--max-events" in cmd and "10" in cmd


def test_bundle_profile_and_calculator_resolution(tmp_path: Path) -> None:
    bundles = tmp_path / "bundles.yaml"
    bundles.write_text(
        "profiles:\n  exobio:\n    calculators:\n      - CoOccurrenceCalculator\n"
        "      - FrequencyCalculator\n    categories:\n      - raw_telemetry\n",
        encoding="utf-8",
    )
    prof = load_bundle_profile(bundles, "exobio")
    assert prof.name == "exobio"
    calcs = resolve_calculators(prof.calculators)
    assert len(calcs) == 2
    assert len(resolve_calculators("all")) == 8
    assert len(resolve_calculators("builtin")) == 2
    assert len(resolve_calculators("extended")) == 6

    with pytest.raises(ValueError, match="Unknown calculator"):
        resolve_calculators("NotARealCalculator")


def test_session_presenter_renders_status() -> None:
    console = Console(record=True, width=100)
    presenter = SessionPresenter(console=console)
    status = SessionStatus(
        mode="live",
        pid=12345,
        uptime_s=4.2,
        telemetry_url="http://michael-desktop:8080",
        jsonl_path=Path(".local/captures/s.jsonl"),
        sqlite_path=Path(".local/captures/s.db"),
        otel_enabled=True,
        grafana_url="http://localhost:3000",
        remote_grafana_url="http://192.168.1.106:3000",
        bytes_written=512,
    )
    presenter.print_status(status)
    out = console.export_text()
    assert "12345" in out
    assert "512 bytes" in out
    assert "http://localhost:3000" in out
    assert "http://192.168.1.106:3000" in out


def test_check_port_available_detects_bound_port() -> None:
    import socket

    from scripts.session import check_port_available

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        bound_port = sock.getsockname()[1]
        assert check_port_available(bound_port, host="127.0.0.1") is False


def test_main_empty_args_and_help_routing(capsys: pytest.CaptureFixture[str]) -> None:
    from scripts.session import main

    assert main([]) == 0
    out = capsys.readouterr().out
    assert "session.py --help" in out

    assert main(["help"]) == 0
    assert "Examples:" in capsys.readouterr().out

    assert main(["help", "live"]) == 0
    assert "--no-otel" in capsys.readouterr().out

    assert main(["help", "nonexistent"]) == 2


def test_main_missing_replay_file_returns_clean_error(capsys: pytest.CaptureFixture[str]) -> None:
    from scripts.session import main

    rc = main(["replay", "/tmp/definitely_missing_corpus_12345.jsonl"])
    assert rc == 1
    err = capsys.readouterr().err
    assert "[ERR]" in err
    assert "Traceback" not in err


def test_main_status_json_plain_and_help(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import json

    from scripts import session

    monkeypatch.setattr(
        session,
        "_collect_status_snapshot",
        lambda _cfg: {
            "ed_harness": "not running",
            "ed_telemetry": "ok (http://michael-desktop:8080)",
            "otel_lgtm": "running",
            "latest_capture": "none",
        },
    )

    assert session.main(["status", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out.strip())
    assert payload["otel_lgtm"] == "running"

    assert session.main(["status", "--plain"]) == 0
    plain = capsys.readouterr().out.strip()
    assert "otel_lgtm=running" in plain

    assert session.main(["help", "status"]) == 0
    assert "status" in capsys.readouterr().out


def test_session_defaults_to_all_ingresses(tmp_path: Path) -> None:
    from scripts.lib.ingress_runners import INGRESS_KEYS
    from scripts.session import build_capture_cmd, load_session_config

    cfg = load_session_config(default_path=tmp_path / "missing.yaml")
    assert cfg.enabled_ingresses == INGRESS_KEYS
    cmd = build_capture_cmd(cfg, jsonl_path=Path("out.jsonl"), sqlite_path=None)
    assert "scripts.lib.ingress_runners" in cmd
    assert "telemetry,events,state,rules,monitor" in cmd


def test_parse_replay_speed_and_build_replay_cmd() -> None:
    from scripts.session import build_replay_cmd, parse_replay_speed

    assert parse_replay_speed(None) is None
    assert parse_replay_speed("max") is None
    assert parse_replay_speed("fast") is None
    assert parse_replay_speed("realtime") == 1.0
    assert parse_replay_speed("10.0") == 10.0
    with pytest.raises(ValueError, match="Invalid --speed"):
        parse_replay_speed("0")
    with pytest.raises(ValueError, match="Invalid --speed"):
        parse_replay_speed("slow")

    cmd_plain = build_replay_cmd(Path("cap.jsonl"), speed=1.0, max_gap_s=5.0)
    assert "ed_harness.bootstrap.cli" in cmd_plain
    assert "--speed" in cmd_plain and "1.0" in cmd_plain
    assert "--max-gap" in cmd_plain and "5.0" in cmd_plain

    cmd_analyzed = build_replay_cmd(
        Path("cap.jsonl"),
        analyzers=["event-counts"],
        speed=2.5,
        max_gap_s=1.0,
    )
    assert "scripts.lib.ingress_runners" in cmd_analyzed
    assert "--speed" in cmd_analyzed and "2.5" in cmd_analyzed
    assert "--max-gap" in cmd_analyzed and "1.0" in cmd_analyzed
