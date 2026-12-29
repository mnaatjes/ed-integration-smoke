"""Offline CLI subprocess smoke tests for scripts/session.py and ingress_runners."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def _run_cli(*args: str, cwd: Path = REPO_ROOT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )


def test_session_cli_top_level_help() -> None:
    """scripts/session.py --help exits 0 and lists core subcommands."""
    proc = _run_cli("scripts/session.py", "--help")
    assert proc.returncode == 0, proc.stderr
    for subcmd in ("live", "replay", "export", "down", "tail", "status"):
        assert subcmd in proc.stdout


@pytest.mark.parametrize("subcommand", ["live", "replay", "export", "down", "tail", "status"])
def test_session_cli_subcommand_help(subcommand: str) -> None:
    """Every session.py subcommand --help exits 0 cleanly."""
    proc = _run_cli("scripts/session.py", subcommand, "--help")
    assert proc.returncode == 0, proc.stderr


def test_ingress_runners_module_help() -> None:
    """python -m scripts.lib.ingress_runners --help exits 0 cleanly."""
    proc = _run_cli("-m", "scripts.lib.ingress_runners", "--help")
    assert proc.returncode == 0, proc.stderr
    assert "--ingress" in proc.stdout


def test_session_cli_tail_sink_plain_from_tmp_jsonl(tmp_path: Path) -> None:
    """session.py tail --view sink --plain renders a tmp_path capture and exits 0."""
    capture = tmp_path / "capture.jsonl"
    envelope = {
        "category": "raw_telemetry",
        "topic": "FSDJump",
        "timestamp_ns": 1_700_000_000_000_000_000,
        "source": "ed-telemetry",
        "payload": {"event": "FSDJump", "StarSystem": "Sol"},
    }
    capture.write_text(json.dumps(envelope) + "\n", encoding="utf-8")

    proc = _run_cli(
        "scripts/session.py",
        "--plain",
        "tail",
        "--view",
        "sink",
        "--file",
        str(capture),
        "--limit",
        "1",
    )
    assert proc.returncode == 0, proc.stderr
    assert "[RAW]" in proc.stdout
    assert "FSDJump" in proc.stdout
    assert "StarSystem=Sol" in proc.stdout


def test_session_cli_replay_with_analyzer_no_otel(tmp_path: Path) -> None:
    """session.py replay --analyzer timing-skew --no-otel writes findings and snapshot."""
    capture = tmp_path / "corpus.jsonl"
    report_dir = tmp_path / "reports"
    records = [
        {
            "category": "raw_telemetry",
            "topic": "FSDJump",
            "timestamp_ns": 1_000_000_000,
            "source": "ed-telemetry",
            "payload": {"StarSystem": "Sol"},
        },
        {
            "category": "hydrated_model",
            "topic": "FSDJump",
            "timestamp_ns": 1_100_000_000,
            "source": "ed-event-client",
            "payload": {"star_system": "Sol"},
        },
    ]
    capture.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")

    proc = _run_cli(
        "scripts/session.py",
        "--plain",
        "replay",
        str(capture),
        "--analyzer",
        "timing-skew",
        "--speed",
        "1000",
        "--max-gap",
        "0.01",
        "--no-otel",
        "--report-dir",
        str(report_dir),
    )
    assert proc.returncode == 0, proc.stderr
    findings = list(report_dir.glob("replay_*_timing-skew_findings.jsonl"))
    snapshots = list(report_dir.glob("replay_*_timing-skew.json"))
    assert len(findings) == 1
    assert len(snapshots) == 1
    assert (
        json.loads(snapshots[0].read_text(encoding="utf-8"))["properties"]["star_system"]["pairs"]
        == 1
    )
