---
title: "RFC 0010: Declarative Rule Engine (ed-rules) and Formal Observability Harness (ed-monitor)"
tags: ["rfc", "architecture", "ed-rules", "ed-monitor", "observability", "decision-bus"]
created_at: "2026-12-22"
last_updated_at: "2026-12-22"
status: "draft"
---

# RFC 0010: Declarative Rule Engine (`ed-rules`) and Formal Observability Harness (`ed-monitor`)

## 1. Context & Problem Statement

As the `ed-*` package fleet matures toward a formal end-product application (`ed-app`), two cross-cutting needs emerge:

1. **Explainable Business-Logic Evaluation:** Dispatch gating (`ed-connector`), gameplay alerts, and workflow triggers should not be buried in opaque `if/else` branches. They need a reusable, declarative rule table pattern that produces structured `Decision(policy, matched, reason)` records.
2. **Formal Execution & Business-Logic Monitoring:** `ed-integration-smoke` is a development-level prototyping and scratch repository. Production and CI verification require a first-class, reusable observability harness capable of monitoring `Decision` outcomes, raw `ed-telemetry` streams, hydrated `ed-state-client` deltas, event-loop health, SLI metrics, resource efficiency, and opt-in profiling—without bloating leaf `ed-*` libraries.

## 2. Proposed Two-Package Architecture

Split the concerns along a strict hexagonal port/adapter boundary:

* **`ed-rules` (Zero-I/O Rule Engine & Port):** Pure Python library (standard library only) providing declarative rule table evaluation and the `DecisionObserver` driven port.
* **`ed-monitor` (Formal Observability & Efficiency Harness):** Stateful observability package implementing `DecisionObserver` via a non-blocking in-process `MonitorBus` / `DecisionBus`, stream taps, SLI/resource probes, opt-in profilers, and pluggable sinks.

```mermaid
flowchart LR
    subgraph Composition["Composition Root (ed-app / Test Harness)"]
        BUS["ed-monitor: MonitorBus / DecisionBus"]
        SINKS["Sinks: JsonlSink | ConsoleSink | Metrics | OtlpSink"]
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

* Leaf `ed-*` libraries (`ed-connector`, `ed-state-client`, etc.) may depend on **`ed-rules`** to declare and evaluate package-specific `RULES` tables.
* Leaf `ed-*` libraries **never** depend on `ed-monitor`.
* **`ed-monitor`** depends on `ed-rules` (to implement `DecisionObserver`).
* **`ed-app`** (the composition root) instantiates `ed-monitor`'s bus, attaches desired subscribers/probes, and injects it into `ed-*` facades at startup.

## 3. `ed-rules` Package Proposal

`ed-rules` is a zero-I/O, deterministic library with zero third-party runtime dependencies.

### 3.1 Core Domain Model & Facade

* **`Decision`:** Frozen dataclass `(policy: str, matched: bool, reason: str)`.
* **`Rule`:** Declarative rule definition `(id: str, reason: str, when: Callable[..., bool])`.
* **`EvaluationReport`:** Immutable batch result `(source: str, decisions: tuple[Decision, ...], elapsed_ms: float)`.
* **`evaluate_rules(context, rules, *, source, observer=NullObserver()) -> list[Decision]`:** Evaluates a package-local rule table, records execution timing, notifies `observer`, and returns the `Decision` list.
* **`DecisionObserver` (Protocol) & `NullObserver`:** Minimal driven port (`on_decisions(report: EvaluationReport) -> None`) so callers pay zero overhead when no monitor is attached.

### 3.2 Rule Table Ownership

Rule tables are domain-specific and are declared inside the owning `ed-*` package rather than centralized in `ed-rules`:

* `ed-connector`: Dispatch eligibility rules (e.g., `eddn_live_galaxy_only`, `inara_credentials_present`, `rate_limit_budget_ok`).
* `ed-app`: Gameplay alerts, exobiology value thresholds, fuel/route triggers.

## 4. `ed-monitor` Package Proposal

`ed-monitor` provides a formal, correlated observability harness for both live runtime monitoring and deterministic replay/regression verification.

### 4.1 Multi-Stage Stream Correlation

Tagging records with the telemetry `event_id` (propagated via `contextvars.ContextVar`) enables a single unified trace across the pipeline:

| Observed Stage | Captured Data | Attachment Mechanism |
| :--- | :--- | :--- |
| **`ed-telemetry` stream** | Raw SSE payloads, arrival timestamps, sequence gaps, ingest latency. | Pass-through tap wrapping the SSE consumer at composition time. |
| **`ed-state-client` hydration** | Hydrated `ed-models` events, `GameState` before/after deltas, reduction duration (ms). | Pass-through tap around `state_client.apply(event)` or state-change callback. |
| **`ed-rules` decisions** | `Decision(policy, matched, reason)` batches and rule evaluation duration (ms). | Injected via `ed-rules`'s `DecisionObserver` protocol. |

### 4.2 Capability Mapping & Overhead Guardrails

`ed-monitor` separates **always-on lightweight telemetry** from **opt-in heavy profiling** via optional `pyproject.toml` extras (`ed-monitor[profile]`, `ed-monitor[otel]`):

| Capability | Implementation Mechanism | Overhead Profile |
| :--- | :--- | :--- |
| **Event-Loop & Context Tracking** | `contextvars.ContextVar` for `event_id` / `correlation_id` propagation across `asyncio` tasks; periodic loop-lag probe detecting accidental blocking calls. | Always-on (negligible) |
| **SLI Outcome Metrics** | In-process counters and latency histograms (ingest-to-dispatch p95/p99, rule match/error rates, dropped-event ratio) evaluated against configurable SLI budgets. | Always-on (negligible) |
| **Resource Efficiency** | Periodic sampler for RSS memory, CPU %, open file descriptors, and internal queue depths (`resource` stdlib / optional `psutil`). | Always-on (low, configurable interval) |
| **Sampling Profilers** | Opt-in wrapper/controller for statistical CPU/memory profilers (`py-spy`, `yappi`, `tracemalloc`) toggled via CLI flag or threshold trigger. | Opt-in only (`[profile]` extra; zero cost when off) |
| **Instrumentation Data** | Unified structured `MonitorRecord` envelope with pluggable sinks: `JsonlSink` (offline analysis), `ConsoleSink` (live dev), `RecordingSink` (assertions/replay), and optional `OtlpSink` (`[otel]` extra). | Pluggable at composition root |

### 4.3 Core Design Guardrail

* **`ed-monitor` core** depends only on the Python standard library and `ed-rules`.
* Heavy backends (`psutil`, `opentelemetry-sdk`, profilers) are strictly gated behind optional extras so `ed-app` only ships what is explicitly enabled.

## 5. Open Questions for Review

1. Should `ed-rules` support async rule predicates (`async def when(...)`), or remain strictly synchronous and pure-CPU (recommended for deterministic, sub-millisecond evaluation)?
2. Should `ed-monitor`'s `MonitorBus` default to synchronous non-blocking fan-out with a bounded drop-oldest queue for slow sinks?
3. Should `ed-rules` be scaffolded first as a standalone repository (`mnaatjes/ed-rules`) before `ed-monitor` (`mnaatjes/ed-monitor`)?
