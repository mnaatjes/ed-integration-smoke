---
title: "RFC 0035: Fleet uv Workspace, Lockfile, and Packaging Standards"
tags: ["rfc", "uv", "workspace", "lockfile", "packaging", "invariants", "fleet"]
created_at: "2026-12-30"
last_updated_at: "2026-12-30"
---

# RFC 0035: Fleet uv Workspace, Lockfile, and Packaging Standards

* **Status:** Draft
* **Date:** 2026-12-30
* **Author:** `@mnaatjes`
* **References:**
  * `architecture/rfcs/0030_fleet_facade_standards_and_invariants.md`
  * `architecture/rfcs/0031_fleet_cli_standards_and_conventions.md`
  * `architecture/rfcs/0032_fleet_agent_context_standards.md`
  * `architecture/rfcs/0033_fleet_mcp_standards_and_contracts.md`
  * `architecture/rfcs/0034_fleet_domain_extension_tooling_audit.md`

---

## 1. Context and Motivation

All 12 `ed-*` repositories use `uv` for dependency resolution, virtual environment management, and lockfile reproducibility (`uv.lock`). Two repositories (`ed-state-client` and `ed-translator`) already use `[tool.uv.workspace]` to isolate build-time domain-extension tools under `tools/*`.

Before rationalizing Spec-Driven Code Generation across the fleet (`RFC 0034`) by isolating all domain-extension pipelines into `<repo>/tools/`, the fleet must enforce uniform `uv` and `uv` workspace invariants so lockfile drift, stale git pins, local path overrides, and wheel leakage are caught deterministically.

---

## 2. `uv` & `uv` Workspace Best Practices

1. **Single Lockfile Per Repository:** Workspace members under `tools/*` share the repository root `uv.lock`. Nested `uv.lock` files inside `tools/*/` are forbidden.
2. **Lockfile Freshness (`uv lock --check`):** Every change to root `pyproject.toml` or `tools/*/pyproject.toml` (including tag pin bumps) MUST update `uv.lock` in the same commit.
3. **Strict CI Sync (`--locked`):** CI workflows MUST run `uv sync` with `--locked` (or `--frozen`) and `--all-packages` (when workspaces are present) so stale lockfiles fail immediately.
4. **Build-Plane vs. Runtime-Plane Isolation:**
   * Root `[project.dependencies]` MUST NOT depend on any `tools/*` workspace member.
   * Wheel build targets MUST explicitly scope to `src/<package>` (`[tool.hatch.build.targets.wheel] packages = ["src/<pkg>"]`, or `scripts/` for workbench repos) so `tools/`, `rules/`, `schemas/`, and `scripts/` never ship in `.whl` distributions.
5. **No Committed Local Path Overrides:** `[tool.uv.sources]` in committed branches MUST NOT reference local filesystem `path = ...` overrides for sibling `ed-*` packages; sibling dependencies MUST pin published git tags (`tag = "vX.Y.Z"`).
6. **Workspace QA Parity:** Every `tools/<name>/` workspace member MUST include `pyproject.toml`, `src/`, and `tests/`, and CI MUST include `tools/*/src/` and `tools/*/tests/` in `ruff`, `mypy`, and `pytest`.

---

## 3. Fleet `uv` Invariants (`UV-01`..`UV-13`)

