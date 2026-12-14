---
title: "ADR 0023: Structured WorkerReporter Logfmt Protocol, Output Guardrails, and Process-Group Signal Isolation"
tags: ["architecture", "adr", "ed-integration-smoke", "ed-smoke-harness", "logging", "observability"]
created_at: "2026-12-14"
last_updated_at: "2026-12-14"
status: "accepted"
---

# ADR 0023: Structured WorkerReporter Logfmt Protocol, Output Guardrails, and Process-Group Signal Isolation

## Context

Live execution of `uv run ed-smoke-session start --base-url http://michael-desktop:8080` ([ADR 0022](0022_declarative_smoke_harness_and_diagnostics_store.md)) confirmed end-to-end preflight, supervision, and `DiagnosticsStore` persistence, while surfacing two operational improvements before registering domain workers (`ed-event-client`, `ed-state-client`):

1. **Unbounded Console Output Risk:** Workers using raw `print()` can emit arbitrary multi-line strings or large Elite Dangerous payloads (e.g., 5–40 KB `Materials` or `Market` JSON blobs), making multiplexed foreground output unreadable and breaking line-oriented log files.
2. **Duplicate Terminal Signal Delivery:** Pressing `Ctrl+C` sends `SIGINT` to the entire foreground process group simultaneously while `ForegroundSupervisor` also sends `SIGTERM` to each child, producing duplicate shutdown messages.

## Decision

1. **Stdlib-Only `WorkerReporter` Facade (`src/ed_smoke_harness/reporter.py`):**
   - All supervised workers under `src/ed_smoke_harness/workers/` must emit runtime status exclusively through `WorkerReporter` rather than bare `print()`.
   - Wire format (Logfmt):
     ```text
     HH:MM:SS LEVEL [worker_name] event_verb key1=val1 key2=val2 ...
     ```
   - **Hard Guardrails:**
     - Bound `worker_name` set once at construction (cannot be omitted or spoofed per line).
     - Strict `max_fields = 6` key-value pairs per line (raises `ValueError` on overflow so excessive output is caught during testing).
     - Strict scalar-only values (`int`, `float`, `bool`, `str`, `None`) — passing nested `dict`, `list`, or raw DTO payloads raises `TypeError` immediately.
     - String sanitization strips `\r`, `\n`, `\t`, collapses whitespace, quotes strings containing spaces, and truncates strings exceeding `max_value_len = 48` with `...`.
2. **Static AST Compliance Enforcement (`tests/test_worker_compliance.py`):**
   - Extend Layer 1 AST inspection of `src/ed_smoke_harness/workers/*.py` to forbid bare `print()` calls and require importing `WorkerReporter` from `ed_smoke_harness.reporter`.
3. **Process-Group Signal Isolation (`src/ed_smoke_harness/supervisor.py`):**
   - Spawn child workers with `start_new_session=True` so terminal `Ctrl+C` (`SIGINT`) is received solely by `ForegroundSupervisor`, which then dispatches a single deterministic `SIGTERM` to each child worker.
   - Avoid duplicating `[worker_name]` when mirroring lines already formatted by `WorkerReporter`.
4. **Diataxis Developer Documentation (`docs/`):**
   - Publish [`docs/how-to/build_a_smoke_worker.md`](../../docs/how-to/build_a_smoke_worker.md) and [`docs/reference/worker_reporter_protocol.md`](../../docs/reference/worker_reporter_protocol.md) defining how future workers use `WorkerReporter` and which values are appropriate vs. prohibited in live output.

## Consequences

### Positive

- **Scannable Multi-Worker Output:** Every worker emits uniform, bounded, single-line Logfmt status metrics regardless of payload size in upstream Elite Dangerous journals.
- **Fail-Fast Payload Hygiene:** Attempting to print a raw `dict`/`list` payload raises `TypeError` in unit tests instead of flooding terminals at runtime; raw payloads belong strictly in `DiagnosticsStore.record_anomaly()`.
- **Clean Single-Signal Shutdown:** `Ctrl+C` triggers exactly one `SIGTERM` per worker with zero race-condition log noise.

### Negative

- Workers must structure status updates into concise scalar key-value pairs (≤ 6 fields, ≤ 48 chars per string) rather than free-form prose.
