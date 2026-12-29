---
title: "ADR 0046: Workbench Directory Boundaries and Enforcement"
tags: ["adr", "invariants", "architecture", "ed-integration-smoke", "governance"]
created_at: "2026-12-29"
last_updated_at: "2026-12-29"
status: "accepted"
---

# ADR 0046: Workbench Directory Boundaries and Enforcement

* **Status:** Accepted
* **Date:** 2026-12-29
* **Deciders:** `@mnaatjes`
* **Promoted From:** `architecture/rfcs/0027_workbench_directory_boundaries_and_enforcement.md`
* **References:**
  * `architecture/adr/0035_ed_harness_standalone_scaffold_and_invariants.md`
  * `architecture/adr/0036_workbench_directory_topology_and_legacy_cleanup.md`
  * `architecture/rfcs/0018_ed_harness_architectural_invariants_catalog.md`
  * `ed-harness/architecture/adr/0011_sink_invariants_and_enforcement.md`
  * `pyproject.toml`

---

## 1. Context and Problem Statement

`ed-integration-smoke` hosts CLI runners (`scripts/`), reusable workbench libraries (`src/`), experimental scouts/calculators (`prototypes/`), and pre-graduation modules (`incubator/`). While `ed-harness` ADR 0011 enforces core sink and wheel invariants inside `ed-harness`, `ed-integration-smoke` needs binding, tool-enforced directory boundaries so analyzers, tailers, and prototypes do not tangle across layers.

---

## 2. Decision

We adopt the directory boundaries and enforcement rules from RFC 0027 as binding constraints for `ed-integration-smoke`:

### 2.1 Directory Boundaries

| Directory | Purpose | Allowed Dependencies | Forbidden Dependencies / Actions |
| :--- | :--- | :--- | :--- |
| **`src/` (`src/<package>/`)** | Reusable, testable workbench libraries (concrete `EnvelopeAnalyzerPort` / `BundleCalculatorPort` implementations, domain helpers) importable across `scripts/`, `tests/`, and `prototypes/`. | `ed-harness` public contracts, `ed-*` fleet packages, stdlib. | Importing `scripts/` or `prototypes/`; CLI argument parsing (`typer`) or direct `rich` console printing. |
| **`scripts/`** | CLI entrypoints (`session.py`), multi-ingress orchestration (`lib/ingress_runners.py`), tailers (`lib/tailers.py`), and terminal UI formatting (`lib/ui/`). | `src/` subpackages, `ed-harness`, `typer`, `rich`, `ed-*` fleet clients. | Importing `prototypes/`; housing reusable analytical algorithms that belong in `src/` or `prototypes/`. |
| **`prototypes/`** | Experimental domain calculators, scouts, and one-off research scripts (`bayesian_pipeline`, `exobio_scout`, `frontier_scout`). | `ed-harness` captures/public ports, `src/` subpackages, `ed-*` fleet models (`INV-PROTO-ONEWAY-01`). | Importing `scripts/`; being imported by `ed-harness`, `scripts/`, or production `ed-*` fleet packages (`INV-PROTO-ONEWAY-01`). |
| **`incubator/`** | Canonical staging area for pre-graduation domain modules awaiting extraction to standalone fleet packages (`INV-PROTO-GRAD-01`). | Same as `prototypes/` during incubation. | Maintaining duplicate `incubators/` directory; being imported by `ed-harness`. |

### 2.2 Required Enforcement Actions

1. **Configure `import-linter`:** Add `[tool.importlinter]` contracts in `pyproject.toml` enforcing `src/` ↛ `scripts/`/`prototypes/`, `scripts/` ↛ `prototypes/`, and `prototypes/` ↛ `scripts/`, and run `.venv/bin/lint-imports` in `verify-all`.
2. **Type-Check `src/`:** Update `verify-all` and `GEMINI.md` to run `.venv/bin/mypy src/ scripts/ tests/`.
3. **Consolidate `incubator/`:** Remove duplicate `incubators/` directory and retain `incubator/` as the single canonical staging root.
4. **Enforce `.local/` & Test Isolation:** Write analyzer reports to `.local/reports/` and sidecar logs to `.local/logs/`, and require `tests/` to isolate all file I/O via `tmp_path` fixtures.

### 2.3 Automated Enforcement Gates (`.pre-commit` & GitHub Actions CI)

To prevent boundary regressions from reaching `main`, ADR 0046 adds two automated gates:

1. **Local Pre-Commit Gate (`.pre-commit-config.yaml`):** Runs fast, offline checks on every commit:
   * Hygiene & formatting (`trailing-whitespace`, `end-of-file-fixer`, `ruff`, `ruff-format`).
   * Local architectural boundary checks (`.venv/bin/lint-imports` and `.venv/bin/pytest tests/architecture/test_workbench_boundaries.py`).
2. **PR Merge Gate (`.github/workflows/ci.yml`):** Runs on pull requests and pushes to `main`:
   * Installs locked dependencies via `uv sync --frozen` (supporting `GH_PAT` / git credentials if any `[tool.uv.sources]` fleet repositories are private).
   * Runs `.venv/bin/ruff check .`, `.venv/bin/mypy scripts/ tests/` (and `src/` once populated), `.venv/bin/lint-imports`, and `.venv/bin/pytest -m "not smoke"`.

---

## 3. Consequences

* **Positive:** Clean import DAG across `src/`, `scripts/`, and `prototypes/`, automated `import-linter` enforcement, and zero test pollution of `.local/` runtime artifacts.
* **Negative:** Requires maintaining `[tool.importlinter]` contracts in `pyproject.toml` when new top-level packages are introduced.
