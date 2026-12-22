---
title: "RFC 0011: Formal Observability and Efficiency Harness Architecture (ed-monitor)"
tags: ["rfc", "architecture", "ed-monitor", "observability", "decision-bus", "sli", "profiling"]
created_at: "2026-12-22"
last_updated_at: "2026-12-22"
status: "draft"
---

# RFC 0011: Formal Observability and Efficiency Harness Architecture (`ed-monitor`)

## 1. Context & Problem Statement

`ed-integration-smoke` is a development-level prototyping and scratch repository. Production deployments (`ed-app`) and formal CI verification require a first-class, reusable observability harness (`ed-monitor`) capable of:

1. Implementing the `DecisionObserver` port defined in **`ed-rules` (RFC 0010)** via an in-process `MonitorBus` / `DecisionBus`.
2. Correlating raw `ed-telemetry` SSE streams, hydrated `ed-state-client` deltas, and `ed-rules` `Decision` outcomes on a single timeline.
3. Harnessing event-loop and context tracking, SLI outcome metrics, resource efficiency sampling, opt-in sampling profilers, and structured instrumentation sinks—without coupling leaf `ed-*` libraries to monitoring backends.

## 2. Architectural Placement & Dependency Inversion

```mermaid
flowchart LR
    subgraph Composition["Composition Root (ed-app / Test Harness)"]
        BUS["ed-monitor: MonitorBus / DecisionBus"]
        SINKS["Sinks: JsonlSink | ConsoleSink | RecordingSink | OtlpSink"]
        PROBES["Probes: LoopLag | ResourceSampler | Opt-in Profiler"]
        BUS --> SINKS
        PROBES --> BUS
    end

    subgraph Pipeline["ed-* Runtime Pipeline (Zero Dependency on ed-monitor)"]
        TEL["ed-telemetry (SSE Stream)"]
        SC["ed-state-client (Hydrated GameState)"]
        CN["ed-connector / Domain Services (Package-Local RULES)"]
        RULES["ed-rules (evaluate_rules + DecisionObserver Port)"]
        TEL --> SC --> CN
        CN --> RULES
    end

    TEL -. "Pass-through tap (event_id)" .-> BUS
    SC -. "State delta tap (event_id)" .-> BUS
    RULES -. "Injected DecisionObserver" .-> BUS
```

### Dependency Rules

* Leaf `ed-*` libraries (`ed-telemetry`, `ed-state-client`, `ed-translator`, `ed-connector`) **never** depend on `ed-monitor`.
* **`ed-monitor`** depends on **`ed-rules`** (to implement `DecisionObserver`).
* **`ed-app`** (the composition root) instantiates `ed-monitor`'s `MonitorBus`, attaches configured sinks and probes, and injects it into `ed-*` facades at startup.

## 3. Multi-Stage Stream Correlation

Tagging emitted records with the telemetry `event_id` (propagated across `asyncio` tasks via `contextvars.ContextVar`) enables a single unified trace from raw ingest to rule evaluation:

| Observed Stage | Captured Data | Attachment Mechanism |
| :--- | :--- | :--- |
| **`ed-telemetry` stream** | Raw SSE payloads, arrival timestamps, sequence gaps, ingest latency. | Pass-through tap wrapping the SSE consumer at composition time. |
| **`ed-state-client` hydration** | Hydrated `ed-models` events, `GameState` before/after deltas, reduction duration (ms). | Pass-through tap around `state_client.apply(event)` or state-change callback. |
| **`ed-rules` decisions** | `Decision(policy, matched, reason)` batches and rule evaluation duration (ms). | Injected via `ed-rules`'s `DecisionObserver` protocol. |

### 3.1 Canonical `MonitorRecord` Envelope

All tapped streams, `Decision` emissions, and internal probes normalize into a single immutable `MonitorRecord` dataclass so downstream sinks, live graphing displays, and middleware calculators consume one predictable schema:

