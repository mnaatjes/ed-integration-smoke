---
title: "ADR 0043: Separate Raw Wire Events and Hydrated Model Audit in session.py tail"
tags: ["adr", "ed-integration-smoke", "session", "tail", "ed-models", "hydration"]
created_at: "2026-12-28"
last_updated_at: "2026-12-28"
status: "accepted"
---

# ADR 0043: Separate Raw Wire Events and Hydrated Model Audit in `session.py tail`

* **Status:** Accepted
* **Date:** 2026-12-28
* **Deciders:** `@mnaatjes`
* **Related:**
  * `architecture/adr/0039_cli_ui_standardization_session_tail_and_clig_compliance.md`
  * `architecture/adr/0042_tail_connection_status_and_verbose_fields.md`

---

## 1. Context and Problem Statement

Previously, `session.py tail --view events` and `session.py tail --view models` both used `ed_event_client` (`@client.on(JournalEvent)`), producing identical output while silently dropping `StatusTelemetry`, control-plane frames, and any raw JSON that failed `ed-models` hydration.

---

## 2. Decision

Separate the two views in `scripts/lib/tailers.py`:

* **`--view events` (`_tail_raw_events`):** Streams raw JSON frames directly from `GET /api/v1/stream` via `stream_telemetry_sse()`, displaying every wire frame (`[EVENT]`) including `StatusTelemetry`, `FileDeltaEvent`, and unknown events.
* **`--view models` (`_tail_models`):** Streams raw JSON frames and passes each through `ed_client_core.hydrate_frame()`, displaying `[MODEL] <ClassName>` on success and `[WARN] HydrationError` (with raw payload) on failure so `ed-models` schema gaps are immediately visible.
