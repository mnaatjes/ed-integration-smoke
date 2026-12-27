---
title: "RFC 0019: Future Intent and Workbench Scope of ed-integration-smoke Post ed-harness"
tags: ["rfc", "ed-integration-smoke", "ed-harness", "prototypes", "incubator", "workbench"]
created_at: "2026-12-27"
last_updated_at: "2026-12-27"
status: "draft"
---

# RFC 0019: Future Intent and Workbench Scope of `ed-integration-smoke` Post `ed-harness`

## 1. Context & Goal

With `ed-harness` (`mnaatjes/ed-harness`) extracted as a standalone hexagonal library for stream collection (`IngressPort`), multi-format sink routing (`DataSinkPort`), Stage 2 portable bundle export (`CorpusBundleExporter`), and offline replay (`JsonlReplayIngressAdapter` + `pytest11` fixtures), `ed-integration-smoke` no longer needs to own or maintain a monolithic `ed-smoke-harness` multi-worker supervisor or custom SQLite telemetry warehouse.

This RFC defines the **intended purpose, directory scope, and `ed-harness` consumption model** for `ed-integration-smoke` once `ed-harness` is adopted.

## 2. Intended Role: Fleet Workbench & Sandbox

`ed-integration-smoke` becomes a **pure consumer workbench** for cross-fleet experimentation, interactive dashboards, exploratory data analysis, and library graduation—never a data-capture daemon.

### 2.1 Directory Scope & Responsibilities

| Directory | Intended Purpose | How It Uses `ed-harness` |
| :--- | :--- | :--- |
| **`prototypes/`** (and `apps/`) | Experimental runnable apps, Rich/Textual TUIs, and domain workflows (e.g., `exobio_scout`, `bayesian_pipeline`, `frontier_scout`). | Each prototype owns its own lightweight entrypoint/CLI accepting `--live` (`EdTelemetryHttpIngressAdapter` / `EdEventClientIngressAdapter`) or `--replay <file.jsonl>` (`JsonlReplayIngressAdapter`), passing `IngressPort` into its domain logic. |
| **`incubator/`** | Candidate reusable libraries (`src-layout`, strict `mypy`, `.importlinter`) preparing to graduate to standalone `ed-*` repos. | Zero runtime dependency on `ed-harness` adapters; uses `ed-harness` `pytest11` replay fixtures and exported bundles strictly in `tests/`. |
| **`scripts/`** | Ad-hoc offline data analysis (DuckDB SQL queries, Python scripts) and one-off fleet utilities. | Reads exported `.jsonl`, `.parquet`, or RFC/ADR-0005 bundle artifacts produced by `ed-harness`. |
| **`tests/`** | Cross-fleet integration tests verifying `ed-models`, `ed-event-client`, `ed-state-client`, and `ed-rules` together. | Uses `ed-harness` `pytest11` fixtures (`make_replay_ingress`, `recording_sink`, `make_bundle_exporter`) for offline CI, plus thin live smoke checks. |

## 3. Why No Multi-Worker Supervisor in `ed-harness`

`ed-harness` intentionally omits a heavy multi-worker `ForegroundSupervisor` daemon:

1. **Single-Process Prototypes:** Prototypes run directly in-process via `IngressPort` (`--live` or `--replay`), eliminating inter-process supervision and Logfmt parsing overhead.
2. **Offline Audits & Analysis:** Legacy audit checks migrate to `pytest` (`tests/replay/` or downstream `ed-*` `tests/`), `BundleCalculatorPort`, or `scripts/` (DuckDB) per `ed-harness` RFC 0004.
3. **Observability:** Live performance monitoring routes through `OtlpSinkAdapter` to standard OpenTelemetry / Grafana backends.

## 4. Transition Path (Deferred)

1. Add `ed-harness` as a dependency in `ed-integration-smoke/pyproject.toml`.
2. Migrate active prototypes (`exobio_scout`, `frontier_scout`, etc.) to accept `IngressPort` (`--live` / `--replay`).
3. Decommission legacy `src/ed_smoke_harness/` and `smoke_registry.toml` once all desired behaviors are covered by `ed-harness`, downstream `tests/`, and `scripts/`.
