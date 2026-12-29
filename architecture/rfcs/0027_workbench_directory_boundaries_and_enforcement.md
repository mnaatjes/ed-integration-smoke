---
title: "RFC 0027: Workbench Directory Boundaries and Enforcement Gaps"
tags: ["rfc", "invariants", "architecture", "ed-integration-smoke", "governance"]
created_at: "2026-12-29"
last_updated_at: "2026-12-29"
---

# RFC 0027: Workbench Directory Boundaries and Enforcement Gaps

* **Status:** Accepted (Promoted to `architecture/adr/0046_workbench_directory_boundaries_and_enforcement.md`)
* **Date:** 2026-12-29
* **Author:** `@mnaatjes`
* **References:**
  * `architecture/adr/0035_ed_harness_standalone_scaffold_and_invariants.md`
  * `architecture/rfcs/0018_ed_harness_architectural_invariants_catalog.md`
  * `architecture/rfcs/0019_ed_integration_smoke_workbench_and_ed_harness_adoption.md`
  * `ed-harness/architecture/rfcs/0006_sink_invariants_and_enforcement_gaps.md`
  * `pyproject.toml`

---

## 1. Context and Problem Statement

As `ed-integration-smoke` grows around the standalone `ed-harness` library, new tools (domain analyzers, tailers, dashboards, and calculators) risk drifting across directory boundaries inside the workbench. While `ed-harness` governs core sink and port invariants (see `ed-harness` RFC 0006), several workbench-level rules for `src/`, `scripts/`, `prototypes/`, and `incubator/` remain **uncodified** or **unenforced** by tooling in `ed-integration-smoke`.

This RFC establishes a single, enforceable reference for:

1. Where each class of code belongs in `ed-integration-smoke`.
2. Which uncodified conventions and enforcement gaps must be closed in `ed-integration-smoke`.

---

## 2. `ed-integration-smoke` Directory Boundaries

| Directory | Purpose | Allowed Dependencies | Forbidden Dependencies / Actions |
| :--- | :--- | :--- | :--- |
| **`src/` (`src/<package>/`)** | Reusable, testable workbench libraries (concrete `EnvelopeAnalyzerPort` / `BundleCalculatorPort` implementations, domain helpers) importable across `scripts/`, `tests/`, and `prototypes/`. | `ed-harness` public contracts, `ed-*` fleet packages, stdlib. | CLI argument parsing (`typer`), interactive TTY prompts, or direct `rich` console printing. |
| **`scripts/`** | CLI entrypoints (`session.py`), multi-ingress orchestration (`lib/ingress_runners.py`), tailers (`lib/tailers.py`), and terminal UI formatting (`lib/ui/`). | `src/` subpackages, `ed-harness`, `typer`, `rich`, `ed-*` fleet clients. | Housing reusable analytical algorithms or domain calculators that belong in `src/` or `prototypes/`. |
| **`prototypes/`** | Experimental domain calculators, scouts, and one-off research scripts (`bayesian_pipeline`, `exobio_scout`, `frontier_scout`). | `ed-harness` captures/public ports, `src/` subpackages, `ed-*` fleet models (`INV-PROTO-ONEWAY-01`). | Being imported by `ed-harness`, `scripts/session.py` core, or production `ed-*` fleet packages (`INV-PROTO-ONEWAY-01`). |
| **`incubator/` (and `incubators/`)** | Staging area for pre-graduation domain modules awaiting extraction to standalone fleet packages (`INV-PROTO-GRAD-01`). | Same as `prototypes/` during incubation. | Remaining duplicated (`incubator/` vs. `incubators/`) or being imported by `ed-harness`. |

---

## 3. Uncodified Conventions & Enforcement Gaps in `ed-integration-smoke`

The following boundaries are currently maintained by convention only and require explicit codification and automated checks:

1. **`import-linter` Not Configured:** `import-linter>=2.1` is declared in `pyproject.toml` `[dependency-groups].dev`, but no `[tool.importlinter]` contracts exist yet. We must add `import-linter` contracts enforcing:
   * `src/` subpackages cannot import `scripts/` or `prototypes/`.
   * `scripts/` cannot import `prototypes/`.
   * `prototypes/` cannot import `scripts/`.
2. **`src/` Excluded from Standard Verification:** `GEMINI.md` and `verify-all` currently run `.venv/bin/mypy scripts/ tests/`. Whenever modules are added under `src/`, verification must run `.venv/bin/mypy src/ scripts/ tests/`.
3. **Dual `incubator/` and `incubators/` Directories:** Both `incubator/` (legacy `README.md`) and `incubators/` (empty `__init__.py`) exist at the repo root. Consolidate onto a single canonical `incubator/` directory and remove `incubators/`.
4. **Report & Sidecar Output Hygiene (`.local/`):** Analyzer summary reports and sidecar logs must write strictly under `.local/reports/` and `.local/logs/` (never polluting tracked directories or `.local/captures/*.jsonl` domain capture streams).
5. **Test Isolation from Live `.local/` Artifacts:** Unit tests in `tests/` must never read or append to `.local/logs/harness_events.jsonl` or `.local/captures/` (as fixed for `harness_log_path` in PR #74); enforce via `tmp_path` fixtures.

---

## 4. Proposed Enforcement Checklist

1. Add `[tool.importlinter]` contracts to `ed-integration-smoke/pyproject.toml` and include `.venv/bin/lint-imports` in `verify-all`.
2. Update `verify-all` and `GEMINI.md` to type-check `src/` alongside `scripts/` and `tests/`.
3. Consolidate `incubators/` into `incubator/` in a cleanup PR.