| Field | Type | Derivation & Fixed Rules |
| :--- | :--- | :--- |
| **`timestamp_ns`** | `int` | Monotonic/wall-clock nanosecond timestamp at emission. |
| **`source`** | `str` | Explicit dot-delimited producer identifier (`"<package>.<component>"`, e.g., `"ed_telemetry.sse"`, `"ed_state_client.reduce"`, `"ed_rules.ed_connector"`, `"ed_monitor.loop_lag"`), configured when attaching the tap, observer, or probe. |
| **`kind`** | `MonitorKind` (`StrEnum`) | Fixed 5-value taxonomy: `"telemetry"`, `"state_delta"`, `"decision"`, `"metric"`, `"profile"`. |
| **`correlation_id`** | `str \| None` | Derived from the triggering `ed-telemetry` `event_id` and propagated across `asyncio` tasks via `contextvars.ContextVar` (`None` for unattached background probes). |
| **`subject_id`** | `str` | Emission's own identity: `event_id` (`telemetry`), `<event_type>` (`state_delta`), `<namespace>.<rule_id>` (`decision`), or `ed_monitor.<probe>.<metric>` (`metric` / `profile`, e.g., `ed_monitor.loop_lag.p95_ms`). |
| **`payload`** | `Mapping[str, Any]` | Structured, JSON-serializable values ready for graphing, SLI aggregation, or JSONL export. |

**Storage Boundary:** `ed-monitor` does **not** own general-purpose database or corpus storage; it decouples observation from persistence by emitting `MonitorRecord`s to pluggable sinks (`ConsoleSink`, `JsonlSink`, `RecordingSink`, optional `OtlpSink`).

## 4. Capability Mapping & Overhead Guardrails

`ed-monitor` separates **always-on lightweight telemetry** from **opt-in heavy profiling** using optional `pyproject.toml` extras (`ed-monitor[profile]`, `ed-monitor[otel]`):

| Capability | Implementation Mechanism | Overhead Profile |
| :--- | :--- | :--- |
| **Event-Loop & Context Tracking** | `contextvars.ContextVar` for `event_id` / `correlation_id` propagation across `asyncio` tasks; periodic loop-lag probe detecting accidental blocking calls. | Always-on (negligible) |
| **SLI Outcome Metrics** | In-process counters and latency histograms (ingest-to-dispatch p95/p99, rule match/error rates, dropped-event ratio) evaluated against configurable SLI budgets. | Always-on (negligible) |
| **Resource Efficiency** | Periodic sampler for RSS memory, CPU %, open file descriptors, and internal queue depths (`resource` stdlib / optional `psutil`). | Always-on (low, configurable interval) |
| **Sampling Profilers** | Opt-in wrapper/controller for statistical CPU/memory profilers (`py-spy`, `yappi`, `tracemalloc`) toggled via CLI flag or threshold trigger. | Opt-in only (`[profile]` extra; zero cost when off) |
| **Instrumentation Data** | Unified structured `MonitorRecord` envelope with pluggable sinks: `JsonlSink` (offline analysis), `ConsoleSink` (live dev), `RecordingSink` (assertions/replay), and optional `OtlpSink` (`[otel]` extra). | Pluggable at composition root |

### Core Design Guardrail

* **`ed-monitor` core** depends only on the Python standard library and `ed-rules`.
* Heavy backends (`psutil`, `opentelemetry-sdk`, profilers) are strictly gated behind optional extras so `ed-app` in production only ships what is explicitly enabled.

## 5. Related RFCs

* **RFC 0010 (`architecture/rfcs/0010_ed_rules_declarative_engine_architecture.md`):** Defines `ed-rules` (`Decision`, `RuleTable`, `evaluate_rules`, and the `DecisionObserver` port).

## 6. Open Questions for Review

1. Should `MonitorBus` default to synchronous non-blocking fan-out with a bounded drop-oldest queue for slow sinks so monitoring never back-pressures the live telemetry pipeline?
2. Should `ed-monitor` ship a standalone CLI (e.g., `ed-monitor tap --telemetry-url ...`) for live debugging and JSONL trace capture during development?
