---
title: "RFC 0036: Spec-Driven Development & Spec-Driven Code Generation Standards"
tags: ["rfc", "sdd", "codegen", "architecture", "standards", "fleet"]
created_at: "2026-12-30"
last_updated_at: "2026-12-30"
---

# RFC 0036: Spec-Driven Development & Spec-Driven Code Generation Standards

* **Status:** Draft
* **Date:** 2026-12-30
* **Author:** `@mnaatjes`
* **References:**
  * `architecture/rfcs/0032_fleet_agent_context_standards.md`
  * `architecture/rfcs/0034_fleet_domain_extension_tooling_audit.md`
  * `architecture/rfcs/0035_fleet_uv_workspace_and_lockfile_standards.md`
  * `architecture/rfcs/0037_universal_spec_driven_codegen_invariants.md`
  * `architecture/rfcs/0038_multi_stage_derivation_pipeline_standards.md`

---

## 1. Context & Definitions

In modern Python and AI-assisted engineering, **Spec-Driven Development (SDD)** encompasses two complementary practices that meet inside the `ed-*` fleet:

1. **AI-Agent Spec-Driven Development (Behavioral SDD):** Treating structured specifications (`spec.md`, `plan.md`, `tasks.md`) and an immutable project **constitution** (`GEMINI.md`, `AGENTS.md`, `.agents/rules/`) as the primary source of truth before writing or modifying code.
2. **Contract-First / Spec-Driven Code Generation (Deterministic Synthesis):** Treating machine-readable contracts (`YAML` rules, `JSON Schema`, `OpenAPI`, `TypeScript AST`) as the authoritative source of truth and running deterministic compilers (`tools/*`) to emit Python modules (`src/<pkg>/_generated/`) and derived docs (`docs/reference/derived/`).

Together, they replace ad-hoc hand-editing and prompt-only coding with repeatable, versioned, CI-verified pipelines.

---

## 2. Standard Industry Directory Topology

### 2.1 Generic Python SDD + Codegen Layout

```text
my-python-package/
├── .agents/                  # AI constitution, rules, and reusable skills
├── GEMINI.md / AGENTS.md     # Root project constitution & verification pointers
├── rules/                    # Declarative domain specs & HitL overrides (YAML/TOML)
├── schemas/                  # External API contracts (OpenAPI / JSON Schema)
├── tools/                    # Build-plane uv workspace compilers (excluded from .whl)
│   └── my-compiler/
│       ├── pyproject.toml
│       ├── src/
│       └── tests/
├── src/
│   └── my_package/
│       ├── _generated/       # Deterministic compiler output (NEVER edited by hand)
│       ├── core/             # Hand-written domain logic & mappers (imports _generated/)
│       └── adapters/
├── docs/reference/derived/   # Generated human/agent reference catalogs
├── tests/
│   ├── architecture/         # Wheel isolation, boundary & derivation invariants
│   ├── contract/             # Schema-to-runtime contract tests
│   └── unit/
├── pyproject.toml            # [tool.uv.workspace] + src/ wheel scoping
└── uv.lock                   # Single root lockfile
```

### 2.2 Key Topological Invariants

* **Never edit `_generated/` by hand:** Treat `src/<pkg>/_generated/` like compiled build output. Custom behavior belongs in `core/` or `adapters/` wrapping `_generated/` via composition.
* **Commit `_generated/` with a CI drift gate:** Checking `_generated/` into git enables IDE/MyPy/Ruff static analysis without a build step, while CI `--check` / `git diff --exit-code` guarantees `_generated/` matches `rules/` and `schemas/`.
* **Separate Build Plane from Runtime Plane (`RFC 0035`):** `tools/`, `rules/`, `schemas/`, `.agents/`, `GEMINI.md`, and `AGENTS.md` stay tracked in git and are excluded from `.whl` distributions (`UV-05`, `UV-12`, `UV-13`).

### 2.3 Spec-Driven Directory & File Reference Matrix

