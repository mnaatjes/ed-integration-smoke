---
title: "ADR-0027: Reducer Variance Audit Worker"
tags: ["adr", "ed-smoke-harness", "ed-state-client", "reducer-audit", "diagnostics"]
created_at: "2026-12-17"
last_updated_at: "2026-12-17"
---

# ADR-0027: Reducer Variance Audit Worker

## Status

Accepted

## Context

`ed-state-client` projects live *Elite Dangerous* journal events into reactive state slices (e.g., `LocationState`, `ShipState`). When a new or edge-case journal event occurs—such as `CarrierJump` while docked on a Fleet Carrier—a reducer may miss the update, leaving `LocationState.star_system` stale (e.g., `Serda` instead of `Wregoe IS-A b14-0`).

We need an automated worker in `ed-smoke-harness` to audit `ed-state-client` reducers against raw `corpus_cache.db` events and record variances before patching downstream packages.

## Decision

We introduce `reducer_audit_worker` under `src/ed_smoke_harness/workers/reducer_audit_worker.py`, writing results to a `reducer_variances` table in `.local/db/diagnostics.db`.

### Architecture

```mermaid
flowchart LR
    Corpus[("corpus_cache.db (raw_telemetry_events)")] -->|"Replay Events"| Worker["reducer_audit_worker"]
    Worker -->|"Apply Reducers"| State["ed-state-client (versioned)"]
    Worker -->|"Compare Candidate vs Slice"| Diff{"has_variance?"}
    Diff -->|"Yes / No"| Diag[("diagnostics.db (reducer_variances)")]
    Worker -->|"logfmt"| Console["Harness Console"]
```

### Schema (`reducer_variances`)

- `id` (`INTEGER PRIMARY KEY AUTOINCREMENT`)
- `session_id` (`TEXT`)
- `ed_state_client_version` (`TEXT NOT NULL`)
- `event_timestamp` (`TEXT NOT NULL`)
- `event_name` (`TEXT NOT NULL`)
- `reducer_name` (`TEXT NOT NULL`)
- `property_name` (`TEXT NOT NULL`)
- `candidate_value` (`TEXT`)
- `reducer_value` (`TEXT`)
- `has_variance` (`INTEGER NOT NULL`, `0` or `1`)
- `variance_type` (`TEXT`, e.g. `missed_update`, `stale_value`)
- `guard_context_json` (`TEXT`, sibling flags such as `Docked`, `OnFoot`)
- `recorded_at` (`TEXT NOT NULL`)

### Display Output

`reducer_audit_worker` emits structured `logfmt` lines via `ed_smoke_harness.reporter` (`worker=reducer_audit_worker event=audit_complete scanned=... variances=... version=...`) so `ed-smoke-harness` console tables display it uniformly.

## Consequences

- Known variances (such as `CarrierJump` -> `LocationState.star_system`) are captured deterministically with `ed_state_client_version` before any fix is applied.
- Historical variance rows enable regression testing across `ed-state-client` releases.
