---
title: "RFC 0004: Composition and Necessity of Deterministic Build-Time Derivation in `ed-state-client`"
tags: ["rfc", "architecture", "ed-state-client", "schema-driven-development", "derivation-pipeline", "static-analysis"]
created_at: "2026-12-14"
last_updated_at: "2026-12-14"
---

# RFC 0004: Composition and Necessity of Deterministic Build-Time Derivation in `ed-state-client`

## 1. Executive Summary

`ed-state-client` is responsible for turning a live stream of *Elite Dangerous* telemetry events (from `ed-event-client` / `ed-models`) into a reliable, queryable **State Projection** (current system, ship, docked status, commander mode, fuel, etc.).

Unlike a simple event forwarder, a state engine embeds deep domain knowledge about the game:

1. **Which events update which state properties** (across 287+ `ed-models` event types and 560+ properties).
2. **Which event is authoritative** when multiple events report the same property (e.g., `Location` vs. `FSDJump` vs. `CarrierJump` for `StarSystem`).
3. **Which states are mutually exclusive** (e.g., `DOCKED` vs. `IN_SUPERCRUISE`, or `IN_MAIN_SHIP` vs. `IN_SRV` vs. `ON_FOOT`).

Maintaining those mappings and exclusivity rules by hand across `ed-models` releases is error-prone and silently drifts whenever Frontier adds or alters journal events. This RFC defines **why** `ed-state-client` requires a **Schema-Driven, Build-Time Derivation Pipeline** with a **Pre-Generation Static Analysis Pass**, and **how** those pieces are composed cleanly without coupling build tooling to runtime code.

---

## 2. Why This System Is Necessary

### 2.1 The Three Failure Modes of Hand-Maintained Reducers

| Failure Mode | What Goes Wrong Without Derivation | How Build-Time Derivation Prevents It |
| :--- | :--- | :--- |
| **Silent Coverage Drift** | A new `ed-models` release adds or renames an event/field; reducers keep passing old unit tests while missing live updates. | Version-locked static analysis immediately surfaces new/changed fields and fails CI drift checks until reconciled. |
| **Conflicting State Sources** | Two reducers update the same property with inconsistent priority or overwrite newer data with stale snapshots. | A deterministic property-to-event fidelity matrix explicitly ranks primary vs. fallback event sources. |
| **Impossible State Combinations** | A reducer sets `on_foot = True` on `Disembark` but forgets to clear `in_main_ship` or `in_srv`, leaving contradictory state. | Explicit mutual-exclusivity (mutex) groups are codified in build-time tables and enforced by automated invariant tests. |

### 2.2 Why It Must Happen at Build Time (Not Runtime)

- **Zero Runtime Overhead:** Players' apps should not run AST parsing or reflection on startup.
- **Human Reviewability:** Every change to event mappings or exclusivity rules appears as a clear Git diff on a feature branch before release.
- **Offline Reproducibility:** The package builds and passes all tests without a live `ed-telemetry` server or network access.

---

## 3. System Composition

`ed-state-client` composes three distinct, strictly separated layers:

```mermaid
flowchart TD
    subgraph UPSTREAM["Upstream Package (Pinned Read-Only Dependency)"]
        M["ed-models (vX.Y.Z)"]
    end

    subgraph PIPELINE["Build-Time Derivation Package (tools/ed-state-derivation/ — Dev-Only CLI)"]
        P0["CLI Entrypoint: uv run ed-state-derive build | check | status"]
        P1["1. Version Validator\n(root pyproject.toml == installed ed-models)"]
        P2["2. Pre-Generation Static Analysis\n(AST / dataclass field & type reflection)"]
        P3["3. Rule & Fidelity Resolver\n(Primary/fallback ranking + mutex groups)"]
        P4["4. Artifact Synthesizer\n(Sorted JSON, Markdown, optional _generated/ tables)"]
        P0 --> P1 --> P2 --> P3 --> P4
    end

    subgraph ARTIFACTS["Committed Derived Artifacts (Read-Only, Never Hand-Edited)"]
        A1["architecture/reference/data/\nproperty_event_matrix.json"]
        A2["docs/reference/\ncanonical_property_map.md"]
        A3["src/ed_state_client/_generated/\n(optional runtime lookup tables)"]
    end

    subgraph RUNTIME["Hand-Written Runtime Package (src/ed_state_client/)"]
        R1["Domain State Models & Mutex Rules"]
        R2["Pure Reducers"]
        R3["State Engine & Public Facade"]
    end

    subgraph VERIFY["CI & Release Gates (tests/architecture/)"]
        T1["uv run ed-state-derive check"]
        T2["Mutex & Coverage Invariant Tests"]
        T3["MyPy Strict + Ruff + Import-Linter"]
    end

    M --> P1
    P4 --> A1
    P4 --> A2
    P4 --> A3
    A3 -.-> R1
    A1 -.-> T2
    R2 --> T2
```