| Directory | Role in SDD Process | Typical File Formats | Typical File Contents | Ships in `.whl`? |
| :--- | :--- | :--- | :--- | :---: |
| **`rules/`** | Declarative domain specs & Human-in-the-Loop (HitL) curation locks (authoritative human decisions). | `.yaml`, `.yml`, `.toml` | Provider/endpoint registries (`providers.yaml`), reducer transition rules (`reducers/*.yaml`), HitL override tables (`overrides.toml`, `mutex_specs.toml`, `hydration_rules.toml`). | **No** |
| **`schemas/`** (or `contract/`) | External or canonical interface contracts used as codegen inputs and runtime validation targets (**never** raw data dumps). | `.json` (JSON Schema), `.yaml`/`.json` (OpenAPI 3.x), `.ts` / `.proto` (upstream AST/IDL) | Endpoint request/response schemas, event payload schemas, inferred enum profiles, `$schema` metadata. | **No** |
| **`specs/`** (or `architecture/{rfcs,designs}/`) | Behavioral SDD feature specifications, acceptance criteria, and architectural decisions. | `.md` (Markdown + YAML frontmatter, EARS or Given/When/Then) | Feature `spec.md`, `plan.md`, `tasks.md`, RFCs, ADRs, SDDs. | **No** |
| **`.local/`** *(gitignored)* | Raw, bulky, or host-specific staged corpora acquired as preconditions for profiling/inference. | `.jsonl`, `.json.gz`, `.sqlite`, `.db`, `.toml` (staging manifest) | Captured gameplay logs, raw API dumps, SQLite backups, ephemeral staging snapshots (`ed-data-sync` / `ed-api-sync`). | **No** |
| **`data/derived/`** *(tracked in git)* | Compact, deterministic summaries distilled from `.local/` corpora so CI `<tool> check` runs offline. | `.json` | Mined empirical profiles (`empirical_profile.json`), schema catalogs, fidelity matrices, provenance SHA-256 hashes. | **No** |
| **`tools/`** | Build-plane `uv` workspace subpackages that acquire, profile, validate, and compile specs into code/docs. | `.py`, `pyproject.toml`, `tests/test_*.py` | CLI entrypoints (`build`, `check`, `status`), AST/YAML parsers, code synthesizers, compiler unit tests. | **No** |
| **`src/<pkg>/_generated/`** | Deterministic compiler output consumed by runtime code (`DO NOT EDIT BY HAND`). | `.py` (Pydantic `BaseModel`, frozen `@dataclass`, `Enum`, pure functions) | Generated vendor DTOs, compiled state reducers, static lookup tables, bitmask mutex groups. | **Yes** |
| **`src/<pkg>/{core,adapters}/`** | Hand-written application/library logic extending `_generated/` via composition. | `.py` | Domain mappers, use cases, ports, and adapters importing `_generated/` types. | **Yes** |
| **`docs/reference/derived/`** | Generated human & AI-agent reference catalogs and HitL review reports. | `.md` (with `GENERATED BY` banner) | Supported API matrices, canonical property maps, HitL review tables (`*_review.md`). | **No** |
| **`tests/{architecture,contract}/`** | Automated SDD guardrails enforcing drift, boundary, and contract compliance. | `.py` (`pytest`) | `test_derivation_invariants.py`, `test_wheel_isolation.py`, schema parity & Schemathesis contract tests. | **No** |
| **`.agents/`, `GEMINI.md`, `AGENTS.md`** | Project constitution & AI-agent memory governing allowed patterns and verification commands. | `.md` | Immutable architecture rules, `.venv` test/lint commands, repo-specific skills (`verify-all`). | **No** |

---

## 3. Common Python & Open-Source Tooling Ecosystem

