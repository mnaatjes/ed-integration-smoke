---
title: "SDD-009: Hydrate ed_models Instances in reducer_audit_worker & Upgrade ed-state-client"
status: "in-progress"
authors: ["@mnaatjes"]
reviewers: ["Systems Engineering Team"]
created_at: "2026-12-21"
last_updated_at: "2026-12-21"
related_adrs:
  - "architecture/adr/0032_reducer_audit_worker_ed_models_hydration.md"
related_rfcs:
  - "architecture/rfcs/0008_reducer_audit_worker_ed_models_hydration.md"
---

# SDD-009: Hydrate `ed_models` Instances in `reducer_audit_worker` & Upgrade `ed-state-client`

## 1. Introduction & Skeptic Justification

`reducer_audit_worker.py` currently passes raw `dict` payloads from `corpus_cache.db` into `EdStateClient.apply()`, which silently no-oped in `ed-state-client` `<0.4.0` and raises `DomainValidationError` in `v0.4.0`. Standard JSON parsing cannot satisfy `ed-state-client`'s `isinstance(event, <ed_models_class>)` dispatch; `reducer_audit_worker.py` must reuse the `ed_client_core` / `ed_models` hydration path used by `game_state_worker.py`.

## 2. Structural & Dynamic Models

### 2.1 Structural Component Model

```mermaid
flowchart LR
    Corpus["corpus_cache.db (raw JSON)"] --> Hydrator["ed_client_core / ed_models hydrator"]
    Hydrator -->|"HydratedEvent"| StateClient["EdStateClient v0.4.0"]
    Hydrator -.->|"HydrationError"| Anomalies["diagnostics.db (diagnostic_anomalies)"]
    StateClient -->|"LocationState"| Variances["diagnostics.db (reducer_variances)"]
```

### 2.2 Dynamic Replay Flow

```mermaid
sequenceDiagram
    participant W as reducer_audit_worker
    participant H as Hydrator
    participant S as EdStateClient (v0.4.0)
    participant D as DiagnosticsStore
    W->>H: hydrate(payload)
    alt hydration succeeds
        H-->>W: JournalEvent
        W->>S: apply(JournalEvent)
        S-->>W: GameState
        W->>D: record_reducer_variances(...)
    else hydration or DomainValidationError
        W->>D: record_anomaly(hydration_error)
    end
```

## 3. Detailed Design

1. **Upgrade `ed-state-client` to `v0.4.0`:**
   * Update `pyproject.toml` (`ed-state-client = { git = "...", rev = "v0.4.0" }`) and run `uv lock --upgrade-package ed-state-client && uv sync --locked`.
2. **Hydrate Payloads in `reducer_audit_worker.py`:**
   * Hydrate `payload: dict[str, Any]` into a typed `JournalEvent` before calling `client.apply(hydrated_event)`.
   * Replace `except Exception: pass` with explicit error accounting (`hydration_error` / `contract_violation`) in `DiagnosticsStore`.
3. **Regression Tests:**
   * Add unit test verifying `reducer_audit_worker` hydrates before calling `EdStateClient.apply()` and never passes raw `dict`s.

## 4. Phased PR Sequencing & Verification

### Phase 1: Upgrade `ed-state-client` & Implement Hydration
* Bump `ed-state-client` to `v0.4.0` in `pyproject.toml` / `uv.lock`.
* Update `reducer_audit_worker.py` with `ed_models` hydration and explicit error accounting.
* **Verify:** `uv run pytest` passes including new `reducer_audit_worker` hydration tests.
