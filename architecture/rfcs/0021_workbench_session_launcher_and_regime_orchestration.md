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

Starting a play or analysis session currently requires manually coordinating multiple commands across terminals (starting `observability/docker-compose.yml`, running `ed-harness capture --url ... --out ... --otlp ...`, and optionally launching a prototype or dashboard). At the same time, reintroducing a `src/` multi-worker supervisor would recreate the `ed-smoke-harness` anti-pattern ([RFC 0020](file:///home/michael/src/github.com/mnaatjes/ed-integration-smoke/architecture/rfcs/0020_legacy_worker_decomposition_plan.md)).

This RFC proposes a **thin, single-file session launcher** at `scripts/session.py` that orchestrates existing tools across operational regimes and renders a Rich startup/health display without owning any telemetry ingestion, sink, or domain logic.

---

## 2. Operational Regimes

`ed-integration-smoke` operates across four distinct regimes:

| Regime | Purpose | Primary `ed-harness` Command / Tool | When Used |
| :--- | :--- | :--- | :--- |
| **`live` (Capture)** | Stream real-time events from `ed-telemetry` into durable sinks and OTLP observability | `ed-harness capture` | While *Elite Dangerous* is running |
| **`replay` (Offline Stream)** | Re-stream a saved `.jsonl` / `.jsonl.gz` corpus through `JsonlReplayIngressAdapter` | `ed-harness replay` / `--replay` | Offline debugging, prototype iteration, and OTLP replay |
| **`export` (Batch Bundle)** | Run Stage 2 `BundleCalculatorPort` calculators over a saved corpus into a portable bundle | `ed-harness export` | Post-session summary generation and cross-session inspection |
| **`smoke` (Live Preflight)** | Verify live fleet endpoints (`ed-telemetry`, schema/stream health) | `pytest -m smoke` | Pre-session sanity checks and fleet integration verification |

---

## 3. Orchestratable Tooling & Dashboards Inventory

The launcher coordinates the following existing workbench components:

1. **Observability Stack (`observability/docker-compose.yml`):**
   * Runs `grafana/otel-lgtm` on ports `3000` (Grafana), `4317` (OTLP gRPC), and `4318` (OTLP HTTP) with provisioned dashboard `ED Harness Capture Overview` (`observability/grafana/dashboards/ed_harness_overview.json`).
2. **Telemetry Harvester (`ed-harness` CLI):**
   * `ed-harness capture`: Fans out live `ed-telemetry` events to JSONL, SQLite, and OTLP gRPC in one process.
   * `ed-harness replay`: Replays saved `.jsonl` corpora to sinks or OTLP.
   * `ed-harness export`: Produces Stage 2 corpus bundles.
3. **Domain Dashboards (`dashboards/`):**
   * `dashboards/live_cockpit.py`: Read-only Rich cockpit consuming `IngressPort` (`--replay` today; extensible to live `IngressPort`).
   * `dashboards/replay_explorer.py`: Offline DuckDB topic/bundle explorer (`--jsonl`, `--bundle`).
4. **Live/Replay Prototypes (`prototypes/`):**
   * `prototypes/exobio_scout/src/exobio_scout/bayesian_regimes.py` (`exobio_bayesian_watch`): Supports both `--live` and `--replay` via `ed_harness.IngressPort`.
5. **Analytics Watchers (`scripts/analytics/`):**
   * `tail_events.py`, `tail_otel.py`, `watch_state.py`: Lightweight terminal inspection utilities.

---

## 4. Default Behavior & Sink Policy

### 4.1 Live Regime Defaults

When the operator runs `session.py live` with no extra flags, the launcher should optimize for **zero data loss + immediate observability** without unnecessary disk bloat:

* **JSONL Sink (`--out`): Enabled by default** -> writes to a timestamped session file under gitignored `.local/captures/session_<YYYYMMDD_HHMMSS>.jsonl`. JSONL is append-only, human-inspectable, and directly compatible with `ed-harness replay`, `ed-harness export`, `dashboards/replay_explorer.py`, and `exobio_bayesian_watch --replay`.
* **OTLP Sink (`--otlp`): Enabled by default (`http://localhost:4317`)** -> ensures Grafana panels populate automatically whenever `observability/` is running; the launcher starts `observability/docker-compose.yml` by default unless `--no-otel` is passed.
* **SQLite Sink (`--sqlite`): Opt-in (`--sqlite`)** -> disabled by default to avoid duplicating every raw JSONL session into `.db` files unless the operator specifically wants SQLite staging for a session.
* **Optional Prototype / Dashboard (`--attach`):** None by default (headless capture + Grafana). Passing `--attach exobio` or `--attach cockpit` launches that process in the foreground while `ed-harness capture` runs alongside it.

### 4.2 Replay & Export Defaults

* **`session.py replay <file.jsonl>`:** Defaults to `--no-otel` unless `--otel` is explicitly passed; runs `ed-harness replay --file <file>` or launches `--attach exobio` / `--attach cockpit` / `--attach explorer` directly against `<file.jsonl>`.
* **`session.py export <corpus_dir>`:** Runs `ed-harness export` into `.local/bundles/<timestamp>/` and optionally opens `dashboards/replay_explorer.py --bundle`.

---

## 5. Startup Health & Output Display

Before spawning long-running processes, `scripts/session.py` performs a fast preflight check and renders a borderless Rich status table:

1. **Preflight Checks:**
   * **`ed-telemetry` (`live` only):** `GET <url>/api/v1/health` (or `/api/v1/state`) with short timeout (`2s`); fails fast with actionable message if the game/telemetry server is offline.
   * **Docker / `observability/` (when OTel enabled):** Checks `docker compose -f observability/docker-compose.yml ps` and starts `otel-lgtm` if stopped, confirming TCP `3000` and `4317` readiness.
   * **Corpus File (`replay` only):** Verifies `<file>` exists and is non-empty.
2. **Process Health & Clean Shutdown:**
   * Displays active child PIDs, sink paths, and Grafana URL (`http://localhost:3000` / host LAN IP).
   * Traps `SIGINT` / `SIGTERM` and terminates managed Python subprocesses cleanly (leaving `otel-lgtm` running unless `session.py down` is invoked, or stopping it if `--ephemeral-otel` is set).

---

## 6. Architectural Constraints & Non-Goals

* **No `src/` Package:** `scripts/session.py` lives strictly under `scripts/` and uses `subprocess` / `urllib` / `rich` only. It must not reintroduce worker registries, custom IPC protocols, or SQLite diagnostics stores.
* **Boundary Compliance:** Must preserve `INV-WB-SEG-01`, `INV-WB-NO-LEGACY-01`, and `.importlinter` contracts (`tests/architecture/test_workbench_invariants.py`).
* **Testability:** Unit tests under `tests/unit/` must verify CLI argument parsing, default sink path generation, and preflight/subprocess command construction using mocks without requiring Docker or a live game.

---

## 7. Next Steps

1. Review and approve RFC 0021.
2. Implement `scripts/session.py` and `tests/unit/test_session_launcher.py` behind a dry-run verification plan.
3. Add a brief usage section to `docs/how-to/collect_and_view_telemetry_in_grafana.md`.
