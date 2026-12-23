---
title: "ADR 0034: Real-Time Latency and Causality Worker (ed-smoke-harness)"
tags: ["adr", "ed-smoke-harness", "latency", "causality", "ed-monitor", "ed-probes"]
created_at: "2026-12-23"
last_updated_at: "2026-12-23"
status: "accepted"
---

# ADR 0034: Real-Time Latency and Causality Worker (`ed-smoke-harness`)

* **Status:** Accepted
* **Date:** 2026-12-23
* **Deciders:** `@mnaatjes`

## 1. Context and Problem Statement

`ed-smoke-harness` currently measures `apply_event_ms` in `game_state_worker` and offline batch latencies in `latency_audit_worker`, but lacks a **real-time per-`event_id` latency and causality worker** that isolates bottlenecks across `ed-telemetry` ingest -> `ed-models` hydration -> `ed-state-client` reduction -> `ed-rules` evaluation.

## 2. Decision Drivers

1. **Conform to `ed-smoke-harness` Architecture:** Must live in `src/ed_smoke_harness/workers/`, report via `Reporter` (logfmt, ADR 0023), persist via `DiagnosticsStore` (no direct `sqlite3` / `print()`), and register in `smoke_registry.toml`.
2. **Conform to `ed-monitor` Scalar-Only Boundary:** Emit scalar `MetricRecord`s (`timing`, `counter`, `gauge`) to `.local/metrics.jsonl` without nesting domain DTOs.

## 3. Considered Options

1. **Offline-only replay** — Cannot measure live network/SSE ingest or real-time host scheduling lag.
2. **Dedicated `realtime_latency_worker` in `ed-smoke-harness` (Chosen)** — Measures live stage-by-stage latencies, sequence gaps, and state-change efficiency in real time.

## 4. Decision Outcome

We will add `ed_smoke_harness.workers.realtime_latency_worker`:

* **Stage-by-Stage Latency (`timing`):** `sse_ingest_ms`, `hydrate_ms`, `apply_event_ms`, `evaluate_rules_ms`, and `total_e2e_ms` per `event_id` (with `detail=event_name`), plus periodic p50/p95/p99 summaries.
* **Stream Integrity (`counter` / `gauge`):** `sequence_gap` (missing `source_id`s) and `queue_depth`.
* **State-Change Efficiency (`counter`):** `state_mutated` vs. `state_noop` counts.
* **Reporting & Storage:** Reports periodic summaries via `Reporter` (logfmt), records anomalies/counts via `DiagnosticsStore`, and emits scalar `MetricRecord`s to `MonitorBus` -> `JsonlSink(".local/metrics.jsonl")`.

## 5. Validation & Touchpoints

* `tests/test_worker_compliance.py`, `ruff check .`, `mypy src/ed_smoke_harness/`, and `pytest`.
