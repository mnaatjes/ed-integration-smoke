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


def test_preview_ui_elements_help() -> None:
    """Verify prototypes/ui_workbench/preview_ui_elements.py executes and presents Typer help."""
    res = subprocess.run(
        [sys.executable, "prototypes/ui_workbench/preview_ui_elements.py", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0
    assert "preview_ui_elements.py" in res.stdout


def test_preview_ui_elements_rich_mode() -> None:
    """Verify prototypes/ui_workbench/preview_ui_elements.py --rich runs without error."""
    res = subprocess.run(
        [sys.executable, "prototypes/ui_workbench/preview_ui_elements.py", "--rich"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0
    assert "Rich Terminal Component Showcase" in res.stdout


def test_preview_cassette_futurism_help() -> None:
    """Verify prototypes/ui_workbench/preview_cassette_futurism.py executes and presents help."""
    res = subprocess.run(
        [sys.executable, "prototypes/ui_workbench/preview_cassette_futurism.py", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0
    assert "preview_cassette_futurism.py" in res.stdout


def test_preview_cassette_futurism_static() -> None:
    """Verify prototypes/ui_workbench/preview_cassette_futurism.py --static runs without error."""
    res = subprocess.run(
        [sys.executable, "prototypes/ui_workbench/preview_cassette_futurism.py", "--static"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0
    assert "C A S S E T T E   F U T U R I S M" in res.stdout
