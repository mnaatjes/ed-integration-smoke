"""Unit tests for scripts.lib.ingress_runners and session.py multi-ingress routing."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from ed_harness.adapters.driven.composite_sink import CompositeSinkAdapter
from ed_harness.core.domain.envelope import HarnessEnvelope

from scripts.lib.ingress_runners import INGRESS_KEYS, parse_ingress_arg, run_multi_ingress
from scripts.session import SessionConfig, build_capture_cmd, load_session_config


def test_parse_ingress_arg() -> None:
    assert parse_ingress_arg(None) == ("telemetry",)
    assert parse_ingress_arg("all") == INGRESS_KEYS
    assert parse_ingress_arg("telemetry, events, telemetry") == ("telemetry", "events")
    with pytest.raises(ValueError, match="Unknown ingress"):
        parse_ingress_arg("telemetry,bogus")


def test_run_multi_ingress_fault_isolation(tmp_path: Path) -> None:
    written: list[HarnessEnvelope[Any]] = []

    class _FakeSink:
        def write(self, env: HarnessEnvelope[Any]) -> None:
            written.append(env)

        def flush(self) -> None:
            return None

        def close(self) -> None:
            return None

    class _OkIngress:
        async def stream(self) -> AsyncIterator[HarnessEnvelope[Any]]:
            yield HarnessEnvelope(
                category="raw_telemetry",
                topic="FSDJump",
                timestamp_ns=1,
                source="ed-telemetry",
                payload={"StarSystem": "Sol"},
            )

        async def close(self) -> None:
            return None

    class _FailIngress:
        async def stream(self) -> AsyncIterator[HarnessEnvelope[Any]]:
            raise RuntimeError("upstream offline")
            yield  # pragma: no cover

        async def close(self) -> None:
            return None

    sink = CompositeSinkAdapter(domain_sinks=[_FakeSink()])
    total = asyncio.run(
        run_multi_ingress(
            ingresses=("telemetry", "rules"),
            base_url="http://localhost:8080",
            api_key=None,
            sink=sink,
            adapter_factory=lambda k: _OkIngress() if k == "telemetry" else _FailIngress(),
            harness_log_path=tmp_path / "harness_events.jsonl",
        )
    )
    assert total == 1
    assert len(written) == 1
    assert written[0].topic == "FSDJump"


def test_session_config_and_capture_cmd_multi_ingress(tmp_path: Path) -> None:
    yaml_file = tmp_path / "session.yaml"
    yaml_file.write_text(
        "ingress:\n  telemetry: true\n  events: true\n  state: false\n"
        "  rules: false\n  monitor: false\n",
        encoding="utf-8",
    )
    cfg = load_session_config(default_path=yaml_file)
    assert cfg.enabled_ingresses == ("telemetry", "events")
    cmd = build_capture_cmd(cfg, jsonl_path=Path("out.jsonl"), sqlite_path=None)
    assert "scripts.lib.ingress_runners" in cmd
    assert "--ingress" in cmd
    assert "telemetry,events" in cmd

    single_cfg = SessionConfig(enabled_ingresses=("telemetry",))
    single_cmd = build_capture_cmd(single_cfg, jsonl_path=Path("out.jsonl"), sqlite_path=None)
    assert "ed_harness.bootstrap.cli" in single_cmd
