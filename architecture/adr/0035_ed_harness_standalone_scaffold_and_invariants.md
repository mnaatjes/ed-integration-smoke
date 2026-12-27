---
title: "ADR 0035: Standalone ed-harness Repository Scaffold, UP Governance, and Invariant Codification"
tags: ["adr", "architecture", "hexagonal", "ed-harness", "copier", "invariants", "scaffolding"]
created_at: "2026-12-27"
last_updated_at: "2026-12-27"
status: "accepted"
---

# ADR 0035: Standalone `ed-harness` Repository Scaffold, UP Governance, and Invariant Codification

* **Status:** Accepted
* **Date:** 2026-12-27
* **Deciders:** `@mnaatjes`
* **Migration Target:** `mnaatjes/ed-harness` → `architecture/adr/0001_ed_harness_standalone_scaffold_and_invariants.md`
* **References:**
  * `architecture/rfcs/0015_portable_corpus_bundle_scraper_architecture.md`
  * `architecture/rfcs/0016_harness_ports_and_sink_adapters_architecture.md`
  * `architecture/rfcs/0017_ed_harness_standalone_package_architecture.md`
  * `architecture/rfcs/0018_ed_harness_architectural_invariants_catalog.md`

## 1. Context and Problem Statement

`ed-integration-smoke` currently houses `ed-smoke-harness`, which mixes live stream collection, local SQLite storage (`corpus_cache.db`, `diagnostics.db`), observability metrics, test audits, and domain prototypes inside one repository. To make captured telemetry, hydrated models, rule outcomes, and observability signals portable across the `ed-*` fleet (`ed-models`, `ed-state-client`, `ed-schema`, `ed-sdk`) with low cognitive load, we need a formal, standalone hexagonal package (`ed-harness`).

## 2. Decision

We will scaffold **`mnaatjes/ed-harness`** as a standalone repository using `copier` and `https://github.com/mnaatjes/python-hexagonal-template.git`, governed by the Unified Process (UP) `architecture/` structure and enforcing all invariants from RFCs 0015–0018.

### 2.1 Repository & Scaffolding Standard

1. **Template Source:** Scaffold `/home/michael/src/github.com/mnaatjes/ed-harness` via `copier copy https://github.com/mnaatjes/python-hexagonal-template.git`.
2. **UP Governance Root (`architecture/`):** Retain the six canonical UP directories (`adr/`, `api/`, `designs/`, `rfcs/`, `risk/`, `use-cases/`). Once scaffolded, this ADR (`0035`) and `SDD-014` migrate to `0001` in `ed-harness/architecture/adr/` and `ed-harness/architecture/designs/`.
3. **Diátaxis Documentation Root (`docs/`):** Retain `tutorials/`, `how-to/`, `reference/`, and `explanation/`.
4. **Single Package-Level Hexagonal Topology:** `src/ed_harness/` uses one hexagonal boundary (`core/`, `adapters/ingress/`, `adapters/sinks/`, `adapters/export/`, `runner/`). Individual adapters remain flat modules (`INV-HAR-PKG-01`).

### 2.2 Codified Data-Flow Types & Port Contracts

1. **Normalized Carrier:** `HarnessEnvelope[T]` with `category: DataCategory`, `topic: str`, `timestamp_ns: int`, `source: str`, and `payload: T`.
2. **Canonical Type Aliases:**
   * `RawTelemetryEnvelope = HarnessEnvelope[RawPayload]` (`dict[str, Any]`)
   * `HydratedModelEnvelope = HarnessEnvelope[HydratedDomainPayload]` (`JournalEvent | StatusTelemetry | GameProcessEvent | FileDeltaEvent | TelemetryAuditEvent | GameState`)
   * `RuleOutcomeEnvelope = HarnessEnvelope[Decision]`
   * `ObservabilityEnvelope = HarnessEnvelope[MetricRecord]`
   * `DomainEnvelope = RawTelemetryEnvelope | HydratedModelEnvelope | RuleOutcomeEnvelope`
   * `AnyHarnessEnvelope = DomainEnvelope | ObservabilityEnvelope`
3. **Port Protocols:** `IngressPort[T]`, `DataSinkPort[T]`, and Stage 2 `BundleExportPort`.
4. **Typed Output Gates:**
   * `OtlpSinkAdapter` implements `DataSinkPort[MetricRecord]` (rejecting `DomainEnvelope` at `mypy` check time and runtime).
   * `SqliteSinkAdapter` implements `DataSinkPort[RawPayload | HydratedDomainPayload | Decision]` (rejecting `ObservabilityEnvelope` to prevent bulk latency bloat).
   * `JsonlSinkAdapter`, `ParquetSinkAdapter`, and `CompositeSinkAdapter` accept `AnyHarnessEnvelope` and route by `category`.

### 2.3 Enforced Invariants

All 21 invariants cataloged in RFC 0018 (plus RFC 0015 export invariants `INV-EXP-*`) are adopted as binding architectural constraints:

* **Core & Package:** `INV-HAR-CORE-01`, `INV-HAR-PKG-01`, `INV-HAR-WHEEL-01`
* **Ingress:** `INV-ING-NORM-01`, `INV-ING-NO-SINK-01`, `INV-ING-PARITY-01`
* **Egress & Bundle Export:** `INV-EGR-STAGE2-01`, `INV-EGR-RO-01`, `INV-EGR-REDACT-01`, `INV-EGR-DET-01`
* **Sink Adapters:** `INV-PORT-TYPED-01`, `INV-PORT-ISOLATION-01`, `INV-PORT-OTLP-SCOPE-01`, `INV-SNK-APPEND-01`, `INV-SNK-SQLITE-01`, `INV-PORT-FAILSAFE-01`
* **Testing & Replay:** `INV-TST-OFFLINE-01`, `INV-TST-SMOKE-01`, `INV-TST-FIXTURE-01`
* **Prototype Segregation:** `INV-HAR-PROTO-01`, `INV-PROTO-ONEWAY-01`, `INV-PROTO-GRAD-01`

### 2.4 Deferred Scope

Decomposition and migration of logic from existing `ed-smoke-harness` workers (`raw_corpus_harvester.py`, `realtime_latency_worker.py`, etc.) is explicitly deferred to a subsequent stage after `ed-harness` scaffolding and contract tests are established.

## 3. Consequences

* **Positive:** Clean dependency graph (`ed-integration-smoke` consumes `ed-harness` as a library), zero prototype dependency bloat in the `ed-harness` wheel, offline-first `pytest` replay, and machine-enforced `OtlpSinkAdapter` vs. domain storage separation.
* **Negative:** Requires maintaining one additional repository (`mnaatjes/ed-harness`) and syncing lockfiles when `ed-harness` versions are bumped.
