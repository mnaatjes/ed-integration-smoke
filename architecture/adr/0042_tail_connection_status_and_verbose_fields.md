---
title: "ADR 0042: Tail Connection Status Feedback and Verbose DTO Field Extraction"
tags: ["adr", "ed-integration-smoke", "session", "tail", "cli", "ux"]
created_at: "2026-12-28"
last_updated_at: "2026-12-28"
status: "accepted"
---

# ADR 0042: Tail Connection Status Feedback and Verbose DTO Field Extraction

* **Status:** Accepted
* **Date:** 2026-12-28
* **Deciders:** `@mnaatjes`
* **Related:**
  * `architecture/adr/0039_cli_ui_standardization_session_tail_and_clig_compliance.md`
  * `architecture/rfcs/0023_session_tail_unification_and_observer_architecture.md`

---

## 1. Context and Problem Statement

1. **Silent wait before first event:** `scripts/session.py tail --view <...>` blocks until an in-game event or log line arrives, leaving operators unsure whether the tailer connected to `ed-telemetry` or is stalled (`clig.dev/#output`: avoid the silent treatment).
2. **Missing fields in `events` and `models`:** `_tail_sse()` only checked `hasattr(event, "model_dump")`, which returned `{}` for dataclass/plain-object `JournalEvent` instances—printing only timestamp, tag, and class name with no properties or values.

---

## 2. Decision

1. **Pre-stream status line:** Before entering the blocking read loop (for `RICH` and `PLAIN` modes, suppressed in `JSON` and `QUIET`):
   * Network views (`events`, `models`, `state`): probe `GET /api/v1/health` (`<2s`) and print `[INFO] Connected to <url> | Waiting for <view> stream... (Ctrl+C to stop)`.
   * File view (`sink`): print `[INFO] Tailing <path> | Waiting for new records... (Ctrl+C to stop)`.
   * Container view (`otel`): print `[INFO] Tailing container <name> | Waiting for logs... (Ctrl+C to stop)`.
2. **Universal field extraction (`_extract_fields()`):** Support `model_dump(exclude_none=True)`, `dataclasses.asdict()`, and `vars(obj)` (filtering `None` values) so `--view events` and `--view models` display all populated properties and values.
