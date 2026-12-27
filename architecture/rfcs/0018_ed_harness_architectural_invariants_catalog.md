---
title: "RFC 0018: Consolidated Architectural Invariants Catalog for ed-harness"
tags: ["rfc", "invariants", "architecture", "ed-harness", "hexagonal", "boundaries", "testing"]
created_at: "2026-12-27"
last_updated_at: "2026-12-27"
status: "draft"
---

# RFC 0018: Consolidated Architectural Invariants Catalog for `ed-harness`

## 1. Context & Scope

This RFC compiles and formalizes the architectural invariants governing the standalone `ed-harness` package and its integration boundary with `ed-integration-smoke`, consolidating the designs established in [RFC 0016](0016_harness_ports_and_sink_adapters_architecture.md) and [RFC 0017](0017_ed_harness_standalone_package_architecture.md) (and aligning with [RFC 0015](0015_portable_corpus_bundle_scraper_architecture.md) for Stage 2 export).

These invariants define **enforceable structural, data-flow, and testing rules** across six boundary domains. Formal `import-linter`, `mypy`, and AST test enforcement will be codified in subsequent ADRs.

---

## 2. Core & Package Topology Invariants

| ID | Rule | Enforcement Target |
| :--- | :--- | :--- |
| **`INV-HAR-CORE-01`** | **Zero I/O in Core:** `ed_harness.core` MUST NOT import networking, filesystem, database, subprocess, or OTLP libraries (`httpx`, `sqlite3`, `pyarrow`, `opentelemetry`, `ed_event_client`, `ed_telemetry`, `subprocess`). | `import-linter` + AST check |
| **`INV-HAR-PKG-01`** | **Single Hexagonal Boundary:** `ed-harness` uses one package-level hexagonal topology (`core/`, `adapters/`, `runner/`). Individual ingress/sink/replay adapters MUST remain flat modules, not nested hexagonal subpackages. | Code review / structure check |
| **`INV-HAR-WHEEL-01`** | **Minimal Core Wheel:** Heavy or optional dependencies (`opentelemetry-*`, `pyarrow`, `duckdb`, `rich`, `textual`) MUST NOT be required by the base `ed-harness` wheel; expose them via optional extras (`[otel]`, `[parquet]`) or keep them in `ed-integration-smoke`. | `pyproject.toml` / wheel audit |

---

## 3. Ingress Boundary Invariants (Driving Adapters)

| ID | Rule | Enforcement Target |
| :--- | :--- | :--- |
| **`INV-ING-NORM-01`** | **Envelope Normalization at Ingress:** Every driving adapter implementing `IngressPort` (`ed_telemetry`, `event_client`, `monitor_bus`, `jsonl_replay`) MUST wrap upstream emissions into `HarnessEnvelope[T]` with explicit `category`, `topic`, `timestamp_ns`, and `source` before entering `ed_harness.core`. | `IngressPort` protocol + `mypy` |
| **`INV-ING-NO-SINK-01`** | **No Direct Persistence in Ingress:** Driving ingress adapters MUST NOT write directly to files, SQLite, or OTLP; they yield `HarnessEnvelope[T]` to the core pipeline only. | `import-linter` (`ingress` cannot import `sinks`) |
| **`INV-ING-PARITY-01`** | **Live vs. Replay Parity:** `JsonlReplayIngressAdapter` MUST emit the exact same `HarnessEnvelope[T]` shape as live ingress adapters so downstream routers and sinks behave identically offline and online. | Replay contract tests |

---

## 4. Egress & Bundle Export Invariants (Stage 2)

| ID | Rule | Enforcement Target |
| :--- | :--- | :--- |
| **`INV-EGR-STAGE2-01`** | **Post-Run / Offline Separation:** `BundleExportPort` MUST NOT run inside the live `IngressPort → DataSinkPort` streaming path; it operates as a Stage 2 offline/post-run process reading persisted stores. | Architecture / `import-linter` |
| **`INV-EGR-RO-01`** | **Read-Only Source Access:** Stage 2 bundle exporters MUST open persisted `.jsonl`, `.parquet`, or `.db` captures read-only (`?mode=ro` for SQLite) and MUST NEVER mutate or prune source stores during export. | Exporter unit tests |
| **`INV-EGR-REDACT-01`** | **Zero Secret or Host Leakage:** Exported portable bundles MUST strip or normalize local hostnames, API keys, and absolute local filesystem paths (`source_url`, `target_url`, credentials) before writing `manifest.json` or `facsimiles/`. | Exporter redaction tests |
| **`INV-EGR-DET-01`** | **Deterministic Bundle Output:** Given identical persisted input, `BundleExportPort.export()` MUST produce byte-identical `manifest.json`, `frequencies.json`, `property_inventory.json`, and `facsimiles/*.jsonl` (sorted keys, deterministic deduplication, SHA-256 checksums). | Exporter determinism tests |

