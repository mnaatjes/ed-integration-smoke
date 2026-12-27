---
title: "ADR 0036: Post-ed-harness Workbench Directory Topology, Legacy Cleanup, and .gitignore"
tags: ["adr", "ed-integration-smoke", "topology", "workbench", "observability", "cleanup"]
created_at: "2026-12-27"
last_updated_at: "2026-12-27"
status: "accepted"
---

# ADR 0036: Post-`ed-harness` Workbench Directory Topology, Legacy Cleanup, and `.gitignore`

* **Status:** Accepted
* **Date:** 2026-12-27
* **Deciders:** `@mnaatjes`
* **Amends:** `architecture/adr/0021_repository_taxonomy_incubator_and_apps_topology.md`
* **References:**
  * `architecture/rfcs/0019_ed_integration_smoke_workbench_and_ed_harness_adoption.md`
  * `architecture/rfcs/0020_legacy_worker_decomposition_plan.md`

## 1. Context and Problem Statement

`ed-integration-smoke` has accumulated root-level UI directories (`dto/`, `use_cases/`, `widgets/`, `workbench/`), legacy `src/ed_smoke_harness/` code and tests, Nov 2026 JSONL logs (`logs/`), and prototypes under `scripts/prototypes/`. With `ed-harness` (`v0.3.0`) now handling stream collection, sinks, Stage 2 bundle export, and `pytest11` replay fixtures, `ed-integration-smoke` requires a clean workbench topology accommodating:

1. **Prototyping (`prototypes/`)**
2. **Incubation (`incubator/`)**
3. **OpenTelemetry Dashboards (`observability/`)**
4. **Live & Replay Domain Dashboards (`dashboards/`)** and ad-hoc analytics (`scripts/analytics/`)

## 2. Decision

### 2.1 Approved Directory Topology

```text
ed-integration-smoke/
├── pyproject.toml               # Depends on ed-harness, ed-* fleet, duckdb, rich, textual
├── .importlinter                # Enforces prototypes/ vs incubator/ isolation
├── architecture/                # Workbench RFCs, ADRs, research notes
├── docs/                        # Workbench & dashboard runbooks (Diátaxis)
├── prototypes/                  # Experimental runnable apps & domain workflows (--live / --replay)
│   ├── exobio_scout/            # Migrated from scripts/prototypes/exobio_scout
│   ├── frontier_scout/          # Migrated from scripts/prototypes/frontier_scout
│   ├── bayesian_pipeline/       # Migrated from scripts/prototypes/bayesian_pipeline
│   └── ui_workbench/            # Consolidates root dto/, use_cases/, widgets/, workbench/
├── incubator/                   # Graduating reusable libraries (src-layout, zero ed-harness runtime dep)
│   ├── README.md
│   └── <candidate_lib>/
├── observability/               # OpenTelemetry & Grafana infrastructure
│   ├── docker-compose.yml       # grafana/otel-lgtm (or OTel Collector + Prometheus + Grafana)
│   ├── otel-collector.yaml      # OTLP receiver -> Prometheus/Tempo pipeline
│   └── grafana/
│       └── dashboards/          # Provisioned JSON dashboards (latency, rule hit-rates, lag)
├── dashboards/                  # Live & replay domain-data dashboards (DuckDB / Marimo / Textual)
│   ├── live_cockpit.py          # Live stream view via ed-harness IngressPort
│   └── replay_explorer.py       # Offline .jsonl / .parquet / Stage 2 bundle explorer
├── scripts/
│   └── analytics/               # Ad-hoc DuckDB/Python queries over exported .jsonl/.parquet
├── data/                        # Static external reference datasets (gitignored)
├── tests/
│   ├── architecture/            # Prototype/incubator boundary & AST checks
│   ├── replay/                  # Cross-fleet tests using ed-harness pytest11 fixtures
│   └── smoke/                   # Thin live fleet smoke checks
└── .local/                      # Gitignored captures, exports, local DBs
```

### 2.2 Legacy Items to Deprecate / Delete / Consolidate

