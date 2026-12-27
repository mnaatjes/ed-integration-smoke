---
title: "RFC 0017: Standalone ed-harness Package Architecture and Scaffolding"
tags: ["rfc", "architecture", "hexagonal", "ed-harness", "scaffolding", "copier", "decoupling"]
created_at: "2026-12-27"
last_updated_at: "2026-12-27"
status: "draft"
---

# RFC 0017: Standalone `ed-harness` Package Architecture and Scaffolding

## 1. Context & Scope

This RFC defines the **standalone package architecture, repository scaffolding, and decoupling invariants** for `ed-harness` (`mnaatjes/ed-harness`), replacing the monolithic `ed-smoke-harness` inside `ed-integration-smoke`.

**Scope Constraint:** This RFC specifies **scaffolding and architectural boundaries only—not implementation.** Port signatures, carrier types, and sink adapters are defined in [RFC 0016](0016_harness_ports_and_sink_adapters_architecture.md), and portable bundle schemas are defined in [RFC 0015](0015_portable_corpus_bundle_scraper_architecture.md).

### Architectural Decision (Option A: Standalone Repository)

`ed-harness` will be scaffolded as a **separate standalone repository** using `copier` and [`python-hexagonal-template`](https://github.com/mnaatjes/python-hexagonal-template.git), matching the governance, `.importlinter`, `.pre-commit-config.yaml`, and CI standards established in `ed-state-client`.

* **`ed-harness`** owns the core hexagonal collection/routing/replay library, driving ingress adapters, driven sink adapters, and Stage 2 bundle export.
* **`ed-integration-smoke`** remains the integration sandbox for **Domain Prototypes** (`prototypes/`) and graduation staging (`incubator/`), consuming `ed-harness` as a standard dependency.

## 2. Major Features & Worker Migration Mapping

The existing `ed-smoke-harness` workers decompose cleanly into three distinct architectural responsibilities:

| Architectural Role | Legacy `ed-smoke-harness` Sources | Target Home & Mechanism |
| :--- | :--- | :--- |
| **Stream Collector & Event Recorder** | `raw_corpus_harvester.py`, `event_client_harvester.py`, `monitor_worker.py`, capture/probe parts of `realtime_latency_worker.py` | **`ed-harness`:** Driving Ingress Adapters (`IngressPort`) + Driven Sink Adapters (`DataSinkPort`) |
| **Test & Replay Harness / Audits** | `test_worker.py`, `reducer_audit_worker.py`, `latency_audit_worker.py`, `relationship_audit_worker.py`, `game_state_worker.py` | **`ed-harness` & downstream `tests/`:** Offline `pytest` / DuckDB replay (`JsonlReplayIngressAdapter`) + thin live E2E smoke checks |
| **Domain Prototypes** | `exobio_bayesian_worker.py` (and `scripts/prototypes/`) | **`ed-integration-smoke` (`prototypes/` / `incubator/`):** App / Prototype layer consuming `ed-harness` or `ed-event-client` |

### Core Capabilities of `ed-harness`

1. **Stream Collection & Routing:** Connects to live `ed-telemetry` endpoints, `ed-event-client`, `ed-rules`, and `ed-monitor`/`ed-probes`, wrapping records into `HarnessEnvelope[T]` and routing them through `DataSinkPort`.
2. **Multi-Format Sink Fan-Out:** Supports append-only `JSONL` (default), `Parquet` (optional analytics), `SQLite` (local staging), and `OTLP` (observability metrics only) via `CompositeSinkAdapter`.
3. **Offline Bundle Export (Stage 2):** Distills accumulated captures into redacted, deduplicated, SHA-256-checksummed portable bundles (`BundleExportPort` / RFC 0015) for `ed-models`, `ed-state-client`, `ed-sdk`, and CI.
4. **Deterministic Replay:** Replays saved `.jsonl` corpora back through `IngressPort` (`JsonlReplayIngressAdapter`) for reproducible offline `pytest` verification without a live server.

## 3. Repository & Directory Topology

### 3.1 `mnaatjes/ed-harness` (Standalone Package)

Scaffolded via `copier copy https://github.com/mnaatjes/python-hexagonal-template.git`:

```text
ed-harness/
├── pyproject.toml                       # Minimal core deps + optional extras ([otel], [parquet])
├── .importlinter                        # Hexagonal layer & boundary contracts
├── .pre-commit-config.yaml
├── .github/workflows/                   # ruff, mypy --strict, pytest, import-linter, wheel check
├── architecture/                        # UP Governance Core (adr/, designs/, rfcs/, risk/, use-cases/)
├── docs/                                # Diátaxis (tutorials/, how-to/, reference/, explanation/)
├── src/
│   └── ed_harness/                      # Single hexagonal package (no nested submodule trees)
│       ├── core/                        # Zero I/O: envelopes, ports, pure routers/trackers
│       │   ├── models.py                # HarnessEnvelope[T], DataCategory, payload/envelope aliases
│       │   ├── ports.py                 # IngressPort, DataSinkPort, BundleExportPort
│       │   └── pipeline.py              # Pure routing / capture use cases
│       ├── adapters/
│       │   ├── ingress/                 # Driving adapters (implement IngressPort)
│       │   │   ├── ed_telemetry.py      # Live REST/SSE raw telemetry listener
│       │   │   ├── event_client.py      # Live ed-event-client hydrated bus listener
│       │   │   ├── monitor_bus.py       # Live ed-monitor / ed-probes listener
│       │   │   └── jsonl_replay.py      # Offline Test & Replay reader (.jsonl)
│       │   ├── sinks/                   # Driven adapters (implement DataSinkPort)
│       │   │   ├── jsonl.py             # Append-only .jsonl / .jsonl.zst
│       │   │   ├── parquet.py           # Optional columnar .parquet
│       │   │   ├── sqlite.py            # Local .db staging
│       │   │   ├── otlp.py              # OTLP metrics/traces (MetricRecord only)
│       │   │   └── composite.py         # Category-aware fan-out router
│       │   └── export/                  # Stage 2 offline packager (implements BundleExportPort)
│       │       └── corpus_bundle.py     # RFC 0015 deduplicated/redacted bundle exporter
│       └── runner/                      # Composition Root (CLI, lifecycle supervision, wiring)
│           ├── cli.py
│           └── supervisor.py
└── tests/                               # Test & Replay suites
    ├── unit/                            # Core tests using in-memory Ingress/Sink fakes
    ├── replay/                          # Deterministic E2E replay via JsonlReplayIngressAdapter
    └── smoke/                           # Thin live smoke tests against ed-telemetry
```

### 3.2 `mnaatjes/ed-integration-smoke` (Sandbox Consumer)

```text
ed-integration-smoke/
├── pyproject.toml                       # Depends on ed-harness as a library
├── prototypes/                          # Domain Prototypes (exobio_scout, bayesian_pipeline, etc.)
├── incubator/                           # Graduation staging for prototypes becoming standalone repos
└── tests/                               # Cross-fleet integration & replay tests
```

## 4. Decoupling Invariants

1. **`INV-HAR-CORE-01` (Zero I/O in Core):** `ed_harness.core` MUST NOT import networking, filesystem, database, or OTLP libraries (`httpx`, `sqlite3`, `pyarrow`, `opentelemetry`, `ed_event_client`, `ed_telemetry`, `subprocess`). All external interaction occurs behind `IngressPort`, `DataSinkPort`, and `BundleExportPort`.
2. **`INV-HAR-PKG-01` (Single Hexagonal Boundary):** `ed-harness` uses one package-level hexagonal topology (`core/`, `adapters/`, `runner/`). Individual adapters and replay readers MUST remain flat modules rather than nested hexagonal subpackages.
3. **`INV-HAR-REPLAY-01` (Test & Replay Isolation):** `tests/unit/` and `tests/replay/` MUST run completely offline using in-memory fakes or `JsonlReplayIngressAdapter` over `.jsonl` fixtures. Only `tests/smoke/` may require a live `ed-telemetry` server.
4. **`INV-HAR-PROTO-01` (One-Way Prototype Dependency):** Domain prototypes (`prototypes/`) and graduation candidates (`incubator/`) MUST reside outside `ed-harness` (in `ed-integration-smoke`) and depend *on* `ed-harness` or exported JSONL bundles. `ed-harness` MUST NEVER import from `prototypes/`, `incubator/`, or `tests/`.
5. **`INV-HAR-WHEEL-01` (Minimal Core Wheel):** Optional heavy dependencies (`opentelemetry-*`, `pyarrow`, `duckdb`, `rich`, `textual`) MUST NOT be required by the base `ed-harness` wheel; expose them via optional extras (`[otel]`, `[parquet]`) or keep them in `ed-integration-smoke`.
6. **`INV-HAR-OTLP-01` (Observability vs. Domain Split):** Per RFC 0016, `OtlpSinkAdapter` accepts `ObservabilityEnvelope` (`MetricRecord`) only; domain payloads (`raw_telemetry`, `hydrated_model`, `rule_outcome`) route to `JsonlSinkAdapter`, `ParquetSinkAdapter`, or `SqliteSinkAdapter`.