---

## 5. Sink Adapter Invariants (Driven Adapters)

| ID | Rule | Enforcement Target |
| :--- | :--- | :--- |
| **`INV-PORT-TYPED-01`** | **Domain-Typed Boundary:** `DataSinkPort.write()` MUST accept structured `HarnessEnvelope[T]` objects, never pre-formatted JSON strings, allowing columnar (`ParquetSinkAdapter`) and relational (`SqliteSinkAdapter`) adapters to write typed columns directly. | `DataSinkPort` protocol + `mypy` |
| **`INV-PORT-ISOLATION-01`** | **Zero Format Leakage:** Core workflows, ad-hoc calculations, and tests MUST NOT import `sqlite3`, `pyarrow`, `opentelemetry`, or file-path serialization logic directly; all I/O occurs behind `IngressPort`, `DataSinkPort`, or `BundleExportPort`. | `import-linter` |
| **`INV-PORT-OTLP-SCOPE-01`** | **Observability vs. Domain Split:** `OtlpSinkAdapter` MUST accept `ObservabilityEnvelope` (`MetricRecord`) only and reject domain payloads (`raw_telemetry`, `hydrated_model`, `rule_outcome`). | `DataSinkPort[MetricRecord]` (`mypy`) + runtime `isinstance` guard |
| **`INV-SNK-APPEND-01`** | **Non-Destructive Accumulation:** Persistence sinks (`JsonlSinkAdapter`, `ParquetSinkAdapter`, `SqliteSinkAdapter`) MUST append/insert new records without overwriting prior session events. | Sink adapter unit tests |
| **`INV-SNK-SQLITE-01`** | **No Bulk Latency Bloat in SQLite:** `SqliteSinkAdapter` MUST reject or exclude high-frequency `observability_metric` latency streams (routing them to `OtlpSinkAdapter` or `JsonlSinkAdapter`) to prevent multi-million-row `.db` bloat. | `DataSinkPort` typing + runtime guard |
| **`INV-PORT-FAILSAFE-01`** | **Isolated Fan-Out:** `CompositeSinkAdapter` MUST isolate per-sink failures so a transient error in one sink (e.g., `OtlpSinkAdapter` collector unreachable) does not drop writes to local `JsonlSinkAdapter`. | `CompositeSinkAdapter` unit tests |

---

## 6. Testing & Replay Behavior Invariants

| ID | Rule | Enforcement Target |
| :--- | :--- | :--- |
| **`INV-TST-OFFLINE-01`** | **Offline-First Regression:** `tests/unit/` and `tests/replay/` MUST run completely offline using in-memory port fakes or `JsonlReplayIngressAdapter` over `.jsonl` fixtures—zero network sockets, zero running `ed-telemetry` server, zero live SQLite staging. | CI offline job |
| **`INV-TST-SMOKE-01`** | **Thin Live Smoke Scope:** Only `tests/smoke/` may require a live `ed-telemetry` server, and its scope is restricted to verifying real-time SSE/REST connectivity, auth, and end-to-end fleet wiring. | `pytest` marker (`@pytest.mark.smoke`) |
| **`INV-TST-FIXTURE-01`** | **Portable Fixture Standard:** Test datasets shared across `ed-*` repositories (`ed-models`, `ed-state-client`, `ed-schema`, `ed-sdk`) MUST be exported as redacted JSONL / RFC 0015 bundles, never raw `.db` files. | CI / fixture validation |

---

## 7. Domain Prototype Topology Segregation Invariants

| ID | Rule | Enforcement Target |
| :--- | :--- | :--- |
| **`INV-HAR-PROTO-01`** | **Physical Segregation:** Domain prototypes (`prototypes/`) and graduation candidates (`incubator/`) MUST reside outside `ed-harness` (inside `ed-integration-smoke`), never inside `src/ed_harness/`. | Repository boundary |
| **`INV-PROTO-ONEWAY-01`** | **One-Way Dependency Arrow:** `prototypes/` and `incubator/` MAY depend on `ed-harness` (via public ports or exported JSONL bundles) and fleet `ed-*` packages; `ed-harness` MUST NEVER import from `prototypes/`, `incubator/`, or `tests/`. | `pyproject.toml` + `import-linter` |
| **`INV-PROTO-GRAD-01`** | **Graduation Isolation:** When a prototype in `incubator/` matures into a standalone repository, it MUST graduate with zero residual coupling back to `ed-integration-smoke` (consuming only published `ed-harness` / `ed-*` packages or portable bundles). | `incubator/README.md` promotion gate |
