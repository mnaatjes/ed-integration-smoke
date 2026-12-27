"""Unit tests for scripts.lib.ui (NO_COLOR, logfmt, borderless components)."""

from __future__ import annotations

import io
import json

import pytest
from rich.table import Table

from scripts.lib.ui import (
    STATUS_TOKENS,
    OutputMode,
    create_console,
    create_progress,
    format_event_line,
    format_logfmt,
    kv_table,
    resolve_output_mode,
    status_badge,
)


def test_no_color_env_contract(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.setenv("NO_COLOR", "1")
    assert create_console().no_color is True

    monkeypatch.setenv("NO_COLOR", "0")
    assert create_console().no_color is True

    monkeypatch.setenv("NO_COLOR", "")
    assert create_console().no_color is False

    monkeypatch.delenv("NO_COLOR", raising=False)
    assert create_console(no_color=True).no_color is True


def test_term_dumb_disables_color(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("TERM", "dumb")
    assert create_console().no_color is True


def test_resolve_output_mode_precedence() -> None:
    assert resolve_output_mode(json_flag=True, plain_flag=True, quiet_flag=True) == OutputMode.JSON
    assert resolve_output_mode(plain_flag=True, quiet_flag=True) == OutputMode.PLAIN
    assert resolve_output_mode(quiet_flag=True) == OutputMode.QUIET
    assert resolve_output_mode() == OutputMode.RICH


def test_format_logfmt_quoting_and_order() -> None:
    line = format_logfmt(
        {"z": 1, "msg": "hello world", "level": "info", "empty": None, "tag": "t1"}
    )
    assert line == 'level=info msg="hello world" tag=t1 z=1 empty=""'


def test_format_event_line_modes() -> None:
    plain = format_event_line(
        "12:00:00", "CTRL", "Connected", {"host": "a b"}, mode=OutputMode.PLAIN
    )
    assert plain == 'tag=CTRL ts=12:00:00 event=Connected host="a b"'

    js = format_event_line("12:00:00", "CTRL", "Connected", {"host": "a"}, mode=OutputMode.JSON)
    assert json.loads(js) == {"ts": "12:00:00", "tag": "CTRL", "event": "Connected", "host": "a"}


def test_components_borderless_and_ascii() -> None:
    tbl = kv_table([("Mode", "live")])
    assert isinstance(tbl, Table)
    assert tbl.box is None
    assert STATUS_TOKENS["ok"] == "[OK]"
    assert "[OK]" in status_badge("ok", "Done")
    c = create_console(file=io.StringIO(), no_color=True)
    prog = create_progress(c, enabled=False)
    assert prog.disable is True
