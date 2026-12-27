---
title: "RFC 0023: Session Tail Unification and Observer Architecture"
tags: ["rfc", "ed-integration-smoke", "session", "tail", "observability", "cli"]
created_at: "2026-12-27"
last_updated_at: "2026-12-27"
---

# RFC 0023: Session Tail Unification and Observer Architecture

* **Status:** Draft
* **Date:** 2026-12-27
* **Author:** `@mnaatjes`
* **References:**
  * `architecture/rfcs/0022_cli_ui_standardization_and_tailer_library.md`
  * `architecture/adr/0038_workbench_session_launcher_and_regime_orchestration.md`
  * `architecture/designs/SDD-015_workbench_session_launcher_and_regime_orchestration.md`

---

## 1. Context and Problem Statement

With **ADR 0038** and **SDD-015**, `scripts/session.py` became the single entry point for launching workbench regimes (`live`, `replay`, `export`, `down`) using `session.yaml` for host, port, and capture sink defaults.

However, live terminal inspection tools remain scattered under `scripts/analytics/`:

* `scripts/analytics/tail_events.py` (connects directly to `ed-telemetry` via `ed_event_client`)
* `scripts/analytics/watch_state.py` (projects `LocationState` and `ShipState` via `ed_state_client`)
* `scripts/analytics/tail_otel.py` (subprocess wrapper requiring `scripts/.local/otel-collector.yaml`)

Each script duplicates connection flags (`--base-url`, `--api-key`), Rich UI rendering, and error handling, and none of them read `session.yaml` or inspect the active `ed-harness` JSONL capture sinks.

Building on the shared presentation and tailer library defined in **RFC 0022** (`scripts/lib/ui/` and `scripts/lib/tailers.py`), this RFC specifies how to unify terminal tailing as a first-class **`session.py tail`** observer subcommand.

---

## 2. Architectural Principle: Control Plane vs. Observer Plane

`scripts/session.py` separates process lifecycle management from read-only inspection:

* **Control Plane (`live`, `replay`, `export`, `down`):** Starts, supervises, and stops `ed-harness` processes and the `ed-harness-otel-lgtm` Docker stack.
* **Observer Plane (`tail`):** Attaches in read-only mode to an already-running telemetry stream, local JSONL sink, or observability container from any terminal without restarting `ed-harness`.

Embedding tailers *inside* `session.py live` is explicitly rejected because it locks terminal views to the supervisor terminal and forces a session restart to switch inspection views.

---

## 3. Unified CLI Surface (`scripts/session.py tail`)

Add a `tail` subcommand to `scripts/session.py` that delegates rendering and stream consumption to `scripts/lib/tailers.py` and `scripts/lib/ui/`.

```text
.venv/bin/python scripts/session.py tail [OPTIONS]
```

### 3.1 Supported Views (`--view`)

| View | Source | Underlying Library / Adapter | Primary Purpose |
| :--- | :--- | :--- | :--- |
| `events` *(default)* | `ed-telemetry` SSE (`/api/v1/stream`) | `ed_event_client` | Inspect live raw/control/journal frames |
| `state` | `ed-telemetry` SSE (`/api/v1/stream`) | `ed_state_client` | Watch live `LocationState` and `ShipState` |
| `models` | `ed-telemetry` SSE or JSONL sink | `ed_client_core` + `ed_models` | Verify DTO hydration and schema validation |
| `sink` | `.local/captures/*.jsonl` | File tailer (`scripts/lib/tailers.py`) | Verify `ed-harness` disk writes in real time |
| `otel` | `ed-harness-otel-lgtm` container | `docker logs -f` wrapper | Verify OTel ingestion and container health |

### 3.2 Standardized Flags & Filters

All `--view` modes share common flags from RFC 0022 (`scripts/lib/tailers.py`), with defaults automatically hydrated from `session.yaml`:

* `--view <events|state|models|sink|otel>`: Selects the observer view (default: `events`).
* `--config <path>`: Path to `session.yaml` (default: repo root `session.yaml`).
* `--base-url <url>`: Overrides `telemetry.base_url` from `session.yaml`.
* `--topic <str>` / `--event <str>`: Filters SSE frames by server-side topic or `JournalEvent` name (`events` and `models` views).
* `--file <path>`: Explicit capture file for `--view sink` or `--view models` (defaults to the newest `.jsonl` file in `capture.out_dir`).
* `--include-historical`: Replays buffered `ed-telemetry` history on connect.
* `--limit <int>`: Stops automatically after `N` frames/records.
* `--json`: Emits newline-delimited JSON instead of Rich terminal tables for piping (`jq`, logs, CI checks).

---

## 4. System Topology & Integration with RFC 0022

`scripts/session.py` acts purely as the CLI router and configuration loader; all reusable rendering and stream logic lives in `scripts/lib/` (RFC 0022):

```text
scripts/
├── lib/                          # RFC 0022: Shared library layer
│   ├── ui/                       # Semantic Rich theme, borderless tables, Console factory
│   └── tailers.py                # Reusable SSE/file/container tailer primitives
└── session.py                    # ADR 0038 + RFC 0023: Control Plane + Observer `tail` router
```

### 4.1 Configuration Inheritance

When `scripts/session.py tail` runs without explicit overrides:

1. `telemetry.base_url` and `ED_TELEMETRY_API_KEY` are loaded via the existing `load_session_config()` path in `scripts/session.py`.
2. `capture.out_dir` (`.local/captures`) is scanned for the most recently modified `session_*.jsonl` file when `--view sink` is selected without `--file`.
3. `observability.container_name` (`ed-harness-otel-lgtm`) is targeted when `--view otel` is selected.

### 4.2 Decoupling Rules

* `scripts/lib/tailers.py` must remain callable by prototypes and tests without importing `scripts/session.py`.
* `scripts/session.py tail` must never mutate `session.yaml`, start Docker containers, or spawn `ed-harness`.
* `ed-harness` remains untouched; `session.py tail` consumes either `ed-telemetry` directly or `ed-harness` output artifacts (`*.jsonl`).

---

## 5. Migration & Deprecation of `scripts/analytics/`

Once `scripts/session.py tail` and `scripts/lib/tailers.py` are implemented:

1. **`scripts/analytics/tail_events.py`:** Replaced by `scripts/session.py tail --view events`.
2. **`scripts/analytics/watch_state.py`:** Replaced by `scripts/session.py tail --view state`.
3. **`scripts/analytics/tail_otel.py`:** Replaced by `scripts/session.py tail --view otel` (removing the stale `scripts/.local/otel-collector.yaml` dependency).

During a single transitional minor release, the `scripts/analytics/` entry points may remain as thin deprecation shims printing a warning and forwarding to `scripts/lib/tailers.py`, or be removed directly once user-facing `docs/how-to/` guides are updated.

---

## 6. Verification & Acceptance Criteria

Implementation (in a subsequent SDD/PR) will satisfy:

1. **Unit Tests (`tests/unit/`):**
   * Argument parsing and `session.yaml` default resolution for all five `--view` modes.
   * Newest-capture discovery for `--view sink` when `--file` is omitted.
   * `--json` and `NO_COLOR` non-TTY output behavior.
2. **Quality Gates:**
   * `.venv/bin/ruff check .`
   * `.venv/bin/mypy scripts/ tests/`
   * `.venv/bin/lint-imports`
   * `.venv/bin/pytest -m "not smoke"`
