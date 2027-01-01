"""CLI mode and replay integration tests for event-board."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from event_board import __version__
from event_board.cli import main, parse_replay_rate
from event_board.ingress import count_replay_packets


def _write_sample_jsonl(path: Path) -> None:
    records = [
        {
            "category": "hydrated_model",
            "topic": "FSDJump",
            "timestamp_ns": 1_700_000_000_000_000_000,
            "source": "ed-event-client",
            "payload": {"event": "FSDJump", "StarSystem": "Sol", "JumpDist": 12.3},
        },
        {
            "category": "hydrated_model",
            "topic": "FSDJump",
            "timestamp_ns": 1_700_000_005_000_000_000,
            "source": "ed-event-client",
            "payload": {"event": "FSDJump", "StarSystem": "Sirius", "JumpDist": 8.6},
        },
        {
            "category": "hydrated_model",
            "topic": "Docked",
            "timestamp_ns": 1_700_000_010_000_000_000,
            "source": "ed-event-client",
            "payload": {"event": "Docked", "StationName": "Patterson Enterprise"},
        },
    ]
    path.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")


def test_bare_invocation_exits_zero(capsys: object) -> None:
    rc = main([])
    assert rc == 0


def test_version_flag(capsys: object) -> None:
    rc = main(["--version"])
    assert rc == 0
    captured = capsys.readouterr()  # type: ignore[attr-defined]
    assert captured.out.strip() == f"event-board {__version__}"


def test_replay_json_snapshot(tmp_path: Path, capsys: object) -> None:
    capture = tmp_path / "sample.jsonl"
    _write_sample_jsonl(capture)

    rc = main(["--replay", str(capture), "--json", "--group", "location"])
    assert rc == 0
    captured = capsys.readouterr()  # type: ignore[attr-defined]
    data = json.loads(captured.out)
    assert data["envelope_count"] == 3
    by_prop = {p["property"]: p for p in data["properties"]}
    assert by_prop["StarSystem"]["value"] == "Sirius"
    assert by_prop["StarSystem"]["update_count"] == 2
    assert "StationName" not in by_prop


def test_replay_plain_output(tmp_path: Path, capsys: object) -> None:
    capture = tmp_path / "sample.jsonl"
    _write_sample_jsonl(capture)

    rc = main(["--replay", str(capture), "--plain", "--group", "station"])
    assert rc == 0
    captured = capsys.readouterr()  # type: ignore[attr-defined]
    assert "Docked.StationName" in captured.out
    assert "Patterson Enterprise" in captured.out


def test_missing_replay_file_returns_one(tmp_path: Path, capsys: object) -> None:
    rc = main(["--replay", str(tmp_path / "missing.jsonl"), "--plain"])
    assert rc == 1
    captured = capsys.readouterr()  # type: ignore[attr-defined]
    assert "[ERR]" in captured.err


def test_parse_replay_rate_variants() -> None:
    assert parse_replay_rate("realtime") == 1.0
    assert parse_replay_rate("1x") == 1.0
    assert parse_replay_rate("2x") == 2.0
    assert parse_replay_rate("4") == 4.0
    assert parse_replay_rate("max") == 0.0
    with pytest.raises(ValueError, match="Invalid --rate"):
        parse_replay_rate("fast")


def test_count_replay_packets_and_negative_delay(tmp_path: Path, capsys: object) -> None:
    capture = tmp_path / "sample.jsonl"
    _write_sample_jsonl(capture)
    assert count_replay_packets(capture) == 3

    rc = main(["--replay", str(capture), "--replay-delay", "-5", "--plain"])
    assert rc == 1
    captured = capsys.readouterr()  # type: ignore[attr-defined]
    assert "[ERR]" in captured.err
