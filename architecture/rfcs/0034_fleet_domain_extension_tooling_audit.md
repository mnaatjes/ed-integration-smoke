---
title: "RFC 0034: Fleet Spec-Driven Code Generation & Domain Coverage Tooling Audit"
tags: ["rfc", "tooling", "codegen", "scaffolding", "audit", "fleet"]
created_at: "2026-12-30"
last_updated_at: "2026-12-30"
---

# RFC 0034: Fleet Spec-Driven Code Generation & Domain Coverage Tooling Audit

* **Status:** Draft
* **Date:** 2026-12-30
* **Author:** `@mnaatjes`
* **References:**
  * `architecture/rfcs/0035_fleet_uv_workspace_and_lockfile_standards.md`
* **Scope:** All 12 `ed-*` repositories (`ed-client-core`, `ed-connector`, `ed-event-client`, `ed-fleet-client`, `ed-harness`, `ed-integration-smoke`, `ed-models`, `ed-schema`, `ed-state-client`, `ed-telemetry`, `ed-translator`, `ed-transport`)

---

## 1. Executive Summary

This RFC documents a deterministic survey of all `scripts/` and `tools/` across the 12 `ed-*` repositories used for **Spec-Driven Code Generation** and **Domain Coverage Expansion** (generating models, reducers, DTOs, schemas, and third-party API mappings), checks for misplaced tooling inside `src/` or scratch directories, and identifies coverage and completeness gaps.

### Terminology & Build-Plane Note

* **Spec-Driven Code Generation (Declarative Code Synthesis):** Compiling machine-readable specifications (`YAML`, `JSON Schema`, `OpenAPI`, `TypeScript AST`) into isolated Python modules under `src/<pkg>/_generated/`.
* **HitL Curation / Profiling Pipeline:** Mining empirical gameplay logs or third-party APIs to propose mappings that a human approves in `rules/` before code generation runs.
* **Domain Coverage Expansion:** Increasing the set of game events, state properties, or third-party APIs a library supports (preferred over the ambiguous term *"domain extension"*).
* **Build Plane vs. Runtime Plane (`RFC 0035`):** All Spec-Driven Code Generation pipelines MUST reside in `tools/` as `[tool.uv.workspace]` members (sharing a single root `uv.lock`) and MUST be excluded from built `.whl` archives (`UV-05`, `UV-12`, `UV-13`).

### Key Findings

1. **Tooling Concentration:** Spec-Driven Code Generation tooling is concentrated in `ed-models`, `ed-state-client`, `ed-translator`, and `ed-fleet-client`.
2. **No `src/` Leakage (Planned `ed-schema` Decoupling):** Scanning `src/` across all 12 repositories found no misplaced CLI/generator scripts (`ed-harness/bootstrap/cli.py` is its application entrypoint; `ed-schema` currently hosts `datamodel-code-generator` inside `src/`, which is slated for future decoupling outside the core library domain under implemented SDD invariants).
3. **Leftover / Misplaced Repo Artifacts:** `ed-translator/scratch/` contains ad-hoc probe/test scripts; `ed-integration-smoke/tools/` is currently an empty placeholder (though valid to populate if `prototypes/` or `incubator/` require `uv` workspace codegen tools); `ed-integration-smoke/prototypes/` contains standalone scripts alongside subpackages.
4. **Major Coverage & Alignment Gaps:**
   * **`ed-models`:** Only bulk TypeScript extraction (`extract_models.py` from hardcoded `kayahr/ed-journal`) and static catalog compilation (`compile_catalogs.py` from hardcoded `EDDI`/`EDMC`); both sit in `scripts/` instead of `tools/` (`UV-10`, slated for decoupling), lack `--check` drift mode and unit tests, and do not cover `Status.json`/CAPI/third-party models.
   * **`ed-translator`:** Strong schema/DTO acquisition pipeline (`ed-api-sync` -> `ed-schema-infer` -> `ed-dto-compiler`), but `ed-translation-compiler` only renders Markdown docs (`source_catalog.md`, `supported_apis.md`) — it does **not** compile or scaffold mappers in `core/domain/mappers/`, and has **no** `tests/` directory (`UV-09`). Existing `tools/` CLIs also need alignment with `RFC 0031` CLI conventions.
   * **`ed-connector` & `ed-schema`:** Neither repository provides a CLI/scaffold tool in `tools/` for adding a third-party provider/endpoint (`ed-connector`) or registering/compiling a schema (`ed-schema`).
   * **`ed-state-client`:** Has the most complete 8-tool `uv` workspace pipeline (`tools/*`), with two minor gaps: `ed-coverage-auditor` lacks a `tests/` suite (`UV-09`), `tools/` CLIs need `RFC 0031` alignment, and `ed-fleet-client/scripts/pipeline/` duplicates schema/corpus/fidelity logic outside `ed-state-client/tools/` (`UV-10`).

