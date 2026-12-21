---
title: "ADR 0032: Hydrate ed_models Instances in reducer_audit_worker & Upgrade ed-state-client"
status: "Accepted"
tags: ["adr", "architecture", "ed-smoke-harness", "ed-state-client", "ed-models", "diagnostics", "rfc-0008"]
created_at: "2026-12-21"
last_updated_at: "2026-12-21"
traceability:
  rfcs:
    - "../rfcs/0008_reducer_audit_worker_ed_models_hydration.md"
  adrs:
    - "0027_reducer_variance_audit_worker.md"
---

# ADR 0032: Hydrate `ed_models` Instances in `reducer_audit_worker` & Upgrade `ed-state-client`

## 1. Context and Problem Statement

`reducer_audit_worker.py` currently replays raw JSON `dict` payloads from `corpus_cache.db` into `EdStateClient.apply(payload)` and swallows exceptions via `except Exception: pass`. With `ed-state-client` `v0.4.0` enforcing its Production Consumer Contract (`DomainValidationError` on raw `dict`/`str`/`bytes`/`list` inputs), unhydrated replay will fail loudly rather than silently no-oping.

## 2. Decision Drivers

1. **Accurate Variance Detection:** Offline replay in `reducer_audit_worker.py` must use the same `ed_client_core` / `ed_models` hydration path as `game_state_worker.py`.
2. **Explicit Error Accounting:** Hydration failures and `DomainValidationError` must be recorded in `diagnostics.db` (`diagnostic_anomalies`), never swallowed.
3. **Fleet Version Alignment:** Update `ed-integration-smoke`, `ed-smoke-harness`, and all dependent subpackages/modules to `ed-state-client` `v0.4.0`.

## 3. Considered Options

1. **Option A — Shared Offline Hydrator + `ed-state-client` `v0.4.0` Upgrade (Chosen):** Hydrate `corpus_cache.db` payloads via `ed_client_core` / `ed_models` before `apply()`, record errors in `diagnostic_anomalies`, and bump `ed-state-client` to `v0.4.0`.
2. **Option B — Keep Raw `dict` Replay:** Pin `ed-state-client` `<0.4.0` and continue passing raw `dict`s.

## 4. Decision Outcome

Chosen option: **Option A**.

### Positive Consequences

* Eliminates false-positive `reducer_value = None` variances in `diagnostics.db`.
* Aligns `ed-integration-smoke` with `ed-state-client` `v0.4.0` consumer contract.

### Negative Consequences

* Requires updating `ed-state-client` pin in `pyproject.toml` / `uv.lock` and re-baselining `diagnostics.db`.

## 5. Validation & Touchpoints

* `pyproject.toml` & `uv.lock` (`ed-state-client` `rev = "v0.4.0"` across `ed-integration-smoke`, `ed-smoke-harness`, and dependent subpackages/modules)
* `src/ed_smoke_harness/workers/reducer_audit_worker.py`
* `tests/` regression test verifying `reducer_audit_worker` hydrates before calling `EdStateClient.apply()`
