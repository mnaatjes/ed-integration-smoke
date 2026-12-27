---
title: "ADR 0037: Deprecate and Remove UI Workbench Prototypes"
tags: ["adr", "ed-integration-smoke", "ed-ui", "cleanup", "prototypes"]
created_at: "2026-12-27"
last_updated_at: "2026-12-27"
status: "accepted"
---

# ADR 0037: Deprecate and Remove UI Workbench Prototypes

* **Status:** Accepted
* **Date:** 2026-12-27
* **Deciders:** `@mnaatjes`
* **Amends:** `architecture/adr/0036_workbench_directory_topology_and_legacy_cleanup.md`
* **Related:** `architecture/adr/0020_ed_ui_monorepo_architecture.md`

## 1. Context and Problem Statement

During the ADR 0036 workbench consolidation, legacy root-level UI directories (`dto/`, `use_cases/`, `widgets/`, `workbench/`) and one-off preview scripts (`preview_ui_elements.py`, `preview_cassette_futurism.py`, `preview_fsd_target.py`) were temporarily relocated into `prototypes/ui_workbench/`.

Because `ed-ui` (`ed-ui-core`, `ed-ui-tk`, `ed-ui-cli`) is slated for an upcoming standalone refactor, maintaining mock-driven UI workbench prototypes in `ed-integration-smoke` creates unnecessary surface area and drift against the future `ed-ui` component architecture. Live and replay operational views are now served by `dashboards/live_cockpit.py` and `dashboards/replay_explorer.py`.

## 2. Decision

Deprecate and remove `prototypes/ui_workbench/` and its dependent test/configuration entries from `ed-integration-smoke`:

1. **Delete `prototypes/ui_workbench/`:** Remove all 10 tracked files (`dto/`, `use_cases/`, `widgets/`, `workbench/`, `preview_ui_elements.py`, `preview_cassette_futurism.py`, `preview_fsd_target.py`).
2. **Update `tests/test_scripts.py`:** Remove the 4 `test_preview_ui_elements_*` and `test_preview_cassette_futurism_*` tests while retaining `test_tail_events_help`.
3. **Update `pyproject.toml`:** Remove the `"prototypes/ui_workbench/**"` rule under `[tool.ruff.lint.per-file-ignores]`.

## 3. Consequences

* **Positive:** Eliminates obsolete pre-refactor UI widget prototypes, mock DTOs, and preview tests from `ed-integration-smoke`.
* **Positive:** Keeps `prototypes/` focused on active domain workflows (`exobio_scout`, `frontier_scout`, `bayesian_pipeline`) and `dashboards/` focused on `ed-harness` live/replay views.
* **Neutral:** Future UI component experimentation will target the refactored `ed-ui` packages directly rather than `prototypes/ui_workbench/`.