### 3.1 Component & Process Breakdown (Diagram Reference)

Each box in the diagram above performs one specific job:

#### Upstream Package
| Diagram Box | Plain-Language Role |
| :--- | :--- |
| **`ed-models (vX.Y.Z)`** | The external, pinned Python library that defines every *Elite Dangerous* journal event and its fields (e.g., `FSDJump`, `Docked`, `StatusTelemetry`). `ed-state-client` only reads this library; it never modifies it. |

#### Build-Time Derivation Package (`tools/ed-state-derivation/` — Dev-Only)

| Diagram Box | Plain-Language Role | Planned Processes |
| :--- | :--- | :--- |
| **`CLI Entrypoint: uv run ed-state-derive ...`** | The single front door for running the pipeline (`build`, `check`, `status`). Developers and CI always use this command so no validation step is accidentally skipped. | • Parse CLI subcommands (`build`, `check`, `status`) and flags (`--corpus-db`)<br>• Enforce execution order (Step 1 -> 2 -> 3 -> 4)<br>• Return non-zero exit codes on version mismatch or drift |
| **`1. Version Validator`** | A safety gate ensuring artifacts are never built from a stale virtual environment. | • Read pinned `ed-models` version from root `pyproject.toml`<br>• Read installed `ed-models` metadata from `.venv`<br>• Compare pinned vs. installed versions and fail fast on mismatch<br>• Stamp verified version string for downstream artifacts |
| **`2. Pre-Generation Static Analysis`** | Pure read-only AST/dataclass reflection over `ed-models` (zero runtime execution, zero gameplay assumptions). | • Enumerate all public event & status dataclasses in `ed-models`<br>• Extract field names, types, and **optionality/nullability** (`T` vs. `T \| None`)<br>• Map **inheritance & module grouping** (`JournalEvent`, `StatusTelemetry`, domain submodules)<br>• Build **shared-field candidate writer graphs** (events sharing the same property)<br>• Enumerate **nested sub-models & bitmask enums** (`StatusFlags`, `StatusFlags2`) |
| **`3. Rule & Fidelity Resolver`** | All decision-making, **scoring, and ranking** happens here (never in Step 4). | • Load declarative mutual-exclusivity (mutex) group specs & domain overrides<br>• Optionally read empirical event counts/cadence from local `.local/data/` SQLite corpus<br>• **Score and rank** candidate writers per property into **primary** vs. **fallback** sources (factoring nullability, cadence, and domain rules)<br>• Validate mutex groups against `StatusFlags` / `StatusFlags2` and event transitions<br>• Flag unmapped properties explicitly |
| **`4. Artifact Synthesizer`** | A strictly dumb, 100% deterministic formatter (makes zero ranking or domain decisions). | • Sort all keys, event lists, and rows canonically<br>• Emit `architecture/reference/data/property_event_matrix.json` (zero timestamps/random IDs)<br>• Emit `docs/reference/canonical_property_map.md` reference tables<br>• Emit optional `src/ed_state_client/_generated/` lookup tables<br>• In `check` mode: compare rendered bytes in memory against committed files and report exact diffs |

#### Committed Derived Artifacts (Read-Only Outputs)
| Diagram Box | Plain-Language Role |
| :--- | :--- |
| **`architecture/reference/data/property_event_matrix.json`** | The machine-readable map of every state property to its ranked primary/fallback events and mutex rules. Consumed by automated architecture tests. |
| **`docs/reference/canonical_property_map.md`** | A human-readable Markdown reference table showing developers which events update which state fields. |
| **`src/ed_state_client/_generated/`** | Optional, tiny generated Python lookup tables (such as constant mutex flag groups) that runtime code can import safely without bundling any derivation tooling. |

