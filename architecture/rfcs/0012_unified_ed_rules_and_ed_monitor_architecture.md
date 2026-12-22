---
title: "RFC 0012: Unified Architecture for ed-rules and ed-monitor"
tags: ["rfc", "architecture", "ed-rules", "ed-monitor", "observability", "sinks"]
created_at: "2026-12-22"
last_updated_at: "2026-12-22"
status: "draft"
---

# RFC 0012: Unified Architecture for `ed-rules` and `ed-monitor`

## 1. Context & Goal

This RFC unifies and simplifies the designs introduced in **RFC 0010 (`ed-rules`)** and **RFC 0011 (`ed-monitor`)** into a single, minimal, decoupled architecture:

* **`ed-rules`** answers *"what should happen?"* using pure, testable rule tables that return `Decision` objects.
* **`ed-monitor`** answers *"is the system healthy, fast, and doing what we expect?"* using lightweight boundary taps and pluggable sinks.

To avoid nested DTOs, unwrapping logic, and redundant event buses, both packages share **One Data-Shape**, **One Reporting Interface**, and **One Bus**.

## 2. Unified Architecture & Dependency Rules

```mermaid
flowchart LR
    subgraph App["Composition Root (ed-app / Test Harness)"]
        MON["ed-monitor (MonitorBus)"]
        SINKS["Sinks: Console | Jsonl | Recording | Otlp"]
        MON --> SINKS
    end

    subgraph Pipeline["ed-* Runtime Pipeline (Zero Dependency on ed-monitor)"]
        TEL["ed-telemetry"]
        SC["ed-state-client / ed-event-client"]
        RULES["ed-rules (evaluate_rules + DecisionObserver)"]
        TEL --> SC --> RULES
    end

    TEL -. "Boundary timer tap" .-> MON
    SC -. "Boundary wrapper / read-only listener" .-> MON
    RULES -. "Injected DecisionObserver" .-> MON
```

* Leaf `ed-*` packages (`ed-telemetry`, `ed-state-client`, `ed-event-client`, `ed-connector`) **never** import `ed-monitor`.
* **`ed-rules`** is pure-CPU, zero-I/O, stdlib-only, and defines only the `DecisionObserver` protocol.
* **`ed-monitor`** depends on `ed-rules` (to implement `DecisionObserver`) and stdlib only.
* **`ed-app`** wires `ed-monitor` at startup via one-way boundary taps.

## 3. One Data-Shape (`MetricRecord`)

All observations—rule decisions, latency timers, resource gauges, and event counters—normalize at the **producer tap boundary** into a single flat, immutable `MetricRecord` dataclass. Downstream sinks never unwrap nested DTOs.

| Field | Type | Purpose |
| :--- | :--- | :--- |
| **`timestamp_ns`** | `int` | Monotonic/wall-clock nanosecond timestamp at emission. |
| **`source`** | `str` | Producer identifier (`"<package>.<component>"`, e.g., `"ed_state_client"`, `"ed_rules.ed_connector"`). |
| **`kind`** | `str` | Observation category: `"timing"`, `"counter"`, `"gauge"`, or `"decision"`. |
| **`name`** | `str` | Metric or policy name (e.g., `"apply_event_ms"`, `"vip_discount"`). |
| **`value`** | `float \| int \| bool` | Duration in ms, count, gauge reading, or rule `matched` boolean. |
| **`detail`** | `str \| None` | Optional short context (e.g., `Decision.reason` or `event_type`). |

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

## 4. One Reporting Interface

* **`ed-rules`** defines a single callback protocol: `DecisionObserver.on_decision(decision: Decision) -> None`. It owns **no bus**.
* **`ed-monitor`** implements `DecisionObserver`, converts each `Decision` into a flat `MetricRecord(kind="decision", name=decision.policy, value=decision.matched, detail=decision.reason)`, and forwards it to the `MonitorBus`.
* Boundary taps for `ed-telemetry` and `ed-state-client` call `monitor.emit(record)` using the exact same `MetricRecord` shape.

## 5. One Bus (`MonitorBus`)

There is **no separate `DecisionBus`**. `ed-monitor` provides a single `MonitorBus` with two operating modes:

1. **Synchronous Fan-Out (Default):** `emit(record)` iterates over attached sinks in-process. Fast in-memory sinks (`RecordingSink`, counters) execute in nanoseconds with zero queueing overhead.
2. **Bounded Non-Blocking Queue (Optional for Slow Sinks):** When a slow I/O or network sink (e.g., `OtlpSink`) is attached, `MonitorBus` isolates it behind a single bounded, drop-oldest queue so monitoring never back-pressures the live `ed-telemetry` pipeline.
3. **Filtered Subscriptions:** Consumers that only care about specific categories (e.g., decisions only) subscribe with a `kinds` filter (`bus.subscribe(sink, kinds={"decision"})`).

## 6. Decoupled Boundary Observation

`ed-telemetry`, `ed-state-client`, and `ed-event-client` remain strictly decoupled from `ed-monitor`:

* **`ed-telemetry`:** `ed-app` wraps the SSE consumer loop with `time.perf_counter_ns()` and emits `MetricRecord(kind="timing", name="sse_ingest_ms", ...)` and sequence-gap counters.
* **`ed-state-client` / `ed-event-client`:** `ed-app` either wraps `state_client.apply(event)` with a timer or attaches a read-only listener to the client's public subscription hook. The listener only records `duration_ms` and `event_type` into `ed-monitor`—it never copies full `GameState` DTOs and never publishes metrics onto the client's domain event bus.

## 7. Recommended Sinks

| Sink | What It Is | How It Works |
| :--- | :--- | :--- |
| **`ConsoleSink`** | Live human-readable terminal logger for local development. | Formats each `MetricRecord` into a single compact line (timestamp, source, name, value, detail) and writes to `stderr` or `stdout`. |
| **`JsonlSink`** | Append-only structured file sink for offline analysis. | Serializes each `MetricRecord` via `json.dumps(asdict(record))` and appends one JSON object per line to a configured `.jsonl` file. |
| **`RecordingSink`** | In-memory list sink for unit and integration tests. | Appends `MetricRecord` instances to an internal `list[MetricRecord]` and exposes helper filters (e.g., `by_kind("decision")`) for test assertions. |
| **`OtlpSink`** *(optional `[otel]` extra)* | OpenTelemetry exporter for production dashboards. | Maps `MetricRecord` (`timing`, `counter`, `gauge`) to OTLP histograms/counters and flushes batches asynchronously behind the bounded queue. |

## 8. Related RFCs

* **RFC 0010 (`architecture/rfcs/0010_ed_rules_declarative_engine_architecture.md`):** Detailed `ed-rules` domain model and invariants.
* **RFC 0011 (`architecture/rfcs/0011_ed_monitor_observability_harness_architecture.md`):** Initial `ed-monitor` capability mapping.
