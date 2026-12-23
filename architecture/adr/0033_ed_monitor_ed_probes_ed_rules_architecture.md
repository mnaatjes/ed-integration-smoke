---
title: "ADR 0033: Consolidated Architecture for ed-monitor, ed-probes, and ed-rules"
tags: ["adr", "architecture", "ed-monitor", "ed-probes", "ed-rules", "invariants", "sinks"]
created_at: "2026-12-23"
last_updated_at: "2026-12-23"
status: "accepted"
---

# ADR 0033: Consolidated Architecture for `ed-monitor`, `ed-probes`, and `ed-rules`

* **Status:** Accepted
* **Date:** 2026-12-23
* **Deciders:** `@mnaatjes`
* **Supersedes:** RFC 0010, RFC 0011, RFC 0012
* **Reference:** `architecture/rfcs/0013_ed_monitor_ed_probes_ed_rules_architecture.md`

## 1. Context and Problem Statement

The `ed-*` fleet requires:

1. A pure, testable declarative rule engine (`ed-rules`) for package-local business decisions.
2. A lightweight, stdlib-only observability harness (`ed-monitor`) for runtime health, latency, and decision tracking.
3. Instrumentation producers (`ed-probes`) that measure boundary latencies and system efficiency without coupling leaf `ed-*` packages to monitoring backends.

Earlier drafts risked nested-DTO unwrapping, redundant event buses, and scope creep into game-data warehousing.

## 2. Decision

We adopt a **three-package architecture** with a strict **scalar-only** observability boundary:

1. **`ed-monitor` Core (3 Components Only):**
   * **`MetricRecord`** — Immutable, flat, scalar-only dataclass (`timestamp_ns`, `source`, `kind`, `name`, `value`, `detail`) enforced by `INV-MON-KIND-01`, `INV-MON-VAL-01`, `INV-MON-VAL-02`, and `INV-MON-ID-01`.
   * **`MonitorBus`** — Single bus exposing `emit(record: MetricRecord) -> None`, synchronous fan-out by default, optional bounded drop-oldest queue for slow I/O sinks, and `kinds` filtering.
   * **`MetricSink` Protocol & Sinks** — `write(record)`, `flush()`, `close()` enforced by `INV-MON-SNK-01` (fault-isolated), `INV-MON-SNK-02` (read-only), and `INV-MON-SNK-03` (idempotent lifecycle), implemented by `ConsoleSink`, `JsonlSink`, `RecordingSink`, and optional `OtlpSink` (`[otel]` extra).

2. **`ed-probes` (Instrumentation Producers):**
   * Houses boundary timers (`sse_ingest_ms`, `apply_event_ms`) and background probes (`LoopLagProbe`, `ResourceProbe`).
   * Targets `ed-monitor.emit(MetricRecord)` directly.

3. **`ed-rules` (Standalone Rule Engine):**
   * Pure-CPU, zero-I/O, stdlib-only (`RuleTable`, `RuleTableBuilder`, `evaluate_rules`, `Decision`, `DecisionObserver`) governed by `INV-RUL-NS-01` through `INV-RUL-TOG-02`.
   * Leaf `ed-*` packages import `ed-rules` without pulling in `ed-monitor` or `ed-probes`.
   * `ed-monitor` provides a `DecisionObserver` adapter that normalizes `Decision` into `MetricRecord(kind="decision", ...)`.

4. **No `ed-producers` Package:**
   * We will **not** create an `ed-producers` package. Instead, the common `emit(MetricRecord)` interface and `MetricRecord` data-shape are enforced across both `ed-rules` (via its `DecisionObserver` adapter) and `ed-probes`.

5. **Strict Scope Boundary:**
   * `ed-monitor` accepts **scalar `MetricRecord`s only** (`int | float | bool`). Full game-data capture, warehousing, and ad-hoc event analytics are out of scope.

## 3. Consequences

* **Positive:** Zero monitoring dependencies in leaf `ed-*` packages; zero nested-DTO unwrapping; single bus and single sink protocol; `ed-monitor` core remains small and stdlib-only.
* **Negative / Trade-offs:** Full game-event capture for offline research requires a separate capture pipeline or `ed-integration-smoke` script rather than reusing `ed-monitor`.
