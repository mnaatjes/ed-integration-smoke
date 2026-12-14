"""Unit tests for borderless Rich console styling and Logfmt highlighting."""

from __future__ import annotations

import io

from rich.console import Console

from ed_smoke_harness.console import (
    format_logfmt_line,
    render_divider,
    render_preflight,
    render_workers_table,
    worker_color,
)
from ed_smoke_harness.preflight import PreflightResult
from ed_smoke_harness.registry import WorkerSpec


def test_worker_color_is_deterministic_and_special_cases_supervisor() -> None:
    assert worker_color("supervisor") == "bold blue"
    c1 = worker_color("raw_corpus_harvester")
    c2 = worker_color("raw_corpus_harvester")
    assert c1 == c2
    assert c1 != ""


def test_format_logfmt_line_preserves_text_and_highlights_fields() -> None:
    line = (
        "12:34:56 INFO [raw_corpus_harvester] synced "
        "batch=20 inserted=20 cursor=100 ok=True status=clean"
    )
    rendered = format_logfmt_line("raw_corpus_harvester", line)
    assert rendered.plain == line
    assert len(rendered.spans) > 0


def test_format_logfmt_line_handles_unstructured_fallback() -> None:
    plain_line = "unexpected traceback line"
    rendered = format_logfmt_line("test_worker", plain_line)
    assert rendered.plain == "[test_worker] unexpected traceback line"

    already_tagged = "[test_worker] raw note"
    rendered_tagged = format_logfmt_line("test_worker", already_tagged)
    assert rendered_tagged.plain == already_tagged


def test_render_preflight_and_workers_table_are_borderless() -> None:
    buf = io.StringIO()
    console = Console(file=buf, force_terminal=False, width=100)

    preflight = PreflightResult(
        ok=True,
        base_url="http://michael-desktop:8080",
        expected_version="1.1.0",
        observed_version="1.1.0",
        db_ok=True,
        journal_dir_configured=True,
        errors=(),
    )
    render_preflight(console, preflight)

    workers = [
        WorkerSpec(
            name="raw_corpus_harvester",
            module="ed_smoke_harness.workers.raw_corpus_harvester",
            args=("--base-url", "{base_url}"),
            enabled=True,
            restart_on_failure=True,
            profiles=("default",),
        ),
    ]
    render_workers_table(console, workers, profile="default")
    render_divider(console, "Live Worker Stream")

    output = buf.getvalue()
    assert "[PREFLIGHT PASS]" in output
    assert "observed=1.1.0" in output
    assert "expected=1.1.0" in output
    assert "raw_corpus_harvester" in output
    assert "Live Worker Stream" in output
    # Ensure no heavy box-drawing borders are emitted
    for box_char in ("┌", "┐", "└", "┘", "╭", "╮", "╰", "╯"):
        assert box_char not in output