| Existing Path | Action | Rationale |
| :--- | :--- | :--- |
| **`src/ed_smoke_harness/`** & **`smoke_registry.toml`** | **Delete** *(once `ed-harness` wired)* | Superseded by `mnaatjes/ed-harness` (`v0.3.0`, RFC 0020). |
| **13 `ed_smoke_harness` test files** (`tests/test_console.py`, `test_corpus_store.py`, `test_diagnostics_store.py`, `test_event_client_harvester.py`, `test_exobio_bayesian_worker.py`, `test_game_state_worker.py`, `test_harness_observability.py`, `test_raw_corpus_harvester.py`, `test_realtime_latency_worker.py`, `test_reducer_audit_worker.py`, `test_session_runner.py`, `test_worker_compliance.py`, `test_worker_reporter.py`) | **Delete** *(alongside `ed_smoke_harness`)* | Testing deprecated legacy harness; reducer tests migrate to `ed-state-client/tests/`. |
| **`logs/*.jsonl`** (Nov 2026 hydration logs) | **Delete** | Stale legacy logs; runtime captures belong in gitignored `.local/`. |
| **`docs/how-to/build_a_smoke_worker.md`**, **`docs/reference/worker_reporter_protocol.md`** | **Delete / Archive** | Document deprecated `ed-smoke-harness` worker protocol. |
| **`apps/`** | **Merge into `prototypes/` & Delete** | Redundant empty root; `prototypes/` serves as the single experimental apps root. |
| **`dto/`, `use_cases/`, `widgets/`, `workbench/`** | **Move into `prototypes/ui_workbench/`** | Eliminates root-level module scatter. |
| **`scripts/prototypes/*`** | **Move into `prototypes/`** | Promotes prototypes to top-level `prototypes/` root. |
| **`scripts/preview_*.py`, `tail_*.py`, `watch_state.py`** | **Consolidate into `dashboards/` or `prototypes/ui_workbench/`** | Separates live/replay dashboards from ad-hoc `scripts/analytics/`. |

### 2.3 Required `.gitignore` Updates

In addition to existing `/data/`, `.local/`, and `.agents/` entries, `.gitignore` must ignore:

* `logs/` — Prevents accidental commits of runtime JSONL logs.
* `observability/volumes/` and `observability/grafana/data/` — Ignores local Docker/Grafana/Prometheus state.
* `*.duckdb` and `*.duckdb.wal` — Ignores local DuckDB analytical database files.
* `.scratch/` — Ignores temporary local verification scripts.

### 2.4 `pyproject.toml` Updates & `ed-harness` Integration

**Scope Note:** All changes in this ADR affect **`ed-integration-smoke` ONLY** and make **zero modifications** to `ed-harness`.

1. **Dependencies (`[project].dependencies`):**
   * Add `"ed-harness"` (and `"duckdb>=1.1.0"` for `dashboards/` and `scripts/analytics/`).
   * Pin `ed-harness = { git = "https://github.com/mnaatjes/ed-harness.git", tag = "v0.3.0" }` under `[tool.uv.sources]`.
2. **Scripts (`[project.scripts]`):**
   * Remove `ed-smoke-session = "ed_smoke_harness.cli:main"`.
3. **Package Discovery & Pytest (`[tool.pytest.ini_options]`):**
   * Configure `pythonpath = ["."]` so `prototypes/`, `dashboards/`, and `incubator/` resolve cleanly without root-level `dto/`/`use_cases/`/`widgets/`/`workbench/` clutter.
   * Add `"import-linter>=2.1"` to `[dependency-groups].dev` for automated boundary enforcement.

### 2.5 Workbench Invariants & Enforcement Gates