#### Hand-Written Runtime Package (`src/ed_state_client/`)
| Diagram Box | Plain-Language Role |
| :--- | :--- |
| **`Domain State Models & Mutex Rules`** | The typed snapshots representing current game state (commander, ship, location, flight mode) plus rules ensuring mutually exclusive flags are never simultaneously true. |
| **`Pure Reducers`** | Small, side-effect-free functions (`(current_state, event) -> next_state`) that apply one `ed-models` event at a time to update the state projection. |
| **`State Engine & Public Facade`** | The runtime coordinator that subscribes to `ed-event-client`, feeds incoming events through the pure reducers in order, and exposes clean query methods to end-user apps. |

#### CI & Release Gates (`tests/architecture/`)
| Diagram Box | Plain-Language Role |
| :--- | :--- |
| **`uv run ed-state-derive check`** | Read-only CI drift check. Re-runs derivation in memory and fails the PR if committed artifacts are stale or were edited by hand. |
| **`Mutex & Coverage Invariant Tests`** | Automated `pytest` suite verifying that reducers cover the properties in `property_event_matrix.json` and never allow impossible state combinations. |
| **`MyPy Strict + Ruff + Import-Linter`** | Static quality gates enforcing strict Python types, formatting/lint rules, and architectural boundaries (e.g., guaranteeing `src/` never imports `tools/`). |

### 3.2 Adopted Directory Topology — Option B (`tools/ed-state-derivation/` UV Workspace Dev-Package)

