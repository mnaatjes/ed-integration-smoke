---
title: "RFC 0021: Workbench Session Launcher and Regime Orchestration"
tags: ["rfc", "ed-integration-smoke", "ed-harness", "cli", "orchestration", "observability"]
created_at: "2026-12-27"
last_updated_at: "2026-12-27"
status: "accepted"
---

# RFC 0021: Workbench Session Launcher and Regime Orchestration

* **Status:** Accepted (`architecture/adr/0038_workbench_session_launcher_and_regime_orchestration.md`)
* **Date:** 2026-12-27
* **Author:** `@mnaatjes`
* **References:**
  * `architecture/adr/0038_workbench_session_launcher_and_regime_orchestration.md`
  * `architecture/adr/0036_workbench_directory_topology_and_legacy_cleanup.md`
  * `architecture/adr/0037_deprecate_ui_workbench_prototypes.md`
  * `architecture/rfcs/0020_legacy_worker_decomposition_plan.md`

---

## 1. Context and Problem Statement

With `ed-smoke-harness` removed ([ADR 0036](file:///home/michael/src/github.com/mnaatjes/ed-integration-smoke/architecture/adr/0036_workbench_directory_topology_and_legacy_cleanup.md)), `ed-integration-smoke` relies on `ed-harness` (`v0.3.0`) for telemetry collection, offline replay, and bundle export, alongside local observability (`observability/`) and workbench viewers (`dashboards/`, `prototypes/`, `scripts/analytics/`).

Starting a play or analysis session currently requires manually coordinating multiple commands across terminals (starting `observability/docker-compose.yml`, running `ed-harness capture --url ... --out ... --otlp ...`, and verifying endpoints). At the same time, reintroducing a `src/` multi-worker supervisor would recreate the `ed-smoke-harness` anti-pattern ([RFC 0020](file:///home/michael/src/github.com/mnaatjes/ed-integration-smoke/architecture/rfcs/0020_legacy_worker_decomposition_plan.md)).

This RFC proposes a **thin, single-file session launcher** (`scripts/session.py`) that prepares the environment, manages `observability/` and `ed-harness` subprocesses, and renders a live **control-plane health display** in the terminal—leaving prototypes, terminal dashboards, and `tail_*` scripts to run independently in separate SSH/tmux terminals.

---

## 2. Operational Regimes

`scripts/session.py` orchestrates three operational session regimes (`live`, `replay`, `export`). *(Test-suite verification via `pytest -m smoke` is **outside** `session.py` scope and remains an explicit `pytest` command.)*

| Regime | Purpose | Primary Tool | When Used |
| :--- | :--- | :--- | :--- |
| **`live` (Capture)** | Stream real-time events from `ed-telemetry` into durable sinks and OTLP observability | `ed-harness capture` | While *Elite Dangerous* is running |
| **`replay` (Offline Stream)** | Re-stream a saved `.jsonl` / `.jsonl.gz` corpus through `JsonlReplayIngressAdapter` | `ed-harness replay` / `--replay` | Offline debugging, prototype iteration, and OTLP replay |
| **`export` (Batch Bundle)** | Run Stage 2 `BundleCalculatorPort` calculators over a saved corpus into a portable bundle | `export_corpus_bundle()` / `ed-harness export` | Post-session summary generation and cross-session inspection |

---

## 3. Orchestratable vs. Independent Components

### 3.1 Managed by `scripts/session.py` (Control Plane)

1. **Observability Stack (`observability/docker-compose.yml`):**
   * Runs `grafana/otel-lgtm` on ports `3000` (Grafana web UI), `4317` (OTLP gRPC), and `4318` (OTLP HTTP) with provisioned dashboard `ED Harness Capture Overview` (`observability/grafana/dashboards/ed_harness_overview.json`).
2. **Telemetry Harvester (`ed-harness` CLI / `export_corpus_bundle`):**
   * `ed-harness capture`: Fans out live `ed-telemetry` events to JSONL, SQLite, and OTLP gRPC in one process.
   * `ed-harness replay`: Replays saved `.jsonl` corpora to sinks or OTLP.
   * `export_corpus_bundle()`: Executes Stage 2 bundle export with selectable calculators.

### 3.2 Run Independently by the Operator (Separate Terminal / Web UI)

The Session CLI **does not** launch terminal dashboards, prototypes, or `tail_*` watchers inside the session terminal (especially important over SSH on headless `prd-mgr-01`). Instead, the Session CLI ensures the data streams, files, and endpoints are active, and the user runs viewers in a separate terminal or browser:

1. **Grafana Web UI (`http://<host>:3000`):** Primary remote-friendly observability view over SSH/LAN.
2. **Domain Dashboards (`dashboards/`):**
   * **`dashboards/live_cockpit.py`:** Temporary Rich terminal cockpit consuming `IngressPort` (`--replay`; scheduled for a standalone UI/content refactor).
   * **`dashboards/replay_explorer.py`:** Offline analytical CLI backed by in-memory **DuckDB** (`read_json_auto`) and Rich. Given `--jsonl <file.jsonl>`, it aggregates event topic frequencies; given `--bundle <manifest.json>`, it renders exported Stage 2 bundle summaries without a running database or live game.
3. **Prototypes (`prototypes/`):**
   * `prototypes/exobio_scout/src/exobio_scout/bayesian_regimes.py` (`exobio_bayesian_watch`): Run independently in another terminal with `--live` or `--replay <session.jsonl>`.
4. **Analytics Watchers (`scripts/analytics/`):**
   * `tail_events.py`, `tail_otel.py`, `watch_state.py`: Lightweight terminal inspection scripts run independently. Shared CLI UI/tailer standardization is spun off to **RFC 0022** (`architecture/rfcs/0022_cli_ui_standardization_and_tailer_library.md`).

### 3.3 Regime & Tooling Compatibility Matrix

| Component | Live | Offline / Replay | Batch Export | Notes |
| :--- | :---: | :---: | :---: | :--- |
| **`observability/` (Grafana OTel-LGTM)** | Yes | Yes | No | Receives OTLP from both `capture --otlp` and `replay --otlp` |
| **`ed-harness capture`** | Yes | No | No | Live `ed-telemetry` SSE/HTTP -> JSONL / SQLite / OTLP |
| **`ed-harness replay`** | No | Yes | No | Saved `.jsonl`/`.jsonl.gz` -> sinks / OTLP |
| **`ed-harness export` (`export_corpus_bundle`)** | No | No | Yes | Saved corpus directory -> Stage 2 bundle |
| **`dashboards/live_cockpit.py`** | Planned | Yes | No | Consumes `IngressPort` (`--replay` today) |
| **`dashboards/replay_explorer.py`** | No | Yes | Yes | DuckDB queries on `.jsonl` and exported `manifest.json` |
| **`exobio_bayesian_watch`** | Yes | Yes | No | `IngressPort` (`--live` or `--replay`) |
| **`frontier_scout` / `exobio_scout` CLI** | Yes | Yes | No | Queries `ed-telemetry` state or `--system` + EDSM/Spansh |
| **`scripts/analytics/` (`tail_*`, `watch_state`)** | Yes | No | No | Tails live `ed-telemetry` / OTel streams |
| **`tests/replay/`** | No | Yes | Yes | Offline `pytest` using `ed-harness` `pytest11` fixtures |
| **`tests/smoke/`** | Yes | No | No | On-demand live fleet checks (`pytest -m smoke`) |

---

## 4. Default Behavior & Export Selection Criteria

### 4.1 Live Regime Defaults

When the operator runs `session.py live`, defaults favor **zero data loss + immediate Grafana observability** without redundant disk bloat:

* **JSONL Sink (`--out`): Enabled by default** -> writes to `.local/captures/session_<YYYYMMDD_HHMMSS>.jsonl` (gitignored, append-only, replayable).
* **OTLP Sink (`--otlp`): Enabled by default (`http://localhost:4317`)** -> starts `observability/docker-compose.yml` if not already running (disable with `--no-otel`).
* **SQLite Sink (`--sqlite`): Opt-in (`--sqlite`)** -> disabled by default to avoid duplicating JSONL captures unless SQLite staging is explicitly needed.
* **No Embedded Dashboard UI:** The terminal stays focused on session startup, sink paths, and live process health.

### 4.2 Replay Regime Defaults

* **`session.py replay <file.jsonl>`:** Defaults to `--no-otel` unless `--otel` is passed; streams `<file.jsonl>` via `ed-harness replay` (for OTLP/sink testing) while printing progress and active paths so prototypes can read `<file.jsonl>` in parallel.

### 4.3 Export Regime Selection Criteria (`session.py export`)

Passing 6–8 calculator names on every CLI invocation is error-prone. `scripts/session.py export` should support **named batch profiles in a YAML config file (`bundles.yaml`, parsed with `pyyaml`)** plus optional CLI overrides, **with zero changes required in `ed-harness`**:

1. **Layering Boundary (`ed-integration-smoke` only):**
   * `ed-harness` remains unchanged—`ed_harness.export_corpus_bundle()` already accepts `calculators: Sequence[BundleCalculatorPort] | None`.
   * `scripts/session.py` parses `bundles.yaml` in `ed-integration-smoke`, maps calculator names to `ed_harness.core.calculators.*` instances, applies any category filters, and passes them into `export_corpus_bundle()`.
2. **Declarative Bundle Profiles (`bundles.yaml`):**
   * Define repeatable named profiles (`default`, `exobio_audit`, `latency_audit`), each specifying `calculators`, `categories`, `source_dir`, and `compress`.
   * Run a batch with one command: `session.py export --profile exobio_audit`.
3. **CLI Override Flags (for ad-hoc runs):**
   * `--calculators`: `all` (default), `builtin`, `extended`, or comma-separated names from `ed_harness.core.calculators`:
     * Built-in: `CoOccurrenceCalculator`, `FrequencyCalculator`
     * Extended: `HydrationCoverageCalculator`, `PayloadSizeAndDedupCalculator`, `PropertyInventoryCalculator`, `RuleOutcomeSummaryCalculator`, `SessionProgressionCalculator`, `StatusFlagCoOccurrenceCalculator`
   * `--categories`: Filter by `ed_harness.DataCategory` (`raw_telemetry`, `hydrated_model`, `rule_outcome`, `observability_metric`).
   * `--source-dir` (default `.local/captures`), `--out` (default `.local/bundles/<timestamp>`), and `--compress` (`.jsonl.gz`).

### 4.4 Session Configuration & Precedence (`session.yaml`)

`scripts/session.py` should load connection and sink defaults from a YAML config file (`session.yaml`, with an optional gitignored `session.local.yaml` or `--config <path>` override) so switching between `michael-desktop`, localhost, or API-key-protected servers does not require editing code or repeating flags:

```yaml
telemetry:
  url: "http://michael-desktop:8080"
  api_key: null          # Optional; prefer ED_TELEMETRY_API_KEY or --api-key for secrets
otel:
  enabled: true
  endpoint: "http://localhost:4317"
capture:
  out_dir: ".local/captures"
  sqlite: false
```

**Configuration Precedence (highest wins):**
1. **CLI Flags:** `--url`, `--api-key`, `--no-otel`, `--out`, `--sqlite`
2. **Environment Variables:** `ED_TELEMETRY_URL`, `ED_TELEMETRY_API_KEY`
3. **YAML Config:** `--config <path>` -> `session.local.yaml` (gitignored) -> `session.yaml`
4. **Built-in Defaults:** `http://localhost:8080`, `.local/captures/`, OTLP `http://localhost:4317`

*(Secrets Hygiene: Keep `session.yaml` free of real API keys; pass test keys via `ED_TELEMETRY_API_KEY`, `--api-key`, or gitignored `session.local.yaml`.)*

---

## 5. Execution Flow & Live Health Monitoring

### 5.1 Execution Flow

```mermaid
flowchart TD
    A["User runs: session.py live, replay, export, or down"] --> B["Preflight Checks (<2s): ed-telemetry HTTP, Docker/OTLP, or Corpus File"]
    B -->|Failed| C["Print Rich Diagnostic and Exit Non-Zero"]
    B -->|Passed| D{"--otel enabled?"}
    D -->|Yes| E["Ensure observability/docker-compose.yml is up on ports 3000 and 4317"]
    D -->|No| F["Skip Docker"]
    E --> G["Spawn mode-specific ed-harness child: capture or replay"]
    F --> G
    G --> H["Render Live Control-Plane Health Table: PID, uptime, file size, Grafana URL"]
    H --> I["Separate Terminal: User runs prototypes, replay_explorer, or tail scripts"]
    H -->|Ctrl+C, SIGTERM, or EOF| J["Terminate ed-harness cleanly and flush sinks"]
```

**Subprocess Lifecycle Note:** `ed-harness` is **not** an always-running background daemon across modes. `session.py` spawns exactly one child process for the chosen regime:
* In **`live` mode**, it spawns `ed-harness capture` (runs continuously until `Ctrl+C` / `SIGTERM`).
* In **`replay` mode**, it spawns `ed-harness replay --file <path>` (streams the file to configured sinks/OTLP and exits automatically at EOF).

### 5.2 Startup Preflight vs. Smoke Tests

* **Startup Preflight (Always Runs, `<2s`):** Lightweight `GET <url>/api/v1/health` (or `/api/v1/state`) and Docker port checks. Fast, non-intrusive, and does **not** run `pytest`.
* **Smoke Tests (`pytest -m smoke`):** Outside `scripts/session.py` scope. Run `.venv/bin/pytest -m smoke` directly when verifying live fleet integration after dependency upgrades.

### 5.3 Minimal CLI Presentation Layer & Health Loop

To keep `scripts/session.py` decoupled from future `scripts/lib/ui/` work (**RFC 0022**), all terminal rendering inside `scripts/session.py` sits behind a thin, swappable presenter boundary (a `SessionStatus` snapshot dataclass + `SessionPresenter` / `render_status(snapshot)` helper using `rich.table.Table` and `rich.console.Console`):

* **Swappable Boundary:** Business/orchestration logic produces pure `SessionStatus` data (PID, uptime, `.jsonl` path/bytes, `otel-lgtm` state, Grafana URL); the presenter formats it cleanly for SSH terminals and can later be swapped to import `scripts/lib/ui/` without changing orchestration logic.
* **Signal Handling:** Traps `SIGINT` / `SIGTERM` to forward termination to `ed-harness` and flush sinks cleanly without leaving orphan processes.

---

## 6. Architectural Constraints & Non-Goals

* **No `src/` Package:** `scripts/session.py` lives strictly under `scripts/` (`subprocess` / `urllib` / `rich` / `pyyaml` only). It must not reintroduce worker registries, custom IPC protocols, or SQLite diagnostics stores.
* **Boundary Compliance:** Must preserve `INV-WB-SEG-01`, `INV-WB-NO-LEGACY-01`, and `.importlinter` contracts (`tests/architecture/test_workbench_invariants.py`).
* **Testability:** Unit tests under `tests/unit/` must verify CLI argument parsing, `bundles.yaml` profile loading, calculator selection, default sink path generation, and preflight/subprocess command construction using mocks without requiring Docker or a live game.

---

## 7. Next Steps

1. Review and merge PR #54 (RFC 0021).
2. Implement `scripts/session.py`, `bundles.yaml`, and `tests/unit/test_session_launcher.py` behind a dry-run verification plan.
3. Review RFC 0022 (`architecture/rfcs/0022_cli_ui_standardization_and_tailer_library.md`) for shared `scripts/lib/ui/` and tailer standardization.
