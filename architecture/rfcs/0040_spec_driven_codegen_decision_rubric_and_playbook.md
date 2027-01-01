---
title: "RFC 0040: Spec-Driven Code Generation Decision Rubric & Developer Playbook"
tags: ["rfc", "sdd", "codegen", "playbook", "rubric", "workflow", "fleet"]
created_at: "2026-12-31"
last_updated_at: "2026-12-31"
---

# RFC 0040: Spec-Driven Code Generation Decision Rubric & Developer Playbook

* **Status:** Draft
* **Date:** 2026-12-31
* **Author:** `@mnaatjes`
* **References:**
  * `architecture/rfcs/0035_fleet_uv_workspace_and_lockfile_standards.md`
  * `architecture/rfcs/0036_fleet_spec_driven_development_and_codegen_standards.md`
  * `architecture/rfcs/0037_universal_spec_driven_codegen_invariants.md`
  * `architecture/rfcs/0038_multi_stage_derivation_pipeline_standards.md`
  * `architecture/rfcs/0039_fleet_sdd_and_derivation_enforcement_invariants.md`

---

## 1. Purpose

Given a concrete engineering requirement — *"I need to generate consistent domain models, vendor DTOs, state reducers, lookup tables, or pure helper functions"* — this playbook provides a **deterministic decision rubric** and **ordered step-by-step workflow** so any developer or AI agent knows:

1. Whether the task needs **no codegen**, a **Single-Stage Compiler**, or a **Multi-Stage Derivation Pipeline**,
2. How to source and stage `.local/` background data when empirical profiling is required,
3. Which exact directories and files to create **in what order**, and
4. How to lock Human-in-the-Loop (HitL) decisions and wire CI drift checks.

---

## 2. Decision Rubric: Which Pattern Do You Need?

```mermaid
flowchart TD
    Q0{"Is the target repetitive, schema-driven, or derived from external specs/logs?"}
    Q0 -->|"No (1-off business logic)"| H["Hand-Write in src/<pkg>/core/ or adapters/ (No tools/ needed)"]
    Q0 -->|"Yes"| Q1{"How many upstream sources or empirical datasets must be joined?"}
    Q1 -->|"1 authoritative spec (OpenAPI, JSON Schema, TS AST, single YAML)"| SS["Pattern A: Single-Stage Compiler (schemas/ or rules/ -> _generated/)"]
    Q1 -->|"2+ sources OR requires mining raw logs + HitL disambiguation"| MS["Pattern B: Multi-Stage Derivation Pipeline (RFC 0038 DAG)"]
```

| Requirement Examples | Chosen Pattern | Why |
| :--- | :--- | :--- |
| Business use cases, HTTP clients, CLI commands | **Hand-Written (`src/`)** | Unique control flow; codegen adds overhead without payoff. |
| Vendor DTOs from OpenAPI, Pydantic models from JSON Schema, static lookup tables, simple pure-function registries | **Pattern A: Single-Stage Compiler** | One authoritative input spec maps directly 1:1 to `_generated/*.py`. |
| State reducers built from event schemas + gameplay logs, multi-source property precedence, colliding field disambiguation | **Pattern B: Multi-Stage Derivation Pipeline** | Must extract/profile multiple sources into `data/derived/*.json` IRs and join them with HitL `rules/` before compiling `_generated/`. |

---

## 3. Incremented Step-by-Step Workflow

### Phase 0: Workspace & Boundary Setup (Once Per Repository)

* **Tooling (`RFC 0036`):** `uv` (`[tool.uv.workspace]`), `hatchling`, and `specify-cli` / `OpenSpec` (or `RFC 0032` `GEMINI.md` + `.agents/` constitution).

1. Declare `[tool.uv.workspace] members = ["tools/*"]` in root `pyproject.toml`.
2. Verify `[tool.hatch.build.targets.wheel] packages = ["src/<pkg>"]` (or `setuptools` `where = ["src"]`) so `tools/`, `rules/`, `schemas/`, and `data/` never enter `.whl` (`RFC 0035` `UV-05`, `UV-12`, `UV-13`).
3. Ensure `.local/` is in `.gitignore`.

---

### Phase 1: Source Background Data & Contracts *(Skip if Single-Stage with existing schema)*

| Need | Where It Goes | Recommended Tooling (`RFC 0036`) | Action |
| :--- | :--- | :--- | :--- |
| Raw gameplay logs, SQLite snapshots, or bulk API dumps | **`.local/staged/`** *(gitignored)* | `ed-data-sync` / `ed-api-sync` | Write or run a staging controller to fetch/snapshot raw data locally with a manifest. |
| External OpenAPI, JSON Schema, or upstream IDL/AST | **`schemas/<provider>/`** *(tracked)* | `spectral` (linting), `ed-schema-infer`, `ed-api-sync verify` | Commit the formal contract (or infer one from `.local/` samples into `schemas/`). |

---

### Phase 2: Build Intermediate Representations (IRs) *(Pattern B Multi-Stage Only)*

* **Tooling (`RFC 0036`):** `pydantic` v2 / `ast` extractors (`ed-schema-catalog`, `ed-corpus-miner`, `ed-fidelity-matrix`).

4. **Create Stage Extractors/Profilers (`tools/<stage-a>/`, `tools/<stage-b>/`):**
   * Each package has `pyproject.toml`, `src/`, `tests/`, and a CLI (`build`, `check`, `status`).
   * **Stage A (Schema/AST Extractor):** Scans upstream models/schemas -> writes `data/derived/<stage_a>/*.json`.
   * **Stage B (Empirical Profiler):** Mines `.local/staged/` corpus -> writes `data/derived/<stage_b>/*.json`.
