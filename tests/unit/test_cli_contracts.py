"""CLI behavioral contract tests for scripts/session.py (RFC 0031)."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from scripts.session import main


def test_bare_and_verbose_print_orientation_help(capsys: pytest.CaptureFixture[str]) -> None:
    """Bare `session.py` and `session.py -v` must print orientation help and exit 0."""
    for argv in ([], ["-v"]):
        code = main(argv)
        out = capsys.readouterr().out
        assert code == 0
        assert "session.py" in out
        assert "Examples:" in out


def test_version_flag_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    """`-V` / `--version` must print version string and exit 0."""
    for flag in ("-V", "--version"):
        with pytest.raises(SystemExit) as exc:
            main([flag])
        assert exc.value.code == 0
        assert "ed-integration-smoke" in capsys.readouterr().out


def test_help_subcommand_topics(capsys: pytest.CaptureFixture[str]) -> None:
    """`help` and `help <topic>` must exit 0."""
    assert main(["help"]) == 0
    assert "session.py" in capsys.readouterr().out

    for topic in ("live", "replay", "export", "down", "status", "tail"):
        assert main(["help", topic]) == 0
        assert topic in capsys.readouterr().out


def test_keyboard_interrupt_exits_130_without_traceback(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """SIGINT / KeyboardInterrupt must exit 130 cleanly without a traceback."""
    with patch("scripts.session._dispatch", side_effect=KeyboardInterrupt):
        code = main(["status"])
    captured = capsys.readouterr()
    assert code == 130
    assert "Traceback" not in captured.err
