---
title: "DEPRECATED: ed_smoke_harness"
tags: ["deprecation", "ed-smoke-harness", "ed-harness"]
created_at: "2026-12-27"
last_updated_at: "2026-12-27"
---

# DEPRECATED: `ed_smoke_harness`

`ed_smoke_harness` (and the `ed-smoke-session` CLI) is **deprecated** and superseded by standalone **`mnaatjes/ed-harness` (`v0.3.0`)**.

* **Decomposition & Migration Plan:** [`architecture/rfcs/0020_legacy_worker_decomposition_plan.md`](../../architecture/rfcs/0020_legacy_worker_decomposition_plan.md)
* **Replacement Package:** `https://github.com/mnaatjes/ed-harness`
* **Note on `scripts/prototypes/`:** Existing prototypes (`exobio_scout`, `frontier_scout`, `bayesian_pipeline`) do not import `ed_smoke_harness` and remain unaffected until migrated to `ed-harness` `IngressPort`.