| Category | Industry Tools | Role in SDD / Codegen | Fleet Equivalent |
| :--- | :--- | :--- | :--- |
| **Schema -> Python Models** | `datamodel-code-generator`, `pydantic` v2, `openapi-generator` | Compiles OpenAPI / JSON Schema into typed Pydantic models or dataclasses. | `ed-schema` (`SchemaEngine`), `ed-dto-compiler` |
| **Spec Diff & Linting** | `oasdiff`, `spectral` | Detects breaking OpenAPI changes or style violations in PRs before merge. | `ed-api-sync verify`, `ed-reducer-compile check` |
| **Runtime Contract Testing** | `schemathesis`, `pytest` | Property-based testing verifying live endpoints match OpenAPI / JSON Schema contracts. | `tests/architecture/test_derivation_invariants.py`, `tests/contract/` |
| **Agent SDD Frameworks** | GitHub Spec Kit (`specify-cli`), `OpenSpec` | Manages `.specify/` constitution, `specs/NNN-feature/{spec,plan,tasks}.md`, and brownfield delta specs. | `RFC 0032` (`GEMINI.md`, `AGENTS.md`, `.agents/`), `architecture/{rfcs,designs,adr}/` |
| **Packaging & Workspace** | `uv` workspaces (`[tool.uv.workspace]`), `hatchling` | Isolates build-plane compilers under `tools/*` with a single `uv.lock`. | `RFC 0035` (`UV-01`..`UV-13`) |

---

## 4. Best Practices & Workflow Loop

### 4.1 The Four-Stage SDD + HitL Codegen Loop

1. **Constitution & Invariants First:** Define architectural boundaries, typing rules, and wheel-isolation constraints (`GEMINI.md`, `.importlinter`, `tests/architecture/`) before writing generators.
2. **Acquire, Profile & Derive IRs (Multi-Stage Derivation — `RFC 0038`):** When multiple upstream sources must be analyzed before codegen, run extractor/profiler stages over `.local/` corpora and upstream schemas to emit fingerprinted JSON **Intermediate Representations (IRs)** in `data/derived/<stage>/`, then merge them in a Join/Resolver stage (`ed-fidelity-matrix`, `ed-hydration-mapper`) to surface candidate review reports.
3. **Human-in-the-Loop (HitL) Spec Lock:** Review candidates and commit explicit human decisions into `rules/` (`rules/providers.yaml`, `rules/reducers/*.yaml`, `rules/overrides.toml`). Never embed HitL overrides inside generator code.
4. **Deterministic Build & Drift Verification:** Run `<tool> build` over the joined IRs and locked `rules/` to emit `src/<pkg>/_generated/` and `docs/reference/derived/`, then run `<tool> check` in CI so any un-regenerated IR, spec change, or hand-edit to `_generated/` fails the PR.

```mermaid
flowchart TD
    A["1. Raw Ingestion (.local/ corpora, APIs, OpenAPI, TS AST)"] --> B["2a. Multi-Stage Extract & Profile (tools/ extractors -> data/derived/*.json IRs)"]
    B --> B2["2b. Join & Resolve IRs (RFC 0038: merge IRs -> data/derived/joined.json)"]
    B2 --> C["3. Candidate Review Reports (docs/reference/derived/*_review.md)"]
    C --> D{"4. Human-in-the-Loop (HitL) Gate: Approve & Lock Specs"}
    D -->|"Authoritative Locks"| E["rules/*.yaml, rules/*.toml, schemas/"]
    E --> B2
    B2 --> F["5. Deterministic Compiler (tools/* build)"]
    E --> F
    F --> G["src/<pkg>/_generated/ (DO NOT EDIT BY HAND)"]
    F --> H["docs/reference/derived/"]
    G --> I["Hand-Written core/ & adapters/ (Composition)"]
    E --> J["6. CI Gates (<tool> check, DER-05 fingerprints, pytest, UV-12/13)"]
    G --> J
```

### 4.2 HitL Curation Locks & Semantic Disambiguation

A **HitL curation lock** is **not** a runtime pause/halt instruction and **not** the review report itself — it is the **committed config file** (such as `rules/overrides.toml` or `rules/providers.yaml`) where a human **locks in** approved choices so future compiler runs produce identical output without guessing. Just like `uv.lock` locks package versions so builds never drift, a curation lock in `rules/` locks human domain decisions so future codegen runs never overwrite or flip-flop them.