| ID | Invariant | Scope | Severity |
| :--- | :--- | :--- | :--- |
| **`UV-01`** | Root `uv.lock` exists, is tracked in git, and no nested `tools/**/uv.lock` exists | All 12 repos | Error |
| **`UV-02`** | `uv lock --check` exits `0` (zero drift between `pyproject.toml` manifests and `uv.lock`) | All 12 repos | Error |
| **`UV-03`** | `.github/workflows/ci.yml` invokes `uv sync` with `--locked` (or `--frozen`), plus `--all-packages` if workspace is configured | All 12 repos | Error |
| **`UV-04`** | If `tools/` contains subpackages, root `pyproject.toml` declares `[tool.uv.workspace] members = ["tools/*"]` (or explicit list covering all `tools/*` dirs) and root `[project.dependencies]` does not depend on any `tools/*` member | Workspace repos | Error |
| **`UV-05`** | Wheel build config (`[tool.hatch.build.targets.wheel]` `packages = ["src/<pkg>"]` or `[tool.setuptools.packages.find]` `where = ["src"]`) scopes to `src/` and never includes `tools/` | Library/CLI repos | Error |
| **`UV-06`** | `requires-python` is declared in root `pyproject.toml` and matches or is compatible with all `tools/*/pyproject.toml` declarations | All 12 repos | Warning |
| **`UV-07`** | `[tool.uv.sources]` contains no local filesystem `path = ...` overrides for `ed-*` dependencies | All 12 repos | Error |
| **`UV-08`** | When `[tool.uv.workspace]` is present, `.github/workflows/ci.yml` runs `ruff`, `mypy`, and `pytest` covering `tools/*/src/` and `tools/*/tests/` | Workspace repos | Warning |
| **`UV-09`** | Every `tools/<name>/` workspace member contains `pyproject.toml`, `src/`, and `tests/` | Workspace repos | Warning |
| **`UV-10`** | `scripts/` contains operational/verification scripts only; Spec-Driven Code Generation packages live in `tools/` (`uv` workspace members) | All 12 repos | Info / Warning |
| **`UV-11`** | Uniform `.github/workflows/uv_invariants.yml` PR gate and `.pre-commit-config.yaml` `uv lock --check` hook are present | All 12 repos | Warning |
| **`UV-12`** | Built `.whl` archive (`uv build --wheel` + `zipfile` inspection) contains only `src/<pkg>` modules and `.dist-info/` metadata | Library/CLI repos | Error |
| **`UV-13`** | Built `.whl` archive excludes all build-plane, test, documentation, and LLM context paths (`tools/`, `scripts/`, `rules/`, `schemas/`, `tests/`, `docs/`, `architecture/`, `.agents/`, `GEMINI.md`, `AGENTS.md`, cross-referencing `RFC 0032` `CTX-10`) | Library/CLI repos | Error |

### 3.1 Wheel Isolation & Packaging Boundaries

A **Python wheel (`.whl`)** is the installable distribution archive produced by `uv build --wheel` (`hatchling` or `setuptools`) and consumed by `pip install`, `uv sync`, or `uv tool install`. **Wheel isolation** enforces a strict boundary between the **Runtime Plane** (what ships inside the `.whl` to downstream consumers) and the **Authoring / Build Plane** (what remains git-only in the repository).

#### Why Wheel Isolation Matters

1. **Dependency & Import Safety:** If `tools/`, `scripts/`, or `tests/` leak into a `.whl`, build-time scripts become importable at runtime and may pull in or fail on missing dev-only dependencies (`pyyaml`, `datamodel-code-generator`, scrapers).
2. **Minimal Artifact Size:** Excluding `rules/`, `schemas/`, empirical snapshots (`data/`), and `architecture/` keeps library wheels small and fast to install in CI and production hosts (`michael-desktop`).
3. **LLM Context & Governance Hygiene (`CTX-10`):** `GEMINI.md`, `AGENTS.md`, and `.agents/` exist for repository-level AI tooling and MUST stay tracked in git without polluting end-user `site-packages`.
4. **Config Parsing Is Not Enough:** Even when `packages = ["src/<pkg>"]` is set, `force-include`, `data-files`, or `include-package-data = true` can still pull non-`src/` files into a `.whl`. Only inspecting the actual built `.whl` zip entries (`UV-12` / `UV-13`) proves isolation.

#### Packaging Boundary Matrix

| Repository Path | Ships in `.whl`? | Plane & Rationale |
| :--- | :---: | :--- |
| `src/<package>/` (including `_generated/`) | **Yes** | Runtime Plane: library/CLI code and compiled domain artifacts. |
| `tools/*/` | **No** | Build Plane: Spec-Driven Code Generation `uv` workspace members. |
| `rules/`, `schemas/`, `data/` | **No** | Build Plane: declarative specs, raw vendor schemas, empirical corpora. |
| `scripts/` | **No** | Operational/Verification Plane: `verify.py`, release/audit helpers. |
| `tests/` | **No** | QA Plane: unit, contract, and architecture test suites. |
| `.agents/`, `GEMINI.md`, `AGENTS.md` | **No** | Agent Context Plane (`RFC 0032` `CTX-10`): repo-only AI guidance. |
| `docs/`, `architecture/` | **No** | Documentation & Engineering Governance Planes. |

---

## 4. Two-Stage Auditor Architecture (`ed-integration-smoke`)

Following the fleet audit pattern (`audit_facades.py`, `audit_clis.py`, `audit_agent_context.py`, `audit_mcp.py`), `ed-integration-smoke` implements two deterministic scripts:

### 4.1 Stage 1: `scripts/inspect_uv.py`

