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
* **`Rule`:** Declarative rule definition `(id: str, reason: str, when: Callable[..., bool], priority: int = 0, tags: tuple[str, ...] = (), enabled: bool = True, critical: bool = False)`. Each `Rule`'s `when(context) -> bool` predicate holds the evaluation logic; no separate evaluator class is required.
* **`RuleTable`:** Immutable, validated collection of `Rule` objects scoped to a `namespace` (e.g., `"ed_connector.eddn"`).
* **`RuleTableBuilder`:** Fluent construction utility in `ed-rules` (`RuleTableBuilder(namespace=...).add(...).build()`) that validates invariants at construction time and produces a frozen `RuleTable`.
* **`EvaluationReport`:** Immutable batch result `(source: str, decisions: tuple[Decision, ...], elapsed_ms: float)`.
* **`DecisionObserver` (Protocol) & `NullObserver`:** Minimal driven port (`on_decisions(report: EvaluationReport) -> None`). Omitting `observer` defaults to `NullObserver` (a pure `pass` no-op with zero bus/logging overhead).
* **`ed_rules.testing`:** Reusable test helpers (`assert_valid_rule_table(table, sample_context)`, `RecordingObserver`) so every `ed-*` package's `pytest` suite can verify its own rule tables in one line.

### 3.2 Consumer-Level Declaration Workflow (`core/domain/policies.py`)

Rule tables are declared as **plain Python modules** inside the consuming package (conventionally `core/domain/policies.py`)—no `scripts/` codegen or JSON/YAML serialization is required because `when` holds native Python predicates.

