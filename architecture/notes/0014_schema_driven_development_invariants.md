---
title: "Note 0014: Schema-Driven Development — Structural & Invariant Considerations"
tags: ["notes", "architecture", "schema-driven-development", "ed-state-client", "invariants"]
created_at: "2026-12-14"
last_updated_at: "2026-12-14"
---

# Note 0014: Schema-Driven Development — Structural & Invariant Considerations

## 1. Plain-Language Definition

**Schema-Driven Development (SDD)** is the practice of treating one versioned data definition (the **upstream schema**) as the single source of truth, and deriving downstream rules, mappings, and tests from it instead of writing them from memory.

In the *Elite Dangerous* fleet:

- **Upstream Schema / Model:** `ed-schema` (raw JSON schemas) and `ed-models` (typed Python dataclasses for every game event).
- **Downstream Consumer:** `ed-state-client`, whose state reducers and mutual-exclusivity rules depend on which events exist and which fields they carry.

Without Schema-Driven Development, developers guess which events update which fields. When Frontier updates the game or `ed-models` adds a new event, reducers silently drift out of date.

---

## 2. Structural Considerations

```mermaid
flowchart LR
    A["Upstream Model (ed-models)"] -->|"Read-Only Inspection"| B["Derivation Artifacts (JSON / Tables)"]
    B -->|"Feeds Contracts & Tests"| C["Hand-Written Reducers (ed-state-client)"]
```

1. **Clear Ownership Boundary:**
   - The upstream package (`ed-models`) owns **shape**: event names, field names, and field types.
   - The downstream package (`ed-state-client`) owns **meaning**: how an event changes state and which states cannot coexist.
2. **One-Way Data Flow:**
   - Downstream packages read the upstream model as an immutable dependency. They never patch, monkey-patch, or fork upstream classes locally.
3. **Separation of Derived vs. Hand-Written Code:**
   - Derived artifacts (property-to-event matrices, field maps, state tables) live in dedicated read-only directories (`architecture/reference/data/`, `docs/reference/`, or `src/<pkg>/_generated/`).
   - Hand-written business logic (reducers, domain calculations) lives in normal `src/` modules and consumes or is verified against those artifacts.

---

## 3. Core Invariants (Non-Negotiable Rules)

| Invariant | Plain-English Rule | How It Is Enforced |
| :--- | :--- | :--- |
| **Single Source of Truth** | Every field a reducer reads must exist in the pinned `ed-models` version. | Static type checking (`mypy --strict`) + schema reflection test. |
| **Version Lock** | Derived artifacts must record the exact upstream version they were built from. | Version validator fails fast if `pyproject.toml` pin != installed `ed-models` != artifact metadata. |
| **Zero Hand Edits** | Humans never edit derived artifacts by hand; changes happen by updating the upstream model or derivation rules and re-running. | CI drift check compares freshly derived output against committed files. |
| **Explicit Coverage** | Every tracked state property must either map to a primary event or be explicitly marked `*unmapped*`. | Architecture test asserts zero silent gaps in the property matrix. |
| **Semantic Versioning Trigger** | Any upstream schema bump is a mandatory signal to re-derive downstream artifacts. | Dependency upgrade checklist + CI version-lock failure. |

---

## 4. Common Pitfalls to Avoid

- **Duplicating upstream models:** Copying dataclasses into `ed-state-client` breaks the single source of truth. Always import directly from `ed-models`.
- **Encoding game-state assumptions without evidence:** Assuming only `FSDJump` changes `StarSystem` misses `Location` and `CarrierJump`. Derive the full candidate list from the schema first.
- **Mixing derived tables and hand-written logic in one file:** Makes regeneration destructive and review diffs unreadable.

---

## 5. Related Documents

- [Note 0015: Build-Time Derivation Pipelines](0015_build_time_derivation_pipelines_invariants.md)
- [Note 0016: Pre-Generation & Static Analysis](0016_pre_generation_and_static_analysis_invariants.md)
- [Derivation Architecture Glossary](../reference/derivation_architecture_glossary.md)
- [RFC 0004: `ed-state-client` Deterministic Derivation Architecture](../rfcs/0004_ed_state_client_deterministic_derivation_architecture.md)
