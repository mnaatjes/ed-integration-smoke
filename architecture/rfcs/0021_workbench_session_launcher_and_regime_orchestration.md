---
title: "RFC 0021: Workbench Session Launcher and Regime Orchestration"
tags: ["rfc", "ed-integration-smoke", "ed-harness", "cli", "orchestration", "observability"]
created_at: "2026-12-27"
last_updated_at: "2026-12-27"
status: "draft"
---

# RFC 0021: Workbench Session Launcher and Regime Orchestration

* **Status:** Draft
* **Date:** 2026-12-27
* **Author:** `@mnaatjes`
* **References:**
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

`ed-integration-smoke` operates across four distinct regimes:

| Regime | Purpose | Primary Tool | When Used |
| :--- | :--- | :--- | :--- |
| **`live` (Capture)** | Stream real-time events from `ed-telemetry` into durable sinks and OTLP observability | `ed-harness capture` | While *Elite Dangerous* is running |
| **`replay` (Offline Stream)** | Re-stream a saved `.jsonl` / `.jsonl.gz` corpus through `JsonlReplayIngressAdapter` | `ed-harness replay` / `--replay` | Offline debugging, prototype iteration, and OTLP replay |
| **`export` (Batch Bundle)** | Run Stage 2 `BundleCalculatorPort` calculators over a saved corpus into a portable bundle | `export_corpus_bundle()` / `ed-harness export` | Post-session summary generation and cross-session inspection |
| **`smoke` (On-Demand Verification)** | Verify live fleet endpoints, schema hydration, and stream contracts | `pytest -m smoke` | Explicit verification after fleet package updates or debugging (not run automatically at session startup) |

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
   * `tail_events.py`, `tail_otel.py`, `watch_state.py`: Lightweight terminal inspection scripts run independently.
   * **Planned Standardization (`scripts/lib/`):** Follow-up work should extract shared CLI flags (`--url`, `--endpoint`, `--json`), `ed-telemetry` connection helpers, and unified Rich borderless output formatting into `scripts/lib/` so all `tail_*` / `watch_*` scripts share a consistent interface.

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

Because the bare `ed-harness export` CLI currently exposes `--source-dir`, `--out`, and `--compress`, `scripts/session.py export` should invoke `ed_harness.export_corpus_bundle()` directly so the user can select:

1. **Calculators (`--calculators`):**
   * **`all`** (default) or **`builtin`** / **`extended`**, or comma-separated names from `ed_harness.core.calculators`:
     * Built-in: `CoOccurrenceCalculator`, `FrequencyCalculator`
     * Extended: `HydrationCoverageCalculator`, `PayloadSizeAndDedupCalculator`, `PropertyInventoryCalculator`, `RuleOutcomeSummaryCalculator`, `SessionProgressionCalculator`, `StatusFlagCoOccurrenceCalculator`
2. **Data Categories (`--categories`):**
   * Filter or group by `ed_harness.DataCategory`: `raw_telemetry`, `hydrated_model`, `rule_outcome`, `observability_metric` (applied before export when a subset of envelope categories is requested).
3. **Output Options:** `--source-dir` (default `.local/captures`), `--out` (default `.local/bundles/<timestamp>`), and `--compress` (`.jsonl.gz`).

---

## 5. Execution Flow & Live Health Monitoring

### 5.1 Execution Flow

```mermaid
flowchart TD
    A["User runs: session.py live | replay | export | down"] --> B["Preflight Checks (<2s): ed-telemetry HTTP, Docker/OTLP, or Corpus File"]
    B -->|Failed| C["Print Rich Diagnostic & Exit Non-Zero"]
    B -->|Passed| D{"--otel enabled?"}
    D -->|Yes| E["Ensure observability/docker-compose.yml is up (ports 3000, 4317)"]
    D -->|No| F["Skip Docker"]
    E --> G["Spawn ed-harness capture/replay subprocess"]
    F --> G
    G --> H["Render Live Control-Plane Health Table (PID, uptime, file size, Grafana URL)"]
    H --> I["Separate Terminal: User runs prototypes / replay_explorer / tail_* as needed"]
    H -->|Ctrl+C / SIGTERM| J["Terminate ed-harness cleanly & flush sinks"]
```

### 5.2 Startup Preflight vs. Smoke Tests

* **Startup Preflight (Always Runs, `<2s`):** Lightweight `GET <url>/api/v1/health` (or `/api/v1/state`) and Docker port checks. Fast, non-intrusive, and does **not** run `pytest`.
* **Smoke Tests (`pytest -m smoke`):** **Never** auto-executed on session startup (doing so would add latency and couple interactive sessions to test-runner state). Run explicitly via `session.py smoke` or `.venv/bin/pytest -m smoke` after fleet dependency upgrades.

### 5.3 Live Control-Plane Health Loop

While `ed-harness` runs, `scripts/session.py` stays in the foreground as a lightweight control-plane monitor (using `rich.live.Live` or periodic status lines):

* **Process Status:** `ed-harness` PID, elapsed uptime, and exit-code watch (alerts immediately if `ed-harness` crashes).
* **Sink Telemetry:** Active `.jsonl` path and live byte size / line growth.
* **Observability Status:** `otel-lgtm` container health (`Up` / `Stopped`) and clickable Grafana URL (`http://192.168.1.106:3000` or `http://localhost:3000`).
* **Signal Handling:** Traps `SIGINT` / `SIGTERM` to forward termination to `ed-harness` and flush sinks cleanly without leaving orphan processes.

---

## 6. Architectural Constraints & Non-Goals

* **No `src/` Package:** `scripts/session.py` lives strictly under `scripts/` (`subprocess` / `urllib` / `rich` only). It must not reintroduce worker registries, custom IPC protocols, or SQLite diagnostics stores.
* **Boundary Compliance:** Must preserve `INV-WB-SEG-01`, `INV-WB-NO-LEGACY-01`, and `.importlinter` contracts (`tests/architecture/test_workbench_invariants.py`).
* **Testability:** Unit tests under `tests/unit/` must verify CLI argument parsing, calculator selection, default sink path generation, and preflight/subprocess command construction using mocks without requiring Docker or a live game.

---

## 7. Next Steps

1. Review and merge PR #54 (RFC 0021).
2. Implement `scripts/session.py` and `tests/unit/test_session_launcher.py` behind a dry-run verification plan.
3. Follow up with a `scripts/lib/` standardization pass for `scripts/analytics/` (`tail_events.py`, `tail_otel.py`, `watch_state.py`).
