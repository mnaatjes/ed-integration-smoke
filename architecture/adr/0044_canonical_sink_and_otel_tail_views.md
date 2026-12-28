---
title: "ADR 0044: Canonical Sink and OTel Tail Views in session.py"
tags: ["adr", "ed-integration-smoke", "session", "tail", "sink", "otel"]
created_at: "2026-12-28"
last_updated_at: "2026-12-28"
status: "accepted"
---

# ADR 0044: Canonical `sink` and `otel` Tail Views in `session.py`

* **Status:** Accepted
* **Date:** 2026-12-28
* **Deciders:** `@mnaatjes`
* **Supersedes:** `architecture/adr/0043_tail_raw_events_and_hydration_audit.md`
* **Partially Supersedes:**
  * `architecture/adr/0039_cli_ui_standardization_session_tail_and_clig_compliance.md` (Section 2.2 `tail` views)
  * `architecture/adr/0042_tail_connection_status_and_verbose_fields.md` (upstream `events`/`models`/`state` views)

---

## 1. Context and Problem Statement

`session.py tail --view events|models|state` opened a second, independent SSE connection to `ed-telemetry` rather than observing what `ed-harness` actually captured and persisted. This created potential dissonance between what `ed-harness` wrote to `.local/captures/session_*.jsonl` and what `session.py tail` displayed, and limited inspection to `ed-telemetry` SSE frames rather than all five `ed-harness` envelope categories.

---

## 2. Decision

Make **`--view sink`** (with `--category` and `--source` filters) and **`--view otel`** the canonical `session.py tail` views:

* **Default view:** `session.py tail` defaults to `--view sink`.
* **Filtering on `--view sink`:**
  * `--category <raw_telemetry|hydrated_model|state_projection|rule_decision|observability_metric>`
  * `--source <ed-telemetry|ed-event-client|ed-state-client|ed-rules|ed-monitor>`
* **Deprecate `--view events|models|state`:** Emit a `[WARN]` deprecation notice recommending `--view sink --category <...>` whenever `events`, `models`, or `state` is passed, while preserving temporary compatibility.
