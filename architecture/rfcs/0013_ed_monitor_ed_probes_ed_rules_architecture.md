---
title: "RFC 0013: Consolidated Architecture for ed-monitor, ed-probes, and ed-rules"
tags: ["rfc", "architecture", "ed-monitor", "ed-probes", "ed-rules", "invariants", "sinks"]
created_at: "2026-12-23"
last_updated_at: "2026-12-23"
status: "draft"
---

# RFC 0013: Consolidated Architecture for `ed-monitor`, `ed-probes`, and `ed-rules`

## 1. Context & Scope

This RFC consolidates the approved designs from **PR #40 (`ed-rules`)** and **PR #41 (`ed-monitor`)** into a three-package architecture with strict separation of concerns:

* **`ed-rules`** — Pure, synchronous, zero-I/O declarative rule engine (`RuleTable`, `evaluate_rules`, `Decision`, `DecisionObserver`).
* **`ed-monitor`** — Minimal, stdlib-only observability core containing **three** components: `MetricRecord` (with invariants), `MonitorBus`, and Sinks.
* **`ed-probes`** — Optional instrumentation producer package (boundary timers, `LoopLagProbe`, `ResourceProbe`) that emits `MetricRecord`s into `ed-monitor`.

**Strict Scope Boundary:** `ed-monitor` handles **scalar observability metrics only** (`int | float | bool`). Full game-data capture, warehousing, and ad-hoc event analytics (raw `ed-telemetry` JSON, hydrated `ed-models`, `GameState` snapshots) are **out of scope** and belong to a separate capture pipeline or `ed-integration-smoke`.

## 2. Package Topology & Dependency Rules

```mermaid
flowchart LR
    subgraph App["Composition Root (ed-app / Test Harness)"]
        MON["ed-monitor Core: MetricRecord + MonitorBus + Sinks"]
        PROBES["ed-probes (Boundary Timers, LoopLagProbe, ResourceProbe)"]
        PROBES -- "emit(MetricRecord)" --> MON
    end

    subgraph Pipeline["ed-* Runtime Pipeline (Zero Dependency on ed-monitor)"]
        TEL["ed-telemetry"]
        SC["ed-state-client / ed-event-client"]
        CN["ed-connector (Package-Local RuleTable)"]
        RULES["ed-rules (evaluate_rules + DecisionObserver)"]
        TEL --> SC --> CN --> RULES
    end

    TEL -. "Wrapped by boundary timer" .-> PROBES
    SC -. "Wrapped / read-only listener" .-> PROBES
    RULES -. "Injected DecisionObserver adapter" .-> MON
```

* Leaf `ed-*` packages (`ed-telemetry`, `ed-state-client`, `ed-event-client`, `ed-connector`) **never** import `ed-monitor` or `ed-probes`.
* **`ed-rules`** depends on stdlib only.
* **`ed-monitor`** depends on stdlib only (optional `ed-rules` adapter; optional `[otel]` extra for `OtlpSink`).
* **`ed-probes`** depends on `ed-monitor` (`emit(MetricRecord) -> None`) and optional system libraries (e.g., `psutil`).

## 3. `ed-monitor` Core

### 3.1 `MetricRecord` Data-Shape

All observations normalize at the producer boundary into a single flat, immutable dataclass:

```python
@dataclass(frozen=True)
class MetricRecord:
    timestamp_ns: int
    source: str
    kind: str
    name: str
    value: float | int | bool
    detail: str | None = None
```

| Field | Type | Purpose |
| :--- | :--- | :--- |
| **`timestamp_ns`** | `int` | Monotonic/wall-clock nanosecond timestamp at emission. |
| **`source`** | `str` | Producer identifier (`"<package>.<component>"`). |
| **`kind`** | `str` | `"timing"`, `"counter"`, `"gauge"`, or `"decision"`. |
| **`name`** | `str` | Metric or policy name (e.g., `"apply_event_ms"`, `"vip_discount"`). |
| **`value`** | `float \| int \| bool` | Quantitative value or rule `matched` boolean. |
| **`detail`** | `str \| None` | Optional short label/context (e.g., `Decision.reason` or `event_type`). |

