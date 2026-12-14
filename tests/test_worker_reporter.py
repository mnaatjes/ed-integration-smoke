"""Unit tests for ed_smoke_harness.reporter.WorkerReporter Logfmt guardrails."""

from __future__ import annotations

import io

import pytest

from ed_smoke_harness.reporter import WorkerReporter


def test_worker_reporter_formats_scalars_and_bounds_strings() -> None:
    buf = io.StringIO()
    reporter = WorkerReporter("test_worker", max_fields=4, max_value_len=16, stream=buf)

    line = reporter.info(
        "heartbeat",
        ticks=12,
        ok=True,
        latency=1.2500,
        note="hello\nworld   extra long string here",
    )

    assert "INFO [test_worker] heartbeat" in line
    assert "ticks=12" in line
    assert "ok=true" in line
    assert "latency=1.25" in line
    assert 'note="hello world e..."' in line
    assert "\n" not in line
    assert buf.getvalue().endswith("\n")


def test_worker_reporter_rejects_non_scalar_payloads() -> None:
    reporter = WorkerReporter("test_worker", stream=io.StringIO())

    with pytest.raises(TypeError, match="scalar values"):
        reporter.info("bad_dict", payload={"huge": "json"})  # type: ignore[arg-type]

    with pytest.raises(TypeError, match="scalar values"):
        reporter.info("bad_list", items=[1, 2, 3])  # type: ignore[arg-type]


def test_worker_reporter_enforces_max_fields_and_identifiers() -> None:
    reporter = WorkerReporter("test_worker", max_fields=2, stream=io.StringIO())

    with pytest.raises(ValueError, match="Too many fields"):
        reporter.info("overflow", a=1, b=2, c=3)

    with pytest.raises(ValueError, match="Invalid event verb"):
        reporter.info("Bad Verb", a=1)

    with pytest.raises(ValueError, match="Invalid worker_name"):
        WorkerReporter("bad worker!")
