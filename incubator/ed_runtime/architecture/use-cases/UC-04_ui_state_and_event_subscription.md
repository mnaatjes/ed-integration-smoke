---
title: "Use-Case Specification: UC-04 Live Event Stream and Commander State Subscription"
use_case_id: "UC-04"
status: "draft"
version: "1.0.0"
level: "sea_level"
primary_actor: "Downstream Client Application / Operator"
created_at: "2027-01-02"
last_updated_at: "2027-01-02"
---

# Use-Case Specification: `UC-04` Live Event Stream and Commander State Subscription

## 1. Goal & Scope

Ingest live telemetry events from the active `ed-telemetry` stream (`UC-01` or `UC-02`), reduce them into current Commander state via `ed-event-client` and `ed-state-client`, and expose both snapshot reads (`get_state`) and live update subscriptions (`subscribe`) to downstream UIs or CLI streams.

## 2. Pre-Conditions

1. `ed-runtime` is initialized and connected to a healthy telemetry source (`UC-01`, `UC-02`, or `UC-06` replay source).
2. `ed-event-client`, `ed-state-client`, and `ed-models` are available in the runtime environment.

## 3. Basic Flow (Main Success Scenario)

1. `ed-runtime` connects the event ingestion pipeline (`ed-event-client`) to the active telemetry stream (`/api/v1/stream` or injected replay stream).
2. As each event arrives, `ed-runtime` hydrates the typed `JournalEvent` model and applies it to `ed-state-client` reducers to update the in-memory Commander state snapshot.
3. Downstream consumers query the current snapshot (`get_state()`) or register a callback/async stream (`subscribe(...)`) to receive normalized state deltas and events (with optional `ed-models` human-readable label resolution).
4. Upon `stop()`, `ed-runtime` closes the event subscription, cancels background ingestion tasks cleanly, and leaves the final state snapshot readable until disposal.

## 4. Alternative Flows (Extensions)

* **1a. SSE stream disconnects mid-session:**
  1. `ed-runtime` transitions to `degraded`, preserves the last known Commander state snapshot, and notifies subscribers of the disconnect/reconnect state.
* **2a. Unrecognized or malformed event payload:**
  1. `ed-runtime` logs a structured warning, skips the malformed record without crashing the ingestion loop, and continues processing subsequent events.
* **3a. Consumer unsubscribes or cancels early:**
  1. `ed-runtime` removes the subscriber cleanly without interrupting other active subscribers or the core state reducer.

## 5. Post-Conditions

* **Success:** Downstream UIs and CLI streams receive live typed events and consistent reduced Commander state without coupling to `ed-telemetry` HTTP endpoints.
* **Failure:** Stream interruption is surfaced via lifecycle state/subscriber notification without crashing the host process.
