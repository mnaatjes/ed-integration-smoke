"""Unit tests for scripts.lib.tailers."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pytest

from scripts.lib.tailers import TailConfig, TailView, find_latest_capture, run_tail
from scripts.lib.ui import OutputMode, create_console


def test_find_latest_capture_returns_newest(tmp_path: Path) -> None:
    older = tmp_path / "session_20260101_000001.jsonl"
    newer = tmp_path / "session_20260101_000002.jsonl"
    older.write_text('{"event": "A"}\n', encoding="utf-8")
    time.sleep(0.02)
    newer.write_text('{"event": "B"}\n', encoding="utf-8")
    assert find_latest_capture(tmp_path) == newer


def test_find_latest_capture_missing_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        find_latest_capture(tmp_path / "missing")
    with pytest.raises(FileNotFoundError):
        find_latest_capture(tmp_path)


def test_run_tail_sink_json_and_plain(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    sink = tmp_path / "session_20260101_000001.jsonl"
    sink.write_text(
        '{"timestamp": "2026-12-27T10:00:00Z", "event": "FSDJump", "StarSystem": "Sol"}\n',
        encoding="utf-8",
    )

    cfg = TailConfig(view=TailView.SINK, file_path=sink, limit=1, mode=OutputMode.JSON)
    assert run_tail(cfg, create_console(no_color=True)) == 0
    out = capsys.readouterr().out.strip()
    assert json.loads(out)["event"] == "FSDJump"

    cfg_plain = TailConfig(view=TailView.SINK, file_path=sink, limit=1, mode=OutputMode.PLAIN)
    assert run_tail(cfg_plain, create_console(no_color=True)) == 0
    out_plain = capsys.readouterr().out.strip()
    assert "event=FSDJump" in out_plain
    assert "StarSystem=Sol" in out_plain


def test_extract_fields_handles_dataclass_and_plain_object() -> None:
    from dataclasses import dataclass

    from scripts.lib.tailers import _extract_fields

    @dataclass
    class _SampleDC:
        star_system: str
        body: str | None = None

    class _PlainObj:
        def __init__(self) -> None:
            self.event = "FSDJump"
            self.empty = None
            self._private = "skip"

    assert _extract_fields(_SampleDC(star_system="Sol")) == {"star_system": "Sol"}
    assert _extract_fields(_PlainObj()) == {"event": "FSDJump"}


def test_run_tail_sink_plain_prints_waiting_status(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sink = tmp_path / "session_20260101_000001.jsonl"
    sink.write_text('{"event": "Scan"}\n', encoding="utf-8")

    cfg = TailConfig(view=TailView.SINK, file_path=sink, limit=1, mode=OutputMode.PLAIN)
    assert run_tail(cfg, create_console(no_color=True)) == 0
    out = capsys.readouterr().out
    assert "[INFO] Tailing" in out
    assert "Waiting for new records" in out


def test_tail_raw_events_and_models_hydration_audit(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from dataclasses import dataclass

    @dataclass
    class _Hydrated:
        star_system: str

    async def _fake_sse(_url: str, *, api_key: str | None = None) -> Any:
        yield {"event": "FSDJump", "StarSystem": "Sol"}
        yield {"event": "UnknownEvent", "foo": "bar"}

    def _fake_hydrate(raw: dict[str, Any]) -> Any:
        if raw.get("event") == "FSDJump":
            return _Hydrated(star_system=str(raw["StarSystem"]))
        raise ValueError("unrecognized event")

    monkeypatch.setattr(
        "ed_harness.adapters.driving.ed_telemetry_ingress.stream_telemetry_sse",
        _fake_sse,
    )
    monkeypatch.setattr("ed_client_core.hydrate_frame", _fake_hydrate)
    monkeypatch.setattr("scripts.lib.tailers._probe_telemetry", lambda _u, _k: "Connected")

    rc_ev = run_tail(
        TailConfig(view=TailView.EVENTS, limit=2, mode=OutputMode.PLAIN),
        create_console(no_color=True),
    )
    assert rc_ev == 0
    ev_out = capsys.readouterr().out
    assert "event=FSDJump" in ev_out
    assert "event=UnknownEvent" in ev_out

    rc_mod = run_tail(
        TailConfig(view=TailView.MODELS, limit=2, mode=OutputMode.PLAIN),
        create_console(no_color=True),
    )
    assert rc_mod == 0
    mod_out = capsys.readouterr().out
    assert "tag=MODEL" in mod_out
    assert "star_system=Sol" in mod_out
    assert "tag=WARN" in mod_out
    assert "HydrationError:UnknownEvent" in mod_out


def test_tail_sink_filters_by_category_and_source_and_warns_deprecated(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    sink = tmp_path / "session_20260101_000001.jsonl"
    sink.write_text(
        '{"category": "raw_telemetry", "source": "ed-telemetry", "topic": "FSDJump"}\n'
        '{"category": "hydrated_model", "source": "ed-event-client", "topic": "Location"}\n',
        encoding="utf-8",
    )

    cfg = TailConfig(
        view=TailView.SINK,
        file_path=sink,
        category="hydrated_model",
        source="ed-event-client",
        limit=1,
        mode=OutputMode.JSON,
    )
    assert run_tail(cfg, create_console(no_color=True)) == 0
    out = capsys.readouterr().out.strip()
    assert json.loads(out)["topic"] == "Location"

    async def _empty_sse(_url: str, *, api_key: str | None = None) -> Any:
        if False:
            yield {}

    monkeypatch.setattr(
        "ed_harness.adapters.driving.ed_telemetry_ingress.stream_telemetry_sse",
        _empty_sse,
    )
    monkeypatch.setattr("scripts.lib.tailers._probe_telemetry", lambda _u, _k: "Connected")
    assert (
        run_tail(TailConfig(view=TailView.EVENTS, mode=OutputMode.PLAIN), create_console()) == 0
    )
    warn_out = capsys.readouterr().out
    assert "--view events is deprecated" in warn_out
