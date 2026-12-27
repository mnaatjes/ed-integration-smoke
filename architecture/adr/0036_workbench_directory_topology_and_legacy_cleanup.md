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

## 3. Consequences

* **Positive:** Eliminates root-level module scatter, cleanly isolates `prototypes/`, `incubator/`, `observability/`, and `dashboards/`, and removes ~1,500+ lines of deprecated `ed-smoke-harness` plumbing.
* **Negative:** Requires updating import paths for `dto/`, `use_cases/`, `widgets/`, and `workbench/` when moved into `prototypes/ui_workbench/`.