| ID | Rule | Enforcement Mechanism |
| :--- | :--- | :--- |
| **`INV-WB-SEG-01`** | **Prototype vs. Incubator Segregation:** `prototypes/` MUST NOT contain `incubator/` subdirectories and `incubator/` MUST NOT contain `prototypes/` subdirectories; `prototypes/` and `incubator/` MUST NOT import from each other. | `.importlinter` independence contract + `tests/architecture/test_workbench_invariants.py` |
| **`INV-WB-INC-01`** | **Incubator Purity:** `incubator/*/src/` MUST NOT import `ed_harness.adapters.*`, `ed_harness.bootstrap.*`, `rich`, `textual`, or `duckdb` (graduating libraries remain transport- and UI-agnostic). | `.importlinter` forbidden contract + AST check in `test_workbench_invariants.py` |
| **`INV-WB-PROTO-01`** | **Prototype Boundary:** Prototype domain modules consume `ed_harness.IngressPort` / `HarnessEnvelope`; concrete live or `JsonlReplayIngressAdapter` wiring is allowed only in each prototype's CLI/entrypoint. | AST check in `test_workbench_invariants.py` |
| **`INV-WB-NO-LEGACY-01`** | **Zero Legacy Harness Imports:** `prototypes/`, `dashboards/`, `scripts/`, and `tests/` MUST NOT import deprecated `ed_smoke_harness`. | AST check in `test_workbench_invariants.py` |

### 2.6 Prototype Refactoring Plan (`prototypes/`)

1. **`prototypes/exobio_scout/`:** Move from `scripts/prototypes/exobio_scout/`. Refactor `exobio_bayesian_watch` entrypoint to accept `IngressPort` (`--live` via `EdEventClientIngressAdapter` or `--replay <file.jsonl>` via `JsonlReplayIngressAdapter`), keeping `analytics/` and `normalizers/` pure.
2. **`prototypes/frontier_scout/` & `prototypes/bayesian_pipeline/`:** Move from `scripts/prototypes/`. Separate pure pipeline/graph logic from CLI plotting scripts (`render_frontier_plot.py`, `render_frontier_tree.py`).
3. **`prototypes/ui_workbench/`:** Consolidate root `dto/`, `use_cases/`, `widgets/`, `workbench/`, and `scripts/preview_*.py` under `prototypes/ui_workbench/` and rewrite internal imports to `prototypes.ui_workbench.*`.

### 2.7 Observability & Dashboards Implementation and Testing

1. **OpenTelemetry Stack (`observability/`):**
   * **`observability/docker-compose.yml`:** Single-command `grafana/otel-lgtm` service (OTLP gRPC `:4317`, HTTP `:4318`, Grafana UI `:3000`).
   * **`observability/otel-collector.yaml`:** Receiver/pipeline config for `ed-harness capture --otlp http://localhost:4317`.
   * **`observability/grafana/dashboards/`:** Provisioned JSON dashboards tracking `ed-harness` / `ed-*` latencies (`apply_event_ms`, `sse_ingest_ms`), loop lag, and `ed-rules` hit rates.
   * **Testing:** `tests/unit/test_observability_config.py` validates YAML/JSON syntax, required OTLP ports, and dashboard JSON structure offline (no Docker required in CI).
2. **Live & Replay Domain Dashboards (`dashboards/`):**
   * **`dashboards/live_cockpit.py`:** Textual/Rich live terminal cockpit consuming `ed-harness` `IngressPort` (`--live` or `--replay`).
   * **`dashboards/replay_explorer.py`:** DuckDB/Python offline explorer querying `.jsonl`, `.jsonl.gz`, `.parquet`, or Stage 2 bundles (`frequencies.json`, `property_inventory.json`, `status_flags.json`).
   * **Testing:** Tested offline in `tests/replay/` and `tests/unit/` using `ed-harness`'s `pytest11` fixtures (`make_envelope`, `make_replay_ingress`, `make_bundle_exporter`) with zero live `ed-telemetry` dependency.

## 3. Consequences

* **Positive:** Eliminates root-level module scatter, cleanly isolates `prototypes/`, `incubator/`, `observability/`, and `dashboards/`, and removes ~1,500+ lines of deprecated `ed-smoke-harness` plumbing.
* **Negative:** Requires updating import paths for `dto/`, `use_cases/`, `widgets/`, and `workbench/` when moved into `prototypes/ui_workbench/`.
