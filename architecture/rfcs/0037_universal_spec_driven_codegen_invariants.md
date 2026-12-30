---
title: "RFC 0037: Universal Spec-Driven Code Generation Invariants"
tags: ["rfc", "sdd", "codegen", "invariants", "standards", "fleet"]
created_at: "2026-12-30"
last_updated_at: "2026-12-30"
---

# RFC 0037: Universal Spec-Driven Code Generation Invariants

* **Status:** Draft
* **Date:** 2026-12-30
* **Author:** `@mnaatjes`
* **References:**
  * `architecture/rfcs/0035_fleet_uv_workspace_and_lockfile_standards.md`
  * `architecture/rfcs/0036_fleet_spec_driven_development_and_codegen_standards.md`

---

## 1. Purpose and Scope

This RFC establishes **universal, package-agnostic invariants (`SDD-01`..`SDD-10`)** for any repository that uses **Spec-Driven Code Generation** (compiling declarative specifications into runtime Python modules).

These invariants intentionally avoid referencing specific domain tools or package-specific schemas so they apply uniformly to any well-designed Spec-Driven Code Generation environment.

---

## 2. Universal Spec-Driven Code Generation Invariants (`SDD-01`..`SDD-10`)

| ID | Invariant | Description & Rationale | Severity |
| :--- | :--- | :--- | :--- |
| **`SDD-01`** | **Authoritative Spec Separation** | Declarative specifications (`rules/`, `schemas/`, `specs/`, `contract/`) MUST reside outside `src/` and outside compiler logic, serving as the single source of truth for synthesis. | Error |
| **`SDD-02`** | **Isolated `_generated/` Boundary** | All synthesized Python modules MUST be emitted into a dedicated `_generated/` (or `generated/`) namespace inside `src/<package>/` and carry an explicit machine-generated header banner (`DO NOT EDIT BY HAND`). | Error |
| **`SDD-03`** | **Unidirectional Dependency Rule** | Hand-written `core/` and `adapters/` modules MAY import from `_generated/`, but `_generated/` modules MUST NEVER import hand-written `core/`, `adapters/`, `tools/`, or `scripts/` modules. | Error |
| **`SDD-04`** | **Build-Plane / Runtime-Plane Isolation** | Codegen compilers, profilers, and acquisition scripts MUST live in `tools/` (`uv` workspace members), MUST NEVER be imported by `src/`, and MUST be excluded from `.whl` distributions (`RFC 0035` `UV-04`, `UV-05`, `UV-12`, `UV-13`). | Error |
| **`SDD-05`** | **Idempotent Deterministic Synthesis** | Re-running a compiler (`build`) against unchanged specs and upstream pins MUST produce byte-for-byte identical output (no non-deterministic timestamps, random UUIDs, or unsorted iteration in generated Python). | Error |
| **`SDD-06`** | **Zero-Mutation CI Drift Gate** | Every compiler MUST provide a read-only `check` mode (or CI `git diff --exit-code` gate) that fails without mutating tracked files if `_generated/` or derived docs are out of sync with specs or were hand-edited. | Error |
| **`SDD-07`** | **HitL Override Separation** | Human-in-the-Loop (HitL) curation decisions and overrides MUST be persisted declaratively in versioned config files (`rules/*.toml`, `rules/*.yaml`) rather than hardcoded inside generator Python code. | Warning |
| **`SDD-08`** | **Fingerprinted Upstream Provenance** | Generated manifests and derived artifacts MUST record input spec hashes and upstream dependency versions so upstream version skew is detected deterministically. | Warning |
| **`SDD-09`** | **Compiler Testability & QA Parity** | Every codegen package in `tools/` MUST include an offline `tests/` suite (testing parsing, validation, and deterministic synthesis) and be covered by `ruff`, `mypy`, and `pytest` in CI (`RFC 0035` `UV-08`, `UV-09`). | Warning |
| **`SDD-10`** | **Extension by Composition** | Custom runtime behavior MUST extend `_generated/` via hand-written wrappers, mappers, or adapters in `core/` or `adapters/`, never by patching `_generated/` files directly. | Error |

---

## 3. Two-Stage Compliance Auditor (`ed-integration-smoke`)

To enforce `SDD-01`..`SDD-10` uniformly across any repository adopting Spec-Driven Code Generation:

### 3.1 Stage 1: `scripts/inspect_sdd.py`

* **CLI:** `uv run python scripts/inspect_sdd.py --all | --package <name>`
* **Behavior:**
  1. Detects whether a repository participates in Spec-Driven Code Generation (presence of `tools/`, `rules/`, `schemas/`, or `src/**/_generated/`).
  2. Verifies `SDD-01`..`SDD-04` via AST/import scanning (`_generated/` imports, `src/` imports of `tools/`, presence of `DO NOT EDIT BY HAND` banners).
  3. Verifies `SDD-06` and `SDD-09` by inspecting `tools/*/pyproject.toml` CLI entrypoints (`check` subcommand), `tools/*/tests/`, and `.github/workflows/ci.yml` drift gates.
* **Output:** Writes `.local/sdd_dossier_<pkg>.json`.

### 3.2 Stage 2: `scripts/audit_sdd.py`

* **CLI:** `uv run python scripts/audit_sdd.py [--strict] [--package <name>] [--json] [--out .local/sdd_audit.json]`
* **Behavior:**
  1. Evaluates `SDD-01`..`SDD-10` against `.local/sdd_dossier_<pkg>.json`.
  2. Renders a Rich summary table (`Package | Codegen | Tools | _generated | Drift Gate | Status | Findings`) and writes `.local/sdd_audit.json`.
  3. Exits `0` in warning mode or `1` under `--strict` when any invariant fails.
