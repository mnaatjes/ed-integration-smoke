---
title: "RFC 0020: Decomposition of Remaining ed-smoke-harness Workers and Deprecation Plan"
tags: ["rfc", "ed-integration-smoke", "ed-harness", "deprecation", "workers", "decomposition"]
created_at: "2026-12-27"
last_updated_at: "2026-12-27"
status: "draft"
---

# RFC 0020: Decomposition of Remaining `ed-smoke-harness` Workers and Deprecation Plan

## 1. Context & Scope

With `ed-harness` (`v0.3.0`) now providing Stage 1 ingress/sink adapters, Stage 2 `CorpusBundleExporter` + `BundleCalculatorPort` calculators, the `ed_harness` `pytest11` plugin, `tests/smoke/` preflight, and the `ed-harness` 3-command CLI (`capture`, `export`, `replay`), the legacy `ed_smoke_harness` package inside `ed-integration-smoke` is **deprecated**.

This RFC specifies the exact decomposition target for every legacy `ed-smoke-harness` worker and component.

## 2. Worker Decomposition Matrix

| Legacy Worker (`src/ed_smoke_harness/workers/`) | Disposition | Target Home & Replacement |
| :--- | :--- | :--- |
| **`raw_corpus_harvester.py`** | **Replaced** | `ed-harness` `EdTelemetryHttpIngressAdapter` → `JsonlSinkAdapter` / `SqliteSinkAdapter` |
| **`event_client_harvester.py`** | **Replaced** | `ed-harness` `EdEventClientIngressAdapter` → `JsonlSinkAdapter` / `SqliteSinkAdapter` |
| **`monitor_worker.py`** | **Replaced** | `ed-harness` `MonitorBusIngressAdapter` → `OtlpSinkAdapter` / `JsonlSinkAdapter` |
| **`relationship_audit_worker.py`** | **Decomposed** | `ed-harness` `CoOccurrenceCalculator` (`BundleCalculatorPort`, `event_relationships.json`) |
| **`latency_audit_worker.py`** | **Decomposed & Split** | Inter-event cadence → `ed-harness` `FrequencyCalculator`; ingest latency → `OtlpSinkAdapter` / Grafana; ad-hoc queries → `ed-integration-smoke/scripts/` (DuckDB/Python) |
| **`realtime_latency_worker.py`** | **Decomposed & Split** | Live timings/gaps → `MonitorBusIngressAdapter` → `OtlpSinkAdapter` (Grafana); optional offline mutation ratio → future `BundleCalculatorPort` |
| **`reducer_audit_worker.py`** | **Migrated** | `ed-state-client/tests/` (offline replay tests via `ed-harness` `pytest11` fixtures) |
| **`game_state_worker.py`** | **Migrated** | `ed-state-client/tests/` or `ed-integration-smoke/tests/` (via `ed-harness` `pytest11` replay fixtures) |
| **`test_worker.py`** | **Replaced** | `ed-harness/tests/smoke/` (`@pytest.mark.smoke` + `check_telemetry_preflight`) |
| **`exobio_bayesian_worker.py`** | **Retained as Prototype** | `ed-integration-smoke/prototypes/` consuming `IngressPort` (`--live` / `--replay`) |

## 3. Deprecation & Cleanup Actions

1. **Deprecation Notice:** `src/ed_smoke_harness/__init__.py` emits `DeprecationWarning`, and `src/ed_smoke_harness/DEPRECATED.md` + `smoke_registry.toml` mark `ed_smoke_harness` and `ed-smoke-session` as deprecated pending removal once `ed-harness` is wired into `ed-integration-smoke`.
2. **Dependent Tests:** The 13 `tests/test_*.py` suites testing `ed_smoke_harness` internals remain intact while deprecated and will be retired alongside `src/ed_smoke_harness/` in a follow-up removal PR.
3. **Harvested Local Stores:** Legacy `.local/db/corpus_cache.db`, `.local/db/diagnostics.db*`, `.local/metrics.jsonl`, and `.local/logs/*` are cleared.