| Artifact | What It Is | Example |
| :--- | :--- | :--- |
| **1. Review Report** *(what the human reads)* | Generated summary of candidates, scores, or ambiguities needing human judgment. | `docs/reference/derived/ed_fidelity_matrix_review.md` |
| **2. HitL Curation Lock** *(what the human writes/commits)* | Versioned `YAML` or `TOML` file in `rules/` that **locks** the human's decision as an authoritative rule. | `rules/overrides.toml`, `rules/providers.yaml`, `rules/reducers/*.yaml` |
| **3. Compiled Output** *(what the machine builds)* | Deterministic Python generated from the locked rules. | `src/<pkg>/_generated/*.py` |

#### Linking Overrides to Entities Without Collisions

When two upstream objects share the same field name with different semantic meanings (for example, `ObjectA.Ship` vs. `ObjectC.Ship`), overrides MUST be **qualified by their source entity path** rather than using bare field names. **YAML (`.yaml`) is the preferred default format** for new HitL curation locks (while `.toml` remains supported for existing tools):

```yaml
qualified_aliases:
  # Disambiguate colliding field names using <SourceObject>.<Field>
  "ObjectA.Ship": "PlayerShipType"
  "ObjectC.Ship": "TargetShipType"

primary_overrides:
  # Lock which authoritative source object wins for a canonical target
  PlayerShipType: "Loadout"

ignored_properties:
  # Exclude ambiguous or envelope fields globally or per source
  - "additional_fields"
  - "event"
  - "timestamp"
```

#### Four Curation-Lock Rules

1. **Qualify by Source Entity (`Object.Field`):** Use bare field names only when the semantic meaning is global; use `<SourceObject>.<Field>` whenever meaning depends on context.
2. **Validate Against the Catalog (`gate.py`):** Before compiling `_generated/`, the tool MUST verify that every qualified entity key in `rules/` exists in the scanned schema catalog (`schema_catalog.json` / `schemas/*.json`), failing fast on typos or upstream renames.
3. **Separate Meaning, Precedence, and Target:** Keep semantic disambiguation (`qualified_aliases`), source precedence (`primary_overrides`), and state target mapping (`mapped_state_paths`) in distinct keys/tables.
4. **Keep It Pure Data:** Curation locks contain only declarative `YAML` (preferred) or `TOML` mappings — never Python code — so both humans and CI drift gates can diff them cleanly.

### 4.3 Guarding Against the Three Types of Spec Drift

| Drift Type | What Breaks | CI Gate |
| :--- | :--- | :--- |
| **Codegen Drift** | `rules/` or `schemas/` changed without rebuilding `_generated/` (or `_generated/` edited by hand). | `<tool> check` / `git diff --exit-code src/<pkg>/_generated/` |
| **Upstream Version Skew** | Upstream dependency bumped (`ed-models` `0.2.2` -> `0.2.3`) without rebuilding downstream derived artifacts. | Fingerprinted `schema_catalog.json` / `check_fleet_versions.py --strict` |
| **Runtime / Packaging Drift** | Runtime code diverges from schema, or build-plane `tools/`/`rules/` leak into `.whl`. | `pytest` contract tests + `uv build --wheel` `zipfile` check (`UV-12`, `UV-13`) |

---

## 5. Mapping to the `ed-*` Fleet Architecture

| SDD Layer | `ed-*` Fleet Implementation |
| :--- | :--- |
| **Constitution & Memory** | `GEMINI.md`, `AGENTS.md`, `.agents/rules/`, `.agents/skills/` (`RFC 0032`) |
| **Feature Specs & Decisions** | `architecture/rfcs/`, `architecture/designs/`, `architecture/adr/` |
| **Declarative Domain Specs** | `rules/` and `schemas/` (e.g., `ed-translator/rules/providers.yaml`, `ed-state-client/tools/ed-reducer-compiler/rules/reducers/*.yaml`) |
| **Build-Plane Compilers** | `tools/*` `uv` workspace packages (`RFC 0034`, `RFC 0035`) |
| **Compiled Outputs** | `src/<pkg>/_generated/` + `docs/reference/derived/` |
| **Drift & Isolation Gates** | `scripts/verify.py`, `ci.yml` (`<tool> check`), `uv_invariants.yml` (`UV-01`..`UV-13`), `ed-integration-smoke` fleet audits |