5. **Create Join/Resolver (`tools/<stage-c-resolver>/`):**
   * Reads Stage A JSON + Stage B JSON + initial `rules/*.yaml` (or `.toml`).
   * Writes joined IR `data/derived/<stage_c>/*.json` (with `input_fingerprints` SHA-256 hashes) **and** human-readable `docs/reference/derived/*_review.md`.

---

### Phase 3: Human-in-the-Loop (HitL) Curation Lock

* **Tooling (`RFC 0036`):** `oasdiff` (detect breaking OpenAPI changes before locking), `pyyaml` / `tomllib` + `gate.py` validation.

6. **Inspect Review Artifacts:** Read `docs/reference/derived/*_review.md` (or inferred `schemas/`) to spot collisions (e.g., `ObjectA.Ship` vs. `ObjectC.Ship`), unmapped fields, or precedence ties.
7. **Author/Update HitL Lock Files (`rules/`):**
   * Create `rules/overrides.yaml` (YAML preferred; `.toml` also supported), `rules/providers.yaml`, or `rules/<domain>.yaml`.
   * Qualify colliding keys (`"ObjectA.Ship": "PlayerShipType"`).
   * Re-run Stage C `build` (`Pattern B`) to verify zero validation errors in `gate.py`.

---

### Phase 4: Synthesize `_generated/` & Compose Runtime Code

* **Tooling (`RFC 0036`):** `datamodel-code-generator` (via `ed-schema` / `ed-dto-compiler`), `openapi-generator`, `pydantic` v2, or domain compilers (`ed-reducer-compiler`).

8. **Create Compiler (`tools/<compiler>/`):**
   * Reads authoritative `schemas/` + `rules/` (Pattern A) **or** joined `data/derived/*.json` + `rules/` (Pattern B).
   * Emits deterministic Python (`_generated/*.py` with `GENERATED BY ... DO NOT EDIT BY HAND` banner) and derived docs (`docs/reference/derived/`).
   * Implements `build`, `check` (read-only drift gate), and `status` CLI subcommands.
9. **Extend via Composition in `src/<pkg>/`:**
   * Import `_generated/` inside `src/<pkg>/core/` or `src/<pkg>/adapters/`.
   * Never modify `_generated/` files by hand (`ENF-SDD-03`, `ENF-SDD-12`).

---

### Phase 5: Wire Verification & CI Gates

* **Tooling (`RFC 0036`):** `pytest`, `schemathesis` (runtime OpenAPI/JSON Schema contract tests), `oasdiff` (PR breaking-change check), `ruff`, `mypy`, `uv build --wheel`.

10. **Compiler Unit Tests:** Add `tools/<name>/tests/test_*.py` covering parsing, `gate.py` validation, and deterministic output (`ENF-SDD-10`).
11. **Architecture & Contract Tests:** Add `tests/architecture/test_derivation_invariants.py`, `test_wheel_isolation.py`, and `schemathesis` / `pytest` contract tests where APIs are exposed.
12. **CI Workflow (`.github/workflows/ci.yml`):** Run `uv sync --all-extras --all-packages --locked`, `ruff`, `mypy`, `pytest` (including `tools/*/tests/`), and `<tool> check` for every compiler/resolver.

---

## 4. Exact File Creation Order (Quick Checklist)

```text
1. pyproject.toml                          # [tool.uv.workspace] members = ["tools/*"] + src/ wheel scope
2. .local/                                 # (gitignored) stage raw background corpora if needed
3. schemas/                                # formal or inferred interface contracts (if external APIs)
4. tools/<extractor_or_profiler>/          # (Pattern B) emit data/derived/<stage>/*.json IRs
5. rules/<domain>.yaml | overrides.toml    # HitL curation locks & declarative specs
6. tools/<resolver>/                       # (Pattern B) join IRs + rules -> joined IR + *_review.md
7. tools/<compiler>/                       # compile specs/IRs -> src/<pkg>/_generated/*.py + check CLI
8. src/<pkg>/{core,adapters}/              # hand-written wrappers/mappers importing _generated/
9. tests/architecture/ + ci.yml            # wire <tool> check, tools/*/tests/, and UV-12/UV-13
```

---

## 5. Worked Examples by Target Output

| Target Output | Pattern | Inputs | Compiler (`tools/`) | Emitted Output (`src/<pkg>/_generated/`) |
| :--- | :--- | :--- | :--- | :--- |
| **Canonical Domain Models** | Pattern A (Single-Stage) | Upstream TS AST / JSON Schema | `tools/ed-model-compiler` | Frozen `@dataclass` events & `Enum`s |
| **3rd-Party Vendor DTOs** | Pattern A (Single-Stage) | `rules/providers.yaml` + `schemas/` | `tools/ed-dto-compiler` | Typed Pydantic DTOs per provider |
| **State Reducers** | Pattern B (Multi-Stage DAG) | `ed-models` + `.local/` logs + `rules/` | `tools/ed-schema-catalog` -> `ed-corpus-miner` -> `ed-fidelity-matrix` -> `ed-reducer-compiler` | Pure state transition functions |
| **Pure / Lambda Functions** | Pattern A (Single-Stage) | Declarative `rules/transforms.yaml` | `tools/ed-transform-compiler` | Pure deterministic mapping functions |