---

## 2. Complete Fleet Inventory of `scripts/` and `tools/`

### 2.1 Spec-Driven Code Generation & Profiling Tooling

| Package | Path | Role & Mechanism | Tests | Portability / Notes |
| :--- | :--- | :--- | :--- | :--- |
| **`ed-models`** | `scripts/extract_models.py` | Parses `kayahr/ed-journal` TS AST into `src/ed_models/core/domain/{types,events}` | None | Hardcoded default `/home/michael/src/github.com/kayahr/ed-journal/src/main/events`; bulk `--clean` only; violates `UV-10` |
| **`ed-models`** | `scripts/compile_catalogs.py` | Extracts ships/commodities/modules from `EDDI` and `EDMarketConnector` into `adapters/driven/static_catalogs/` | None | Hardcoded defaults `/home/michael/src/github.com/EDCD/EDDI` and `.../EDMarketConnector`; violates `UV-10` |
| **`ed-state-client`** | `tools/ed-data-sync` | Staging and snapshot acquisition controller (`sources.toml`) | `tests/` (3 files) | Workspace member (`uv`) |
| **`ed-state-client`** | `tools/ed-schema-catalog` | Static schema & structural catalog generator over `ed-models` | `tests/` (3 files) | Workspace member (`uv`) |
| **`ed-state-client`** | `tools/ed-corpus-miner` | Empirical gameplay telemetry profiler over staged snapshots | `tests/` (3 files) | Workspace member (`uv`) |
| **`ed-state-client`** | `tools/ed-fidelity-matrix` | Multi-vector fidelity scorer (`rules/overrides.toml`) | `tests/` (3 files) | Workspace member (`uv`) |
| **`ed-state-client`** | `tools/ed-mutex-resolver` | Mutual-exclusivity & bitmask clearing invariant resolver (`rules/mutex_specs.toml`) -> `_generated/mutex_groups.py` | `tests/` (3 files) | Workspace member (`uv`) |
| **`ed-state-client`** | `tools/ed-hydration-mapper` | Companion snapshot hydration and lifecycle reset mapper (`rules/hydration_rules.toml`) | `tests/` (3 files) | Workspace member (`uv`) |
| **`ed-state-client`** | `tools/ed-reducer-compiler` | Compiles `rules/reducers/*.yaml` (`exploration`, `location`, `ship`) into `src/ed_state_client/_generated/reducers/` | `tests/` (3 files) | Workspace member (`uv`); includes `build`/`check`/`status` |
| **`ed-state-client`** | `tools/ed-coverage-auditor` | Empirical reducer variance & coverage opportunity auditor | **None** | Workspace member (`uv`); missing `tests/` (`UV-09`) |
| **`ed-translator`** | `tools/ed-api-sync` | Stages third-party API schemas/samples from `rules/providers.yaml` | `tests/` (1 file) | Workspace member (`uv`) |
| **`ed-translator`** | `tools/ed-schema-infer` | Single-pass JSON Schema inference and enum/value profiler | `tests/` (1 file) | Workspace member (`uv`) |
| **`ed-translator`** | `tools/ed-dto-compiler` | Compiles vendor DTOs via `ed-schema` into `src/ed_translator/_generated/dtos/{eddn,inara,spansh}/` | `tests/` (1 file) | Workspace member (`uv`) |
| **`ed-translator`** | `tools/ed-translation-compiler` | Compiles `rules/providers.yaml` into `docs/reference/derived/{source_catalog,supported_apis}.md` | **None** | Workspace member (`uv`); doc generator only, missing `tests/` (`UV-09`) |
| **`ed-fleet-client`** | `scripts/map_property_event_matrix.py` + `scripts/pipeline/` | 5-module pipeline (`version_validator`, `schema_inspector`, `corpus_miner`, `fidelity_scorer`, `artifact_synthesizer`) | N/A | Overlaps with `ed-state-client/tools/`; violates `UV-10` |
| **`ed-schema`** | `src/ed_schema/adapters/driven/codegen/datamodel_code_generator_adapter.py` | Runtime `SchemaEngine` adapter wrapping `datamodel-code-generator` | Unit suite | Library API only; no standalone `tools/` CLI |

### 2.2 Verification, Smoke, and Operational Scripts (Non-Codegen)

