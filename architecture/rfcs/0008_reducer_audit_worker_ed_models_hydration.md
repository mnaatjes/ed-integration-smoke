---
title: "RFC 0008: Hydrate ed_models Instances in reducer_audit_worker"
tags: ["rfc", "architecture", "ed-smoke-harness", "ed-state-client", "ed-models", "diagnostics"]
created_at: "2026-12-21"
last_updated_at: "2026-12-21"
status: "accepted"
---

# RFC 0008: Hydrate `ed_models` Instances in `reducer_audit_worker`

## 1. Context & Problem Statement

`src/ed_smoke_harness/workers/reducer_audit_worker.py` replays raw journal events from `.local/db/corpus_cache.db` through `ed_state_client.create_state_client()` to detect reducer variances and record them in `.local/db/diagnostics.db` (`reducer_variances`).

Currently, `run_reducer_audit()` passes raw `dict` payloads from `json.loads(pj)` directly to `client.apply(payload)`:

```python
payload = json.loads(pj)
try:
    client.apply(payload)
except Exception:
    pass
```

Because `ed-state-client` compiled reducers dispatch strictly on `isinstance(event, <ed_models_class>)` (for example, `Location`, `FSDJump`, `CarrierJump`), passing a raw `dict` is a silent no-op. As a result, `client.location.star_system` remains `None`, producing false-positive `missed_update` variances in `diagnostics.db`.

---

## 2. Decision Drivers

1. **Accurate Variance Detection:** `reducer_audit_worker` must exercise the exact same `isinstance(...)` dispatch path as `game_state_worker.py` and production consumers.
2. **Schema Parity:** Replay must validate `ed_models` field types, defaults, and nested models rather than bypassing hydration.
3. **Graceful Unknown-Event Handling:** Unrecognized or unhydratable historical events in `corpus_cache.db` must be counted/logged cleanly rather than silently swallowed.

---

## 3. Considered Options

| Option | Summary | Pros | Cons |
| :--- | :--- | :--- | :--- |
| **Option A: Hydrate via `ed_models` in `reducer_audit_worker`** | Hydrate `payload` into its `ed_models` dataclass before calling `client.apply(hydrated_event)`. | Eliminates false-positive `None` variances; matches `game_state_worker.py`. | Requires handling hydration errors for malformed/legacy corpus rows. |
| **Option B: Support raw `dict` in `ed-state-client`** | Teach `ed-state-client` reducers to accept raw `dict`s. | No change to `reducer_audit_worker`. | Violates `ed-state-client` typed port contract and hides schema drift. |

**Recommended Option:** **Option A** — hydrate `payload` into `ed_models` instances inside `reducer_audit_worker.py`.

---

## 4. Proposed Implementation

1. **Hydrate `corpus_cache.db` Payloads:** Use `ed_models` event hydration (matching `ed_client_core` / `ed_event_client`) to convert `payload: dict[str, Any]` into a typed `JournalEvent` before calling `client.apply(hydrated_event)`.
2. **Track Hydration Failures Separately:** If hydration fails for a legacy/malformed event, record a `hydration_error` anomaly or skip `client.apply()` with an explicit counter instead of a bare `except Exception: pass`.
3. **Re-baseline `diagnostics.db`:** Re-run `reducer_audit_worker` against `corpus_cache.db` to separate true reducer gaps (such as `CarrierJump`) from prior `dict` no-op artifacts.