* **Negligible footprint:** A frozen `RuleTable` of 10–50 `Rule` dataclasses occupies only a few kilobytes of RAM and builds in microseconds.
* **Lazy-load friendly:** Wrapping the builder in `@functools.lru_cache(maxsize=1)` (or building inside a Use Case's `__init__`) ensures unused tables incur zero cost until first invoked.

**Consumer Workflow:**

1. **Define the table in `core/domain/policies.py`:** Instantiate `RuleTableBuilder(namespace=...)`, chain `.add(...)` calls for each policy, and call `.build()` to validate all invariants and return an immutable `RuleTable`.
2. **Import into `core/application/` Use Cases:** The Use Case retrieves the table (e.g., `eddn_dispatch_rules()`) and evaluates it at the pre-action checkpoint, passing its injected `DecisionObserver`.
3. **Act on `list[Decision]`:** The Use Case inspects `Decision.matched` (e.g., `all(d.matched for d in decisions)`) to proceed or skip.
4. **Verify in `tests/`:** Call `ed_rules.testing.assert_valid_rule_table(eddn_dispatch_rules(), sample_ctx)` in the package's unit test suite.

```python
# Example: src/ed_connector/core/domain/policies.py
from functools import lru_cache
from ed_rules import RuleTable, RuleTableBuilder

@lru_cache(maxsize=1)
def eddn_dispatch_rules() -> RuleTable:
    return (
        RuleTableBuilder(namespace="ed_connector.eddn")
        .add(
            id="live_galaxy_only",
            reason="live_galaxy_mode",
            when=lambda ctx: ctx.is_live and not ctx.is_beta,
            critical=True,
        )
        .add(
            id="schema_validated",
            reason="payload_valid",
            when=lambda ctx: ctx.is_valid_schema,
            critical=True,
        )
        .build()
    )
```

### 3.3 Construction-Time Invariants (Fail-Fast)

`Rule.__post_init__` and `RuleTableBuilder.build()` enforce the following invariants at construction time (raising `RuleTableError` on violation):

1. **`INV-RUL-NS-01` (Explicit Namespace Qualification):** Every `RuleTable` must declare a non-empty `namespace` (explicit string like `"ed_connector.eddn"` or Python's `__name__`—never fragile stack inspection). `namespace` is in addition to `Rule.id`; each rule's qualified policy ID becomes `<namespace>.<id>` (e.g., `ed_connector.eddn.live_galaxy_only`), preventing cross-package collisions without a global registry while remaining human-readable and deterministic.
2. **`INV-RUL-ID-01` (Unique IDs & Non-Empty Reasons):** Duplicate `id` values within a table and empty `reason` strings raise `RuleTableError`.
3. **`INV-RUL-FN-01` (Valid Synchronous Predicate):** `when` must be callable and non-coroutine (sync-only).
4. **`INV-RUL-IMM-01` (Immutability):** Once built, a `RuleTable` is frozen and cannot be mutated at runtime.

### 3.4 Hexagonal Invocation Points & Enforcement Invariants

* **Where:** `RuleTable.evaluate(context, observer=...)` is invoked strictly inside **`core/application/` Use Cases** (or `core/domain/` policy services). Driving and driven adapters (`adapters/driving/`, `adapters/driven/`) never own or evaluate business rules.
* **When:** At explicit pre-action / gating checkpoints—for example, immediately before calling a driven port (`ed-transport`) or emitting a domain alert. The Use Case evaluates the table, notifies `DecisionObserver`, and acts on the returned `list[Decision]`.
* **Enforcement Invariants:**
  * **`INV-RUL-HEX-01` (Adapter Isolation):** Enforced via `.importlinter` and `tests/architecture/test_boundaries.py`—`adapters/` modules must never import `ed_rules` or invoke `RuleTable.evaluate`.
  * **`INV-RUL-HEX-02` (Observer Injection):** Use Cases accept `decision_observer: DecisionObserver = NullObserver()` via constructor injection and never instantiate a concrete `ed-monitor` bus internally.

### 3.5 Toggle & Safety Invariants

* **`INV-RUL-TOG-01` (Observer Swap Purity):** Swapping `ed-monitor`'s `MonitorBus` for `NullObserver` must never alter `evaluate()` return values (`list[Decision]`) or application behavior. Enforced via contract tests asserting identical `Decision` outputs under `NullObserver` and `RecordingObserver`.
* **`INV-RUL-TOG-02` (Critical vs. Advisory Gating):** Rules marked `critical=True` (e.g., blocking beta saves from EDDN) **cannot** be disabled (`RuleTableError` raised if `critical=True` and `enabled=False`, and runtime disable switches skip critical rules). Only advisory (`critical=False`) rules or tables may be toggled off to conserve resources.

### 3.6 Invariant Enforcement Layers (Library vs. Consumer Repo)

| Enforcement Layer | Covered Invariants | Implementation Mode |
| :--- | :--- | :--- |
| **`ed-rules` Library (Automatic)** | `INV-RUL-NS-01`, `INV-RUL-ID-01`, `INV-RUL-FN-01`, `INV-RUL-IMM-01`, `INV-RUL-TOG-02` | Enforced directly inside `Rule.__post_init__` and `RuleTableBuilder.build()`. Any consuming `ed-*` package gets fail-fast `RuleTableError` enforcement automatically at import/build/test time without extra CI scripts. |
| **`ed_rules.testing` (Consumer `pytest`)** | `INV-RUL-TOG-01` & table validity | Shipped inside `ed-rules` (`assert_valid_rule_table`, `RecordingObserver`) and invoked by the consuming `ed-*` package's own `pytest` suite. |
| **Consuming `ed-*` Repo Gates** | `INV-RUL-HEX-01`, `INV-RUL-HEX-02` | Enforced by the consuming package's own `.importlinter` and `tests/architecture/test_boundaries.py` (scaffolded by `python-hexagonal-template`). |

## 4. Rule Table Ownership, Properties & Boundaries

Each `ed-*` package that makes policy or gating decisions owns and declares its own `RuleTable` locally (packages without policy branching, such as `ed-models`, do not need one). A single shared `DecisionObserver` (from `ed-monitor`, RFC 0011) is injected at the composition root (`ed-app`) to observe all tables.

### 4.1 Generalized Properties of a Rule Table

| Property | Required | Purpose | Example |
| :--- | :--- | :--- | :--- |
| **`id` (`policy`)** | Yes | Short local identifier, automatically qualified by `RuleTable.namespace`. | `"live_galaxy_only"` $\rightarrow$ `"ed_connector.eddn.live_galaxy_only"` |
| **`reason`** | Yes | Deterministic, human-readable audit string emitted in `Decision.reason`. | `"live_galaxy_mode"` |
| **`when`** | Yes | Pure predicate `(context) -> bool` inspecting only in-memory inputs. | `lambda ctx: ctx.is_live and not ctx.is_beta` |
| **`critical`** | No | If `True`, rule cannot be disabled via toggles (`INV-RUL-TOG-02`). | `True` |
| **`priority`** | No | Explicit evaluation order when deterministic ordering matters. | `10` |
| **`tags` / `category`** | No | Grouping metadata for filtering in monitors and dashboards. | `("dispatch", "eddn")` |
| **`enabled`** | No | Toggle for non-critical (`critical=False`) rules. | `True` |

### 4.2 Scope Boundaries (What Does NOT Belong in a Rule Table)

* **No Side Effects:** `when` predicates must never perform HTTP requests, file writes, state mutations, logging, sleeps, or secret lookups.
* **Decide vs. Act Separation:** Rules only *decide* (`matched: True | False`); the calling `ed-*` use case *acts* on the returned `Decision` objects.

## 5. Related RFCs

* **RFC 0011 (`architecture/rfcs/0011_ed_monitor_observability_harness_architecture.md`):** Defines `ed-monitor`, which implements `ed-rules`'s `DecisionObserver` port alongside multi-stage stream correlation, SLI metrics, resource efficiency probes, and opt-in profiling.

## 6. Open Questions for Review

1. Should `ed-rules` remain strictly synchronous and pure-CPU (recommended for deterministic, sub-millisecond evaluation), or also support `async def` predicates?
2. Should `ed-rules` be scaffolded first as a standalone repository (`mnaatjes/ed-rules`) before `ed-monitor` (`mnaatjes/ed-monitor`)?