| Package | Scripts Present |
| :--- | :--- |
| **`ed-client-core`** | `scripts/verify.py` |
| **`ed-connector`** | `scripts/verify.py`, `scripts/smoke_spansh_query.py` |
| **`ed-event-client`** | `scripts/verify.py` |
| **`ed-harness`** | `scripts/verify.py` |
| **`ed-schema`** | `scripts/verify.py`, `scripts/run_wine_tests.sh`, `scripts/setup_wine_simulant.sh` |
| **`ed-state-client`** | `scripts/verify.py` |
| **`ed-telemetry`** | `scripts/verify.py`, `scripts/guard_release_branch.py`, `scripts/lint_lifecycle_exclusivity.py`, `scripts/print_dependency_graph.py`, `scripts/test_installers.py`, `scripts/verify_game_process_host.py`, `scripts/run_wine_tests.sh`, `scripts/setup_wine_simulant.sh` |
| **`ed-translator`** | `scripts/verify.py` |
| **`ed-transport`** | `scripts/verify.py`, `scripts/probe_live_telemetry.py`, `scripts/run_wine_tests.sh`, `scripts/setup_wine_simulant.sh` |
| **`ed-integration-smoke`** | `scripts/session.py`, `scripts/mcp_server.py`, `scripts/audit_*.py` (5), `scripts/inspect_*.py` (5), `scripts/render_agent_context.py`, `scripts/check_fleet_versions.py`, `scripts/analytics/*`, `scripts/lib/*` |

---

## 3. Misplaced, Leftover, and Redundant Artifacts

*(All items below will be properly decoupled and rationalized around implemented invariants during Phase 4 of the Remediation Roadmap.)*

1. **`ed-translator/scratch/`:** Contains `probe_acquisition.py` and `test_schema_infer.py` committed at repository root. Ad-hoc probes should either be promoted to `tests/` / `tools/` or removed.
2. **`ed-integration-smoke/tools/`:** Currently an empty placeholder directory at repository root. Valid to keep and populate as a `uv` workspace if `prototypes/` or `incubator/` require codegen tools; otherwise remove until needed.
3. **`ed-integration-smoke/prototypes/`:** Contains standalone scripts (`render_frontier_plot.py`, `render_frontier_tree.py`) alongside `uv` prototype subpackages (`bayesian_pipeline/`, `exobio_scout/`, `frontier_scout/`).
4. **`ed-fleet-client/scripts/pipeline/` vs. `ed-state-client/tools/`:** `ed-fleet-client` embeds an older/parallel 5-module property-to-event fidelity pipeline inside `scripts/pipeline/` (`UV-10`), while `ed-state-client` implements the formalized 8-package `tools/` workspace.
5. **`ed-models/scripts/` Hardcoded Host Paths:** Both `extract_models.py` and `compile_catalogs.py` live in `scripts/` (`UV-10`) and default to `/home/michael/src/github.com/...` paths, making them non-portable in CI or other developer environments without explicit CLI flags.
6. **`src/` Boundary Check:** No standalone `if __name__ == "__main__":` generator scripts were found inside `src/` (excluding `ed-harness/bootstrap/cli.py`, its runtime CLI entrypoint, and `ed-schema/adapters/driven/codegen/`, slated for future decoupling).

---

## 4. Domain Coverage Gap Analysis

*Note: The automated `ed-integration-smoke` SDD audit/inventory pipeline (`scripts/inspect_sdd.py` + `scripts/audit_sdd.py`) MUST articulate per-package gap analysis findings (missing `tests/`, missing `check` gates, missing `_generated/` banners, misplaced `scripts/` codegen, and `RFC 0031` CLI drift) in its JSON and Rich table outputs.*

### 4.1 Adding a Model (`ed-models`)

* **What exists:** `scripts/extract_models.py` (bulk TS-to-Python extractor for `kayahr/ed-journal` journal events/types) and `scripts/compile_catalogs.py` (bulk EDDI/EDMC ship/module/commodity extractor).
* **Gaps:**
  1. **Not in `tools/` workspace (`UV-10`):** Scripts sit in `scripts/` instead of a `[tool.uv.workspace]` package under `tools/` with isolated dev dependencies and wheel exclusion (`UV-05`, `UV-12`, `UV-13`).
  2. **No incremental/single-model scaffold:** Cannot generate or add a single domain model without re-running full TS extraction (`--clean`).
  3. **Missing model domains:** No generator or extractor covers `Status.json` telemetry models (`core/domain/status/`), Companion CAPI models, or third-party canonical models (`spansh`, `inara`, `eddn`, `factions`, `exobiology`).
  4. **No drift/check mode or tests:** Neither script exposes `--check` for CI verification, `tests/` has no unit tests for them, and `docs/how-to/` lacks a model-generation runbook.