### 3.2 `MetricRecord` Invariants (Enforced in `__post_init__`)

| ID | Rule |
| :--- | :--- |
| **`INV-MON-KIND-01`** | `kind` must be one of `"timing"`, `"counter"`, `"gauge"`, `"decision"`. |
| **`INV-MON-VAL-01`** | `value` must be a scalar (`int \| float \| bool`), never `dict`, `list`, `str`, or `None`; `float` values must be finite (no `NaN`/`Inf`). |
| **`INV-MON-VAL-02`** | `"decision"` requires `bool`; `"timing"`, `"counter"`, and `"gauge"` require `int \| float` and **not** `bool`. |
| **`INV-MON-ID-01`** | `source` and `name` must be non-empty strings; `timestamp_ns` must be `> 0`. |

### 3.3 `MonitorBus` & Sinks

* **`emit(record: MetricRecord) -> None`:** Single entry point for all producers.
* **Synchronous Fan-Out (Default):** Iterates over attached sinks in-process.
* **Bounded Non-Blocking Queue (Optional):** Isolates slow I/O sinks (e.g., `OtlpSink`) behind a single bounded, drop-oldest queue so monitoring never back-pressures the live pipeline.
* **Filtered Subscriptions:** `bus.subscribe(sink, kinds={"decision"})` allows sinks to filter by `kind`.

| Sink | Purpose | Mechanism |
| :--- | :--- | :--- |
| **`ConsoleSink`** | Live terminal output in dev. | Formats `MetricRecord` to one compact line on `stderr`/`stdout`. |
| **`JsonlSink`** | Offline structured log. | Appends `json.dumps(asdict(record))` per line to `.jsonl`. |
| **`RecordingSink`** | Unit/integration test assertions. | Stores `list[MetricRecord]` in memory with helpers like `by_kind(...)`. |
| **`OtlpSink`** *(optional `[otel]`)* | External dashboards (e.g., Grafana). | Maps `MetricRecord` to OTel SDK `Counter`/`Histogram`/`Gauge` (`value` = metric, `source`/`name`/`detail` = attributes). |

## 4. `ed-probes` (Instrumentation Producers)

`ed-probes` is decoupled from `ed-monitor` core and supplies `MetricRecord`s via `monitor.emit(...)`:

* **Boundary Timers:** Wrap `ed-telemetry` SSE reads and `ed-state-client` `apply(event)` calls at `ed-app` startup (`sse_ingest_ms`, `apply_event_ms`).
* **Background Probes:** `LoopLagProbe` (`loop_lag_ms`), `ResourceProbe` (`rss_mb`, `cpu_pct`, `open_fds`, `queue_depth`).

## 5. `ed-rules` (Declarative Rule Engine)

`ed-rules` remains pure-CPU, zero-I/O, and stdlib-only:

* **Core Types:** `Decision(policy, matched, reason)`, `RuleTable`, `RuleTableBuilder`, `evaluate_rules(...)`, and `DecisionObserver.on_decision(decision: Decision) -> None`.
* **Adapter:** `ed-monitor` provides a thin `DecisionObserver` adapter that converts `Decision` -> `MetricRecord(kind="decision", name=decision.policy, value=decision.matched, detail=decision.reason)`.

### `ed-rules` Invariants

| ID | Rule |
| :--- | :--- |
| **`INV-RUL-NS-01`** | `namespace` must be a non-empty snake_case identifier. |
| **`INV-RUL-ID-01`** | Rule `id`s must be unique within a `RuleTable`. |
| **`INV-RUL-FN-01`** | Predicates (`when`) must be synchronous, pure callables (no coroutines, no I/O). |
| **`INV-RUL-IMM-01`** | `RuleTable` and `Decision` are immutable after construction. |
| **`INV-RUL-HEX-01`** | Core `ed-rules` never imports `ed-monitor` or any I/O library. |
| **`INV-RUL-HEX-02`** | Package-local rules live in `core/domain/policies.py` and never call observers directly. |
| **`INV-RUL-TOG-01`** | Disabled rules are skipped cleanly without emitting `Decision`s. |
| **`INV-RUL-TOG-02`** | Observer failures never crash `evaluate_rules(...)`. |
