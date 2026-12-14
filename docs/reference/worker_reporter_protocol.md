---
title: "WorkerReporter Logfmt Protocol Reference"
tags: ["docs", "reference", "ed-smoke-harness", "worker-reporter", "logfmt"]
created_at: "2026-12-14"
last_updated_at: "2026-12-14"
---

# WorkerReporter Logfmt Protocol Reference

`ed_smoke_harness.reporter.WorkerReporter` is the mandatory structured output facade for all headless workers under `src/ed_smoke_harness/workers/`.

## Wire Format (Logfmt)

Every emitted line is a single, newline-terminated UTC record:

```text
HH:MM:SS LEVEL [worker_name] event_verb key1=val1 key2=val2 ...
```

Example:

```text
04:12:01 INFO [test_worker] started session_id=1 uuid=0acc0307 ed_telemetry=1.1.0
04:12:02 INFO [test_worker] heartbeat session_id=1 ticks=1
04:12:03 WARN [test_worker] anomaly_recorded category=synthetic_test verified=1 raw_hash=a1b2c3d4
04:12:05 INFO [test_worker] stopped session_id=1 ticks=3 status=clean
```

---

## API Surface

```python
from ed_smoke_harness.reporter import WorkerReporter

reporter = WorkerReporter(
    worker_name: str,
    *,
    max_fields: int = 6,
    max_value_len: int = 48,
    stream: TextIO | None = None,
)
```

| Method | Signature | Description |
| :--- | :--- | :--- |
| `info` | `info(event: str, **fields: ScalarValue) -> str` | Emits an `INFO` line and flushes `stream`. |
| `warn` | `warn(event: str, **fields: ScalarValue) -> str` | Emits a `WARN` line and flushes `stream`. |
| `error` | `error(event: str, **fields: ScalarValue) -> str` | Emits an `ERROR` line and flushes `stream`. |
| `emit` | `emit(level: str, event: str, **fields: ScalarValue) -> str` | Emits a line at `"DEBUG"`, `"INFO"`, `"WARN"`, or `"ERROR"`. |
| `format_line` | `format_line(level: str, event: str, **fields: ScalarValue) -> str` | Validates and formats a line without writing to `stream`. |

---

## Guardrail Invariants

| Rule | Default / Constraint | Violation Behavior |
| :--- | :--- | :--- |
| **Worker Identity** | `^[a-zA-Z][a-zA-Z0-9_-]*$`, bound at init | Raises `ValueError` |
| **Event Verb** | `^[a-z][a-z0-9_]*$` (`snake_case`) | Raises `ValueError` |
| **Field Keys** | `^[a-zA-Z][a-zA-Z0-9_-]*$` | Raises `ValueError` |
| **Max Field Count** | `max_fields = 6` per line | Raises `ValueError` |
| **Allowed Value Types** | `int`, `float`, `bool`, `str`, `None` only | Raises `TypeError` (blocks `dict`, `list`, DTOs) |
| **Max String Length** | `max_value_len = 48` characters | Truncated to 45 chars + `...` |
| **Whitespace & Newlines** | `\r`, `\n`, `\t` collapsed to single space | Automatically sanitized; quoted if spaces/`=`/`"` present |

---

## Automated Enforcement

[`tests/test_worker_compliance.py`](../../tests/test_worker_compliance.py) enforces two static AST rules on every module under `src/ed_smoke_harness/workers/`:

1. **No bare `print()` calls:** Any direct `print(...)` call in a worker fails `pytest`.
2. **Mandatory `WorkerReporter` import:** Every worker must import `WorkerReporter` from `ed_smoke_harness.reporter`.
