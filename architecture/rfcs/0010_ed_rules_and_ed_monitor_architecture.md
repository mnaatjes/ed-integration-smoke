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

1. Declare domain-specific **Declarative Rule Tables** programmatically.
2. Evaluate those rules deterministically against in-memory state/events.
3. Emit structured `Decision(policy, matched, reason)` records to an optional observer port (implemented by `ed-monitor`, see RFC 0011).

## 2. Architectural Boundary & Zero-I/O Invariant

`ed-rules` is strictly **zero-I/O** and depends only on the Python standard library.

* **What "Zero-I/O" Means:** `ed-rules` performs **no network calls, no filesystem reads or writes, no database queries, no subprocess calls, and no external side effects** during rule declaration or evaluation. It operates strictly on in-memory Python objects passed by the caller.
* **Why It Matters:** Zero-I/O guarantees sub-millisecond evaluation, deterministic replay, thread-safety, and trivial unit testing without mocks.
* **Dependency Rule:** Any `ed-*` library (`ed-connector`, `ed-state-client`, `ed-app`) may depend on `ed-rules`. `ed-rules` never depends on `ed-monitor` or any transport/storage library.

## 3. Core Domain Model & Workflow

### 3.1 Core Types & Facade

* **`Decision`:** Frozen dataclass `(policy: str, matched: bool, reason: str)`.
* **`Rule`:** Declarative rule definition `(id: str, reason: str, when: Callable[..., bool], priority: int = 0, tags: tuple[str, ...] = ())`.
* **`RuleTable`:** Immutable, validated collection of `Rule` objects (validates unique rule IDs and non-empty reasons at construction time).
* **`EvaluationReport`:** Immutable batch result `(source: str, decisions: tuple[Decision, ...], elapsed_ms: float)`.
* **`DecisionObserver` (Protocol) & `NullObserver`:** Minimal driven port (`on_decisions(report: EvaluationReport) -> None`) so callers pay zero overhead when no monitor is attached.

### 3.2 Package Integration Workflow

1. **Add Dependency:** Add `ed-rules` as a runtime dependency to the target `ed-*` package.
2. **Declare Rule Table:** Use `ed-rules` constructors (`Rule`, `RuleTable`) inside the owning `ed-*` package to programmatically build and validate its domain-specific rule table.
3. **Evaluate at Decision Points:** Call `table.evaluate(context, source=..., observer=...)` inside the package's logic. The package acts on the returned `list[Decision]` while `ed-rules` automatically notifies the injected `DecisionObserver`.

## 4. Rule Table Ownership, Properties & Boundaries

Each `ed-*` package that makes policy or gating decisions owns and declares its own `RuleTable` locally (packages without policy branching, such as `ed-models`, do not need one). A single shared `DecisionObserver` (from `ed-monitor`, RFC 0011) is injected at the composition root (`ed-app`) to observe all tables.

### 4.1 Generalized Properties of a Rule Table

| Property | Required | Purpose | Example |
| :--- | :--- | :--- | :--- |
| **`id` (`policy`)** | Yes | Stable, unique machine-readable identifier for the rule. | `"eddn_live_galaxy_only"` |
| **`reason`** | Yes | Deterministic, human-readable audit string emitted in `Decision.reason`. | `"live_galaxy_mode"` |
| **`when`** | Yes | Pure predicate `(context) -> bool` inspecting only in-memory inputs. | `lambda ctx: ctx.is_live and not ctx.is_beta` |
| **`priority`** | No | Explicit evaluation order when deterministic ordering matters. | `10` |
| **`tags` / `category`** | No | Grouping metadata for filtering in monitors and dashboards. | `("dispatch", "eddn")` |
| **`enabled`** | No | Static toggle to disable a rule without deleting its definition. | `True` |

### 4.2 Scope Boundaries (What Does NOT Belong in a Rule Table)

* **No Side Effects:** `when` predicates must never perform HTTP requests, file writes, state mutations, logging, sleeps, or secret lookups.
* **Decide vs. Act Separation:** Rules only *decide* (`matched: True | False`); the calling `ed-*` service *acts* on the returned `Decision` objects.

## 5. Related RFCs

* **RFC 0011 (`architecture/rfcs/0011_ed_monitor_observability_harness_architecture.md`):** Defines `ed-monitor`, which implements `ed-rules`'s `DecisionObserver` port alongside multi-stage stream correlation, SLI metrics, resource efficiency probes, and opt-in profiling.

## 6. Open Questions for Review

1. Should `ed-rules` remain strictly synchronous and pure-CPU (recommended for deterministic, sub-millisecond evaluation), or also support `async def` predicates?
2. Should `ed-rules` be scaffolded first as a standalone repository (`mnaatjes/ed-rules`) before `ed-monitor` (`mnaatjes/ed-monitor`)?