### 4.2 Adding a Translation / Third-Party API (`ed-translator` & `ed-connector`)

* **What exists:**
  * `ed-translator` has a structured 3-step acquisition/DTO pipeline: `ed-api-sync` (fetch/stage schemas & samples from `rules/providers.yaml`) -> `ed-schema-infer` (infer JSON Schema from samples) -> `ed-dto-compiler` (generate Pydantic/dataclass DTOs into `src/ed_translator/_generated/dtos/`).
  * `ed-translator/docs/how-to/add_provider_source.md` documents adding entries to `rules/providers.yaml`.
* **Gaps:**
  1. **`ed-translation-compiler` is doc-only:** Despite its name, `ed-translation-compiler` only compiles `rules/providers.yaml` into `docs/reference/derived/source_catalog.md` and `supported_apis.md`. Actual mappers in `src/ed_translator/core/domain/mappers/{eddn,inara,spansh}.py` remain hand-authored with no declarative mapping spec, code generator, or scaffold CLI.
  2. **`ed-translation-compiler` has no tests (`UV-09`) & CI lacks explicit `tools/` QA (`UV-08`):** Unlike `ed-api-sync`, `ed-schema-infer`, and `ed-dto-compiler`, it has no `tests/` directory, and `ci.yml` delegates to `scripts/verify.py` without explicit `tools/` test coverage.
  3. **`ed-connector` has no endpoint/provider tool:** Adding a new third-party API endpoint in `ed-connector` (`core/domain/provider.py`, `adapters/driven/fleet_adapters.py`, `core/ports/driven/connector_ports.py`) is entirely manual with no scaffold or config-driven generator in `tools/`.

### 4.3 Adding a Reducer (`ed-state-client`)

* **What exists:** `ed-state-client/tools/ed-reducer-compiler` validates declarative YAML specs in `rules/reducers/*.yaml` and compiles them into `src/ed_state_client/_generated/reducers/*.py` with `build`, `check`, and `status` subcommands and unit tests.
* **Gaps:**
  1. **`ed-coverage-auditor` lacks tests (`UV-09`):** The only tool in `ed-state-client/tools/` without a `tests/` suite.
  2. **Cross-repo duplication (`UV-10`):** `ed-fleet-client/scripts/pipeline/` duplicates schema inspection, corpus mining, and fidelity scoring outside `ed-state-client/tools/`.

### 4.4 Adding a Schema (`ed-schema`)

* **What exists:** `SchemaEngine` in `src/ed_schema/` provides programmatic JSON Schema registration, pre-flight validation, parity verification, and dataclass codegen.
* **Gaps:**
  1. **Core-library coupling & no `tools/` CLI:** Codegen (`datamodel-code-generator`) currently lives inside `src/ed_schema/` with no decoupled `tools/` CLI entrypoint to register a new schema, run parity checks, or invoke codegen.

---

## 5. Remediation Roadmap (4-Phase Fleet Execution)

Every phase below preserves `RFC 0035` invariants (`UV-01`..`UV-13`) and `RFC 0031` CLI conventions for `tools/` entrypoints:

| Phase | Scope | Deliverables |
| :--- | :--- | :--- |
| **Phase 1: Invariants & Playbook** | Fleet Standards | Finalize and approve `RFC 0036`–`RFC 0040` (universal SDD + DAG invariants and cohesive Developer Playbook/Rubric). |
| **Phase 2: Fleet Audit & Gap Analysis** | `ed-integration-smoke` | Implement `scripts/inspect_sdd.py` and `scripts/audit_sdd.py` (mirroring facade/CLI/uv audits) to inventory all 12 `ed-*` repos, map coupling, and emit per-package gap analysis. |
| **Phase 3: Invariant Gates & Enforcement** | Per-Repo + Fleet CI | Deploy `tests/architecture/test_derivation_invariants.py`, `<tool> check` drift gates, and strict `audit_sdd.py` checks into `ci.yml` and `fleet_audit.yml`. |
| **Phase 4: Individual `ed-*` Refactors** | `ed-models`, `ed-translator`, `ed-state-client`, `ed-fleet-client`, `ed-schema`, `ed-connector`, `ed-integration-smoke` | Refactor each repo following the `RFC 0040` Playbook: decouple `ed-models` TS extraction and `ed-schema` codegen into `tools/`, align `tools/` CLIs with `RFC 0031`, add missing `tests/` (`UV-09`), resolve `ed-translation-compiler` / `ed-fleet-client/scripts/pipeline/` / `prototypes/` / `tools/`, and remove `ed-translator/scratch/`. |
