---
title: "RFC 0010: Declarative Rule Engine Architecture (ed-rules)"
tags: ["rfc", "architecture", "ed-rules", "declarative-rules", "decision-observer"]
created_at: "2026-12-22"
last_updated_at: "2026-12-22"
status: "draft"
---

# RFC 0010: Declarative Rule Engine Architecture (`ed-rules`)

## 1. Context & Problem Statement

As the `ed-*` package fleet matures toward a formal end-product application (`ed-app`), policy and gating logic (such as EDDN dispatch eligibility in `ed-connector`, or gameplay/exobiology alerts in `ed-app`) should not be buried in opaque `if/else` branches.

We need a lightweight, reusable Python library (`ed-rules`) that lets any `ed-*` package:

1. Declare domain-specific **Declarative Rule Tables** programmatically with fail-fast invariant enforcement.
2. Evaluate those rules deterministically against in-memory state/events.
3. Emit structured `Decision(policy, matched, reason)` records to an optional observer port (implemented by `ed-monitor`, see RFC 0011).

## 2. Architectural Boundary & Zero-I/O Invariant

`ed-rules` is strictly **zero-I/O** and depends only on the Python standard library.

* **What "Zero-I/O" Means:** `ed-rules` performs **no network calls, no filesystem reads or writes, no database queries, no subprocess calls, and no external side effects** during rule declaration or evaluation. It operates strictly on in-memory Python objects passed by the caller.
* **Why It Matters:** Zero-I/O guarantees sub-millisecond evaluation, deterministic replay, thread-safety, and trivial unit testing without mocks.
* **Dependency Rule:** Any `ed-*` library (`ed-connector`, `ed-state-client`, `ed-app`) may depend on `ed-rules`. `ed-rules` never depends on `ed-monitor` or any transport/storage library.

## 3. Core Domain Model, Builder & Workflow

### 3.1 Core Types & Facade

* **`Decision`:** Frozen dataclass `(policy: str, matched: bool, reason: str)`.
* **`Rule`:** Declarative rule definition `(id: str, reason: str, when: Callable[..., bool], priority: int = 0, tags: tuple[str, ...] = (), enabled: bool = True)`. Each `Rule`'s `when(context) -> bool` predicate holds the evaluation logic; no separate evaluator class is required.
* **`RuleTable`:** Immutable, validated collection of `Rule` objects scoped to a `namespace` (e.g., `"ed_connector.eddn"`).
* **`RuleTableBuilder`:** Fluent construction utility in `ed-rules` (`RuleTableBuilder(namespace=...).add(...).build()`) that validates invariants at construction/import time and produces a frozen `RuleTable`.
* **`EvaluationReport`:** Immutable batch result `(source: str, decisions: tuple[Decision, ...], elapsed_ms: float)`.
* **`DecisionObserver` (Protocol) & `NullObserver`:** Minimal driven port (`on_decisions(report: EvaluationReport) -> None`). Omitting `observer` defaults to `NullObserver` (a pure `pass` no-op with zero bus/logging overhead).
* **`ed_rules.testing`:** Reusable test helpers (`assert_valid_rule_table(table, sample_context)`, `RecordingObserver`) so every `ed-*` package's `pytest` suite can verify its own rule tables in one line.

### 3.2 Construction-Time Invariants (Fail-Fast)

`Rule.__post_init__` and `RuleTableBuilder.build()` enforce the following invariants at import/startup (raising `RuleTableError` on violation):

1. **Non-empty `namespace` & unique `id`:** Every `RuleTable` must declare a package-prefixed `namespace` (e.g., `ed_connector.eddn`); rule IDs are automatically qualified as `<namespace>.<id>` (e.g., `ed_connector.eddn.live_galaxy_only`), preventing cross-package collisions without a global registry while remaining human-readable and deterministic across replays.
2. **Non-empty `reason`:** Every rule must declare a non-empty audit reason string.
3. **Valid synchronous predicate:** `when` must be callable and non-coroutine (sync-only).
4. **Immutability:** Once built, a `RuleTable` is frozen and cannot be mutated at runtime.

### 3.3 Package Integration Workflow & Hexagonal Placement

1. **Add Dependency:** Add `ed-rules` as a runtime dependency to the target `ed-*` package.
2. **Declare Rule Table:** Use `RuleTableBuilder(namespace=...)` inside the owning `ed-*` package to programmatically declare and validate its domain-specific rule table.
3. **Evaluate at Use-Case Checkpoints:** Invoke `table.evaluate(context, observer=...)` inside **`core/application/` Use Cases** (or `core/domain/` policy services) at explicit decision checkpoints—for example, immediately before calling a driven port (`ed-transport`). Driving/driven adapters do not own rules; they pass inputs into Use Cases, which evaluate the table, notify `DecisionObserver`, and act on the returned `list[Decision]`.

### 3.4 Toggling Rules vs. Monitoring

* **Monitoring (`DecisionObserver`):** Commonly toggled on/off at the composition root by swapping `ed-monitor`'s `MonitorBus` for `NullObserver` when observability is not needed.
* **Rules (`RuleTable`):** Core gating rules (e.g., blocking beta saves from EDDN) remain always-on for correctness; optional/advisory rule tables (alerts, debug checks) can be toggled via config or `Rule(enabled=False)`.

## 4. Rule Table Ownership, Properties & Boundaries

Each `ed-*` package that makes policy or gating decisions owns and declares its own `RuleTable` locally (packages without policy branching, such as `ed-models`, do not need one). A single shared `DecisionObserver` (from `ed-monitor`, RFC 0011) is injected at the composition root (`ed-app`) to observe all tables.

### 4.1 Generalized Properties of a Rule Table

| Property | Required | Purpose | Example |
| :--- | :--- | :--- | :--- |
| **`id` (`policy`)** | Yes | Stable, unique identifier qualified by `RuleTable.namespace`. | `"ed_connector.eddn.live_galaxy_only"` |
| **`reason`** | Yes | Deterministic, human-readable audit string emitted in `Decision.reason`. | `"live_galaxy_mode"` |
| **`when`** | Yes | Pure predicate `(context) -> bool` inspecting only in-memory inputs. | `lambda ctx: ctx.is_live and not ctx.is_beta` |
| **`priority`** | No | Explicit evaluation order when deterministic ordering matters. | `10` |
| **`tags` / `category`** | No | Grouping metadata for filtering in monitors and dashboards. | `("dispatch", "eddn")` |
| **`enabled`** | No | Static toggle to disable a rule without deleting its definition. | `True` |

### 4.2 Scope Boundaries (What Does NOT Belong in a Rule Table)

* **No Side Effects:** `when` predicates must never perform HTTP requests, file writes, state mutations, logging, sleeps, or secret lookups.
* **Decide vs. Act Separation:** Rules only *decide* (`matched: True | False`); the calling `ed-*` use case *acts* on the returned `Decision` objects.

## 5. Related RFCs

* **RFC 0011 (`architecture/rfcs/0011_ed_monitor_observability_harness_architecture.md`):** Defines `ed-monitor`, which implements `ed-rules`'s `DecisionObserver` port alongside multi-stage stream correlation, SLI metrics, resource efficiency probes, and opt-in profiling.

## 6. Open Questions for Review

1. Should `ed-rules` remain strictly synchronous and pure-CPU (recommended for deterministic, sub-millisecond evaluation), or also support `async def` predicates?
2. Should `ed-rules` be scaffolded first as a standalone repository (`mnaatjes/ed-rules`) before `ed-monitor` (`mnaatjes/ed-monitor`)?