To guarantee that the derivation pipeline is **self-contained and operated exclusively through a formal CLI commandset** (`ed-state-derive`) — without leaking dev tooling or CLI entrypoints into the published `ed-state-client` wheel — `ed-state-client` adopts **Topology B** (see [Note 0015 Section 5.5](../notes/0015_build_time_derivation_pipelines_invariants.md#55-example-topology-b--uv-workspace-dev-package-tools-recommended)):

| Path | Role | Shipped in Wheel? | Editable by Hand? |
| :--- | :--- | :---: | :---: |
| `pyproject.toml` | Pins exact `ed-models` version and declares `[tool.uv.workspace]` member `tools/ed-state-derivation`. | Yes (metadata) | Yes |
| `tools/ed-state-derivation/` | Self-contained dev-only package owning `[project.scripts]` (`ed-state-derive`), AST analyzers, and SQLite corpus readers. | **No** | Yes |
| `.local/data/` | Gitignored local working directory for optional empirical SQLite databases (e.g., `corpus_cache.db`). | **No** | N/A (local data) |
| `architecture/reference/data/` | Machine-readable derived JSON graph (version-stamped, diffable). | **No** | **No** (generated) |
| `docs/reference/` | Human-readable property & mutex reference tables. | **No** | **No** (generated) |
| `src/ed_state_client/_generated/` | Optional compact runtime lookup tables (e.g., mutex groups). | Yes | **No** (generated) |
| `src/ed_state_client/core/` | Hand-written pure reducers, state models, and state engine. | Yes | Yes |
| `tests/architecture/` | Automated drift, version-lock, coverage, and mutex tests. | **No** | Yes |

### 3.3 Formal CLI Commandset (`ed-state-derive`)

Internal pipeline modules are never executed ad-hoc. All developer and CI interactions go through the formal dev-only CLI registered by `tools/ed-state-derivation/pyproject.toml`:

- `uv run ed-state-derive build [--corpus-db .local/data/corpus_cache.db]` — Runs version validation, static analysis, rule/fidelity resolution, and writes deterministic derived artifacts on a non-`main` branch.
- `uv run ed-state-derive check` — Read-only CI drift gate; re-runs derivation in memory/tempdir and exits non-zero if committed artifacts differ by even one byte or if `ed-models` versions mismatch.
- `uv run ed-state-derive status` — Prints pinned vs. installed `ed-models` version, artifact freshness, and unmapped property counts.

---

## 4. Operational Workflow & CI Branch Rules

### 4.1 When Derivation Runs

1. **Local Generation (Non-`main` Branch Only):**
   - Triggered by a developer on a dedicated branch (e.g., `chore/sync-ed-models-v0.2.2` or `feat/add-carrier-reducers`) whenever `ed-models` is upgraded or derivation rules change.
   - Developer runs `uv run ed-state-derive build`, inspects `git diff`, updates any affected reducers, and commits everything together in a PR.
2. **CI Drift Verification (Every PR & `main`, Read-Only):**
   - CI runs `uv run ed-state-derive check` (no file writes, no auto-commits).
   - If the freshly derived output differs from the committed artifacts by even one byte, CI fails immediately.
   - CI also runs `tests/architecture/`, `pytest`, `mypy --strict`, `ruff`, and `lint-imports`.

### 4.2 Governing Rules

- **Rule 1 — Never Auto-Commit on `main`:** Derived state rules affect runtime behavior and must always be human-reviewed via PR.
- **Rule 2 — 100% Determinism:** Same `ed-models` version and rule inputs must always yield byte-for-byte identical output (sorted keys, no timestamps).
- **Rule 3 — Zero Runtime Coupling (`src/` never imports `ed_state_derivation`):** Enforced by `import-linter` and package isolation so build tooling can never leak into the shipped `ed-state-client` wheel.
- **Rule 4 — Formal CLI Only (No Ad-Hoc Stage Execution):** All pipeline execution occurs through `uv run ed-state-derive <subcommand>`, ensuring version validation and ordering invariants are never bypassed.
- **Rule 5 — Empirical Feedback Loop via `ed-integration-smoke`:** Static derivation guarantees *structural* correctness; live harvested data from `ed-smoke-session` (`raw_corpus_harvester` + `event_client_harvester`) validates *behavioral* accuracy during real gameplay and feeds future fidelity refinements.

---

## 5. Relationship to Existing Fleet Work

`ed-fleet-client` already proved a working prototype of this exact pattern (see `ed-fleet-client` ADR 0005 and SDD 0006, `scripts/pipeline/`). When extracting and formalizing `ed-state-client` as a standalone package in the fleet:

1. The derivation pipeline is promoted from loose `scripts/pipeline/` into the self-contained UV workspace dev-package `tools/ed-state-derivation/` with the formal `ed-state-derive` CLI.
2. Mutual-exclusivity (state mutex) definitions are promoted to first-class derived/verified invariants alongside the property-to-event fidelity matrix.
3. `ed-integration-smoke` provides the empirical replay corpus (`corpus_cache.db` + `diagnostics.db`) to verify `ed-state-client` reducers against real recorded sessions.

---

## 6. Open Decisions for Next Phase (ADR / SDD)

1. **Runtime `_generated/` vs. Test-Only Artifacts:** Decide whether `ed-state-client` emits a small `src/ed_state_client/_generated/mutex_groups.py` module for runtime enforcement, or keeps generated artifacts strictly in `architecture/reference/data/` and validates hand-written state transitions via `tests/architecture/`.
2. **Empirical Corpus Input Mode:** Decide whether `ed-state-client`'s derivation pipeline stays 100% static by default (relying solely on `ed-models` + declarative mutex specs) with an optional offline fixture snapshot exported from `ed-integration-smoke` for fidelity weights.

---

## 7. Related Documents

- [RFC 0005: Canonical Deterministic Derivation Pipeline Architecture (Ur-Blueprint)](0005_canonical_deterministic_derivation_pipeline_blueprint.md)
- [Note 0014: Schema-Driven Development](../notes/0014_schema_driven_development_invariants.md)
- [Note 0015: Build-Time Derivation Pipelines](../notes/0015_build_time_derivation_pipelines_invariants.md)
- [Note 0016: Pre-Generation & Static Analysis](../notes/0016_pre_generation_and_static_analysis_invariants.md)
- [Derivation Architecture Glossary](../reference/derivation_architecture_glossary.md)
- [RFC 0002: Domain-Aware Predictive Lifecycle & Mutex Resilience](0002_domain_aware_predictive_lifecycle_and_mutex_resilience.md)
- [RFC 0003: Declarative Test-Session Harness (`ed_smoke_harness`)](0003_declarative_test_session_runner_and_telemetry_diagnostics.md)
