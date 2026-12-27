"""Integration sanity tests for retained smoke scripts and dependencies."""

from __future__ import annotations

import subprocess
import sys


def test_tail_events_help() -> None:
    """Verify scripts/analytics/tail_events.py executes and presents Typer help."""
    res = subprocess.run(
        [sys.executable, "scripts/analytics/tail_events.py", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0
    assert "tail_events.py" in res.stdout