* **CLI:**
  * `uv run python scripts/inspect_uv.py --all`
  * `uv run python scripts/inspect_uv.py --package <name>`
* **Behavior:**
  1. Parses root `pyproject.toml` (`project.requires-python`, `project.dependencies`, `tool.uv.sources`, `tool.uv.workspace`, `tool.hatch.build`, `tool.setuptools.packages.find`).
  2. Checks root `uv.lock` git tracking (`git ls-files --error-unmatch uv.lock`) and scans for nested `tools/**/uv.lock`.
  3. Executes `uv lock --check --offline` (falling back to `uv lock --check` if needed, recording status and stderr without mutating `uv.lock`).
  4. Enumerates `tools/*/` directories, inspecting `pyproject.toml`, `src/`, and `tests/`.
  5. Scans `.github/workflows/*.yml` for `uv sync` flags (`--locked`, `--frozen`, `--all-packages`), `tools/*` coverage in `ruff`/`mypy`/`pytest`, and presence of `.github/workflows/uv_invariants.yml`.
  6. Checks `.pre-commit-config.yaml` and `scripts/verify.py` for `uv lock --check` / `UV-07` guards.
  7. Builds `.whl` into a temporary directory (`uv build --wheel`) for library/CLI packages and inspects zip entries for forbidden non-`src/` leaks (`UV-12`, `UV-13`).
* **Output:** Writes `.local/uv_dossier_<pkg>.json` per repository.

### 4.2 Stage 2: `scripts/audit_uv.py`

* **CLI:**
  * `uv run python scripts/audit_uv.py [--strict] [--package <name>] [--json] [--out .local/uv_audit.json]`
* **Behavior:**
  1. Evaluates `UV-01`..`UV-13` against each `.local/uv_dossier_<pkg>.json` (invoking `inspect_uv.py` logic if dossiers are missing).
  2. Renders a Rich summary table to stdout with columns:
     `Package | Workspace | Tools | Lock | CI Locked | UV Gate | Status | Findings`
  3. Emits machine-readable JSON to `.local/uv_audit.json` (and stdout when `--json` is passed).
  4. Exits `0` in warning mode (default) or `1` under `--strict` when any invariant fails.

---

## 5. Per-Repository Gate Standardization (`ed-*` Fleet)

To prevent `uv.lock` drift, local `path = ...` overrides, and wheel leaks **before** PRs merge, each of the 12 `ed-*` repositories enforces the following standardized gates:

1. **Dedicated GitHub Actions Gate (`.github/workflows/uv_invariants.yml`):**
   * Identical standalone workflow deployed across all 12 repositories, appearing as its own `uv-invariants` status check in the GitHub PR UI.
   * Runs on `push` (`main`) and `pull_request`:
     * Checks `UV-01` (root `uv.lock` present, zero `tools/**/uv.lock` files).
     * Runs `uv lock --check` (`UV-02`).
     * Verifies `[tool.uv.sources]` has no local `path = ...` overrides (`UV-07`).
     * Verifies static `src/` wheel scoping (`UV-05`).
     * Builds `.whl` via `uv build --wheel` into a temporary directory and inspects `zipfile` entries to enforce `UV-12` and `UV-13` (for all 11 library/CLI packages).
2. **Main CI Lockfile Enforcement (`.github/workflows/ci.yml`):**
   * Every `uv sync` invocation in `ci.yml` MUST pass `--locked` (or `--frozen`), plus `--all-packages` for workspace repositories (`UV-03`), ensuring main test jobs never resolve unpinned dependencies.
3. **Pre-Commit Hook (`.pre-commit-config.yaml`):**
   * Fast, offline local hooks triggered on `pyproject.toml` / `uv.lock` changes:
     * `uv lock --check` (`UV-02`)
     * *(Built-wheel inspection is intentionally excluded from pre-commit to keep commits sub-second.)*
4. **Local Verification (`scripts/verify.py`):**
   * Runs `uv lock --check` alongside `ruff`, `mypy`, and `pytest` (including `tools/*/tests/` for workspace repos) so drift is caught prior to `git push`.

---

## 6. Cross-Repo CI & Fleet Integration

Once implemented and all 12 `ed-*` repositories pass `UV-01`..`UV-13`:

1. **Self-Audit (`.github/workflows/ci.yml`):** Add `uv run python scripts/audit_uv.py --package ed-integration-smoke --strict`.
2. **Fleet Audit (`.github/workflows/fleet_audit.yml`):** Add `uv run python scripts/audit_uv.py --strict` across all 12 cloned `ed-*` repositories.
