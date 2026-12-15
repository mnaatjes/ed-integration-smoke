---
title: "Note 0016: Pre-Generation & Static Analysis — Structural & Invariant Considerations"
tags: ["notes", "architecture", "static-analysis", "pre-generation", "ed-state-client", "invariants"]
created_at: "2026-12-14"
last_updated_at: "2026-12-14"
---

# Note 0016: Pre-Generation & Static Analysis — Structural & Invariant Considerations

## 1. Plain-Language Definition

A **Pre-Generation / Static Analysis Pass** is the opening step of a build-time pipeline. It inspects source code and type definitions **without executing runtime application logic** to extract exact facts.

- **Static Analysis:** Reading Python files or ASTs (Abstract Syntax Trees — the structured syntax map Python builds before running code) to list every class, field, type annotation, and inheritance link.
- **Pre-Generation:** Turning those extracted facts into clean, normalized intermediate data *before* any files, tables, or code are generated.

In `ed-state-client`, this pass answers factual questions like: *"Which of the 287 `ed-models` event classes contain a `StarSystem` field?"* or *"Which state flags are mutually exclusive?"*

---

## 2. Structural Considerations

```mermaid
flowchart LR
    A["Installed ed-models Source / Types"] --> B["AST / Type Reflection"]
    B --> C["Normalized In-Memory Catalog"]
    C --> D["Mutual-Exclusivity & Coverage Checks"]
    C --> E["Downstream Artifact Generation"]
```

1. **AST / Reflection Over Regex:**
   - Always use Python's `ast` module or `dataclasses.fields()` / `typing.get_type_hints()` rather than fragile regular expressions.
2. **Pure Read-Only Inspection:**
   - The analysis pass must never execute side effects (no disk writes, no database connections, no network calls). It takes a module/path in and returns an immutable data structure out.
3. **Strict Fail-Fast Validation:**
   - If an upstream class has an unexpected structure, missing annotation, or unrecognized base class, the pass must raise a clear error immediately rather than silently skipping it.

---

## 3. Core Invariants (Non-Negotiable Rules)

| Invariant | Plain-English Rule | How It Protects `ed-state-client` |
| :--- | :--- | :--- |
| **Completeness** | Every public event dataclass in `ed-models` must be discovered and accounted for. | Prevents newly added game events from being silently ignored. |
| **Side-Effect Free** | Running the analysis pass must not import or trigger runtime clients, I/O, or global state. | Keeps pre-generation safe, fast (milliseconds), and runnable in any CI container. |
| **Type Fidelity** | Optional vs. required fields (`T \| None` vs. `T`) must be preserved accurately. | Prevents reducers from crashing on `None` values or overwriting valid state with missing fields. |
| **Mutual-Exclusivity Verification** | Contradictory states (e.g., `DOCKED` and `IN_SUPERCRUISE`, or `ON_FOOT` and `IN_SRV`) must be explicitly modeled and checked. | Guarantees impossible game states cannot exist in the projected state snapshot. |
| **Zero Silent Fallbacks** | Unparseable types or unmapped fields must be surfaced explicitly in reports or fail the check. | Eliminates hidden blind spots during release upgrades. |

---

## 4. Static Analysis vs. Runtime Testing

Both are needed, and each catches different bugs:

- **Static Analysis (Pre-Generation):** Catches *structural* problems instantly before a single event is played — missing event handlers, renamed fields, broken types, or unmapped properties.
- **Runtime / Empirical Testing (`ed-integration-smoke`):** Catches *behavioral* problems during real gameplay — unexpected event ordering, timing delays, or Frontier edge cases not visible in static types alone.

---

## 5. Related Documents

- [Note 0014: Schema-Driven Development](0014_schema_driven_development_invariants.md)
- [Note 0015: Build-Time Derivation Pipelines](0015_build_time_derivation_pipelines_invariants.md)
- [Derivation Architecture Glossary](../reference/derivation_architecture_glossary.md)
- [RFC 0004: `ed-state-client` Deterministic Derivation Architecture](../rfcs/0004_ed_state_client_deterministic_derivation_architecture.md)
