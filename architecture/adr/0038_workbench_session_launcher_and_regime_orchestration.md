---
title: "ADR 0038: Workbench Session Launcher and Regime Orchestration"
tags: ["adr", "ed-integration-smoke", "ed-harness", "cli", "orchestration", "observability"]
created_at: "2026-12-27"
last_updated_at: "2026-12-27"
status: "accepted"
---

# ADR 0038: Workbench Session Launcher and Regime Orchestration

* **Status:** Accepted
* **Date:** 2026-12-27
* **Deciders:** `@mnaatjes`
* **Supersedes / Implements:** `architecture/rfcs/0021_workbench_session_launcher_and_regime_orchestration.md`
* **Related:**
  * `architecture/adr/0036_workbench_directory_topology_and_legacy_cleanup.md`
  * `architecture/adr/0037_deprecate_ui_workbench_prototypes.md`
  * `architecture/rfcs/0020_legacy_worker_decomposition_plan.md`
  * `architecture/rfcs/0022_cli_ui_standardization_and_tailer_library.md`

---

## 1. Context and Problem Statement

Following the removal of `ed-smoke-harness` ([ADR 0036](file:///home/michael/src/github.com/mnaatjes/ed-integration-smoke/architecture/adr/0036_workbench_directory_topology_and_legacy_cleanup.md)), operators must coordinate `observability/docker-compose.yml`, `ed-harness` (`v0.3.0`), and connection settings across play and analysis sessions. Reintroducing a `src/` multi-worker supervisor is prohibited ([RFC 0020](file:///home/michael/src/github.com/mnaatjes/ed-integration-smoke/architecture/rfcs/0020_legacy_worker_decomposition_plan.md)), and terminal dashboards/prototypes must remain independent for SSH usability on headless `prd-mgr-01`.

---

## 2. Decision

Adopt a thin, single-file control-plane launcher at `scripts/session.py` governed by the following architectural decisions:

### 2.1 Scope & Operational Regimes

* **`scripts/session.py` orchestrates 3 regimes:** `live` (`ed-harness capture`), `replay` (`ed-harness replay`), and `export` (`ed_harness.export_corpus_bundle()`), plus `down` to stop `observability/`.
* **`smoke` is out of scope:** `pytest -m smoke` remains an explicit test-runner verification workflow and is never auto-executed on session startup or wrapped by `session.py`.
* **No Prototype / Watcher Startup:** `scripts/session.py` never launches `prototypes/`, `dashboards/`, or `scripts/analytics/` watchers inside the session terminal; operators launch them independently in separate SSH/`tmux` panes.

### 2.2 Subprocess & Control-Plane Lifecycle

* **Single Mode-Specific Child:** `session.py` is not an always-running background daemon; it spawns one child process per invocation (`ed-harness capture` in `live` mode until `Ctrl+C`/`SIGTERM`, or `ed-harness replay --file <path>` in `replay` mode until EOF).
* **Startup Preflight (`<2s`):** Verifies `ed-telemetry` HTTP `/api/v1/health` (in `live` mode), Docker `otel-lgtm` readiness on ports `3000`/`4317` (when `--otel` is enabled), or corpus file existence (in `replay` mode).
* **Minimal Presentation Layer:** Terminal rendering sits behind a swappable `SessionStatus` + `SessionPresenter` boundary using `rich`, accommodating future migration to `scripts/lib/ui/` ([RFC 0022](file:///home/michael/src/github.com/mnaatjes/ed-integration-smoke/architecture/rfcs/0022_cli_ui_standardization_and_tailer_library.md)) without altering orchestration logic.

### 2.3 Default Execution Flow & Sinks (`live` & `replay`)

* **`live` default flow:** Runs `<2s` preflight against `ed-telemetry`, starts or resumes `observability/docker-compose.yml` (`otel-lgtm` for Grafana/OpenTelemetry unless `--no-otel` is passed), and launches `ed-harness capture`.
* **`live` default sinks:** **JSONL + SQLite + OTLP** are all enabled by default (`--out .local/captures/session_<YYYYMMDD_HHMMSS>.jsonl`, `--sqlite .local/captures/session_<YYYYMMDD_HHMMSS>.db`, and `--otlp http://localhost:4317`). Disable SQLite with `--no-sqlite` (or `capture.sqlite: false` in `session.yaml`) and OTLP with `--no-otel` (or `otel.enabled: false`). *(`ed-harness` has no separate non-delimited `JSON` sink.)*
* **`replay` defaults:** `--no-otel` by default unless `--otel` is passed.

### 2.4 Declarative Bundle Export (`bundles.yaml`)

* `session.py export` reads named batch profiles from `bundles.yaml` (via `pyyaml`) and supports CLI overrides (`--calculators`, `--categories`, `--source-dir`, `--out`, `--compress`).
* **Zero `ed-harness` Changes:** Calculator resolution and category filtering occur one layer up in `ed-integration-smoke` before calling `ed_harness.export_corpus_bundle()`.

### 2.5 Session Configuration & Precedence (`session.yaml`)

* `scripts/session.py` loads defaults from `session.yaml` (with optional gitignored `session.local.yaml` or `--config <path>`), following strict precedence:
  1. **CLI flags** (`--url`, `--api-key`, `--no-otel`, `--out`, `--sqlite`)
  2. **Environment variables** (`ED_TELEMETRY_URL`, `ED_TELEMETRY_API_KEY`)
  3. **YAML config** (`--config` -> `session.local.yaml` -> `session.yaml`)
  4. **Built-in defaults** (`http://localhost:8080`, `.local/captures/`, `http://localhost:4317`)
* **Verified `michael-desktop` Telemetry Defaults (observed `2026-12-27`):**
  * Host: `michael-desktop` (`michael-desktop.lan`, `192.168.1.214`)
  * Port / Health Endpoint: `http://michael-desktop:8080/api/v1/health` (`ed-telemetry` `v1.2.2`, `status: ok`)
  * Auth: No API key required by default (`api_key: null`; test keys supplied via `ED_TELEMETRY_API_KEY`, `--api-key`, or gitignored `session.local.yaml`).

### 2.6 Accompanying User-Facing Diátaxis Documentation

Implementation of `scripts/session.py` must ship with the following user-facing documentation under `docs/`:

1. **`docs/how-to/run_workbench_sessions.md`** (*How-To*): Step-by-step workflows for starting/stopping `live`, `replay`, and `export` sessions, editing `session.yaml` / `session.local.yaml` (`ed-telemetry` URL, port, API key), and configuring `bundles.yaml` profiles.
2. **`docs/reference/session_cli_and_config.md`** (*Reference*): Complete CLI subcommand/flag reference (`live`, `replay`, `export`, `down`), `session.yaml` and `bundles.yaml` schemas, configuration precedence rules, and available `ed_harness.core.calculators` + `DataCategory` values.
3. **`docs/how-to/collect_and_view_telemetry_in_grafana.md`** (*How-To update*): Update Section 3 to show `scripts/session.py live` as the primary workflow alongside manual `ed-harness capture`.

---

## 3. Consequences

* **Positive:** Single-command live/replay/export session startup with clear SSH control-plane health visibility and zero modifications to `ed-harness`.
* **Positive:** Reproducible YAML-driven export batches (`bundles.yaml`) and environment switching (`session.yaml`).
* **Constraint:** Requires adding `"pyyaml>=6.0"` to `ed-integration-smoke/pyproject.toml` and preserving `INV-WB-SEG-01` / `INV-WB-NO-LEGACY-01` boundary gates.
