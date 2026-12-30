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

## 3. Fleet `uv` Invariants (`UV-01`..`UV-10`)

| ID | Invariant | Scope | Severity |
| :--- | :--- | :--- | :--- |
| **`UV-01`** | Root `uv.lock` exists, is tracked in git, and no nested `tools/**/uv.lock` exists | All 12 repos | Error |
| **`UV-02`** | `uv lock --check` exits `0` (zero drift between `pyproject.toml` manifests and `uv.lock`) | All 12 repos | Error |
| **`UV-03`** | `.github/workflows/ci.yml` invokes `uv sync` with `--locked` (or `--frozen`), plus `--all-packages` if workspace is configured | All 12 repos | Error |
| **`UV-04`** | If `tools/` contains subpackages, root `pyproject.toml` declares `[tool.uv.workspace] members = ["tools/*"]` (or explicit list covering all `tools/*` dirs) and root `[project.dependencies]` does not depend on any `tools/*` member | Workspace repos | Error |
| **`UV-05`** | Wheel build config (`[tool.hatch.build.targets.wheel]`) scopes to `src/<pkg>` (or excludes `tools/`, `rules/`, `schemas/`) and does not package `tools/` into wheels | Library/CLI repos | Error |
| **`UV-06`** | `requires-python` is declared in root `pyproject.toml` and matches or is compatible with all `tools/*/pyproject.toml` declarations | All 12 repos | Warning |
| **`UV-07`** | `[tool.uv.sources]` contains no local filesystem `path = ...` overrides for `ed-*` dependencies | All 12 repos | Error |
| **`UV-08`** | When `[tool.uv.workspace]` is present, `.github/workflows/ci.yml` runs `ruff`, `mypy`, and `pytest` covering `tools/*/src/` and `tools/*/tests/` | Workspace repos | Warning |
| **`UV-09`** | Every `tools/<name>/` workspace member contains `pyproject.toml`, `src/`, and `tests/` | Workspace repos | Warning |
| **`UV-10`** | `scripts/` contains operational/verification scripts only; Spec-Driven Code Generation packages live in `tools/` (`uv` workspace members) | All 12 repos | Info / Warning |

---

## 4. Two-Stage Auditor Architecture (`ed-integration-smoke`)

Following the fleet audit pattern (`audit_facades.py`, `audit_clis.py`, `audit_agent_context.py`, `audit_mcp.py`), `ed-integration-smoke` will implement two deterministic scripts:

### 4.1 Stage 1: `scripts/inspect_uv.py`

* **CLI:**
  * `uv run python scripts/inspect_uv.py --all`
  * `uv run python scripts/inspect_uv.py --package <name>`
* **Behavior:**
  1. Parses root `pyproject.toml` (`project.requires-python`, `project.dependencies`, `tool.uv.sources`, `tool.uv.workspace`, `tool.hatch.build`).
  2. Checks root `uv.lock` git tracking (`git ls-files --error-unmatch uv.lock`) and scans for nested `tools/**/uv.lock`.
  3. Executes `uv lock --check --offline` (falling back to `uv lock --check` if needed, recording status and stderr without mutating `uv.lock`).
  4. Enumerates `tools/*/` directories, inspecting `pyproject.toml`, `src/`, and `tests/`.
  5. Scans `.github/workflows/*.yml` for `uv sync` flags (`--locked`, `--frozen`, `--all-packages`) and `tools/*` coverage in `ruff`/`mypy`/`pytest`.
* **Output:** Writes `.local/uv_dossier_<pkg>.json` per repository.

### 4.2 Stage 2: `scripts/audit_uv.py`

* **CLI:**
  * `uv run python scripts/audit_uv.py [--strict] [--package <name>] [--json] [--out .local/uv_audit.json]`
* **Behavior:**
  1. Evaluates `UV-01`..`UV-10` against each `.local/uv_dossier_<pkg>.json` (invoking `inspect_uv.py` logic if dossiers are missing).
  2. Renders a Rich summary table to stdout with columns:
     `Package | Workspace | Tools | Lock Check | CI Locked | Status | Findings`
  3. Emits machine-readable JSON to `.local/uv_audit.json` (and stdout when `--json` is passed).
  4. Exits `0` in warning mode (default) or `1` under `--strict` when any invariant fails.

---

## 5. CI & Fleet Integration

Once implemented and all 12 `ed-*` repositories pass `UV-01`..`UV-10`:

1. **Self-Audit (`.github/workflows/ci.yml`):** Add `uv run python scripts/audit_uv.py --package ed-integration-smoke --strict`.
2. **Fleet Audit (`.github/workflows/fleet_audit.yml`):** Add `uv run python scripts/audit_uv.py --strict` across all 12 cloned `ed-*` repositories.
