---
title: "RFC 0016: Hexagonal Data-Flow Ports and Sink Adapters for ed-harness"
tags: ["rfc", "architecture", "hexagonal", "ports-and-adapters", "ed-harness", "sinks", "portability"]
created_at: "2026-12-27"
last_updated_at: "2026-12-27"
status: "draft"
---

# RFC 0016: Hexagonal Data-Flow Ports and Sink Adapters for `ed-harness`

## 1. Context & Scope

This RFC defines **only** the hexagonal Port and Adapter contracts governing data flows in the standalone **`ed-harness`** package (`mnaatjes/ed-harness`, see [RFC 0017](0017_ed_harness_standalone_package_architecture.md)), which replaces `ed-smoke-harness`'s data-collection, sink, and export responsibilities. Process supervision, worker scheduling, CLI ergonomics, and dashboard rendering are out of scope and will be addressed separately.

Across the `ed-*` ecosystem, runtime workflows converge four distinct data categories:

1. **Raw Telemetry:** Unhydrated `ed-telemetry` payloads (`Status.json`, journal events, snapshots, file deltas).
2. **Hydrated Domain Models:** Typed `ed-models` / `GameProcessEvent` instances from `ed-event-client` and `GameState` snapshots from `ed-state-client`.
3. **Rule Outcomes:** `Decision` / outcome records emitted by `ed-rules`.
4. **Observability Signals:** Scalar timings, counters, and health metrics (`MetricRecord`) from `ed-probes` and `ed-monitor`.

Currently, `ed-smoke-harness` couples data capture and analysis directly to local SQLite schemas inside `ed-integration-smoke` (`.local/db/corpus_cache.db`, `.local/db/diagnostics.db`). This RFC replaces that coupling with a strict Port/Adapter boundary inside standalone `ed-harness` so data can be captured, fanned out, and exported across formats without modifying core workflows.

## 2. Architecture Overview

```mermaid
flowchart LR
    subgraph Sources["Upstream Data Sources"]
        TEL["ed-telemetry (Raw)"]
        EVT["ed-event-client / ed-state-client (Hydrated)"]
        RUL["ed-rules (Decision Outcomes)"]
        MON["ed-probes / ed-monitor (MetricRecord)"]
    end

    subgraph Core["Stage 1: Live Stream (ed-harness Core Ports)"]
        ING["IngressPort[T]"]
        SNK["DataSinkPort[T]"]
        ING --> SNK
    end

    subgraph Adapters["Driven Sink Adapters"]
        COMP["CompositeSinkAdapter (Fan-Out)"]
        JSONL["JsonlSinkAdapter (.jsonl)"]
        PARQ["ParquetSinkAdapter (.parquet)"]
        SQL["SqliteSinkAdapter (.db)"]
        OTLP["OtlpSinkAdapter (OTLP)"]
        COMP --> JSONL
        COMP --> PARQ
        COMP --> SQL
        COMP --> OTLP
    end

    subgraph Export["Stage 2: Offline / Post-Run"]
        EXP["BundleExportPort"]
        BUNDLE["Portable Corpus Bundle (RFC 0015)"]
        EXP --> BUNDLE
    end

    TEL --> ING
    EVT --> ING
    RUL --> ING
    MON --> ING

    SNK --> COMP

    JSONL -. "reads stored corpus" .-> EXP
    PARQ -. "reads stored corpus" .-> EXP
    SQL -. "reads stored corpus" .-> EXP
```

## 3. Core Port Contracts

### 3.1 `HarnessEnvelope` (Normalized Carrier)

All records crossing `IngressPort` into `DataSinkPort` are wrapped in a lightweight, immutable, format-agnostic Python carrier—never pre-serialized JSON strings:

```python
from dataclasses import dataclass
from typing import Literal, Generic, TypeVar

T = TypeVar("T")

DataCategory = Literal[
    "raw_telemetry",
    "hydrated_model",
    "rule_outcome",
    "observability_metric",
]

@dataclass(frozen=True)
class HarnessEnvelope(Generic[T]):
    category: DataCategory
    topic: str
    timestamp_ns: int
    source: str
    payload: T
```

### 3.2 `IngressPort` (Driving Boundary)

Normalizes upstream bus emissions (`ed-telemetry`, `ed-event-client`, `ed-rules`, `ed-monitor`) into `HarnessEnvelope` records for downstream routing.

```python
from collections.abc import AsyncIterator
from typing import Protocol

class IngressPort(Protocol[T]):
    def stream(self) -> AsyncIterator[HarnessEnvelope[T]]: ...
    async def close(self) -> None: ...
```

### 3.3 `DataSinkPort` (Driven Persistence / Streaming Boundary)

Defines the single write contract for all storage and streaming targets. Core workflows and ad-hoc calculations depend exclusively on `DataSinkPort`.

```python
from typing import Protocol

class DataSinkPort(Protocol[T]):
    def write(self, envelope: HarnessEnvelope[T]) -> None: ...
    def flush(self) -> None: ...
    def close(self) -> None: ...
```

### 3.4 `BundleExportPort` (Driven Portable Export Boundary)

Defines the contract for producing self-contained, redacted, portable datasets (e.g., RFC 0015 corpus bundles) from captured data for offline `pytest` replay, `ed-models` validation, DuckDB analysis, and `ed-sdk` simulation.

```python
from pathlib import Path
from typing import Protocol

class BundleExportPort(Protocol):
    def export(self, output_dir: Path) -> Path: ...
```

## 4. Driven Sink Adapters

| Adapter | Target Format / Protocol | Primary Data Categories | Notes |
| :--- | :--- | :--- | :--- |
| **`JsonlSinkAdapter`** | `.jsonl` / `.jsonl.zst` | All 4 categories | Default portable format; zero external dependencies; directly replayable in `pytest` and queryable via DuckDB. |
| **`ParquetSinkAdapter`** | `.parquet` | `raw_telemetry`, `hydrated_model`, `observability_metric` | Optional high-volume columnar adapter for 100k–10M+ row offline analytics. |
| **`SqliteSinkAdapter`** | `.db` (`sqlite3`) | `raw_telemetry`, `hydrated_model`, `rule_outcome` | Local runtime staging/indexing adapter; bulk high-frequency latency rows should not be persisted here. |
| **`OtlpSinkAdapter`** | OTLP (gRPC / HTTP) | `observability_metric` | Streams `MetricRecord`s to an OpenTelemetry Collector / Grafana stack; ignores or rejects raw domain payloads. |
| **`CompositeSinkAdapter`** | Fan-out (`Sequence[DataSinkPort]`) | All 4 categories | Implements `DataSinkPort` and forwards each `write()` / `flush()` / `close()` to multiple adapters simultaneously. |

## 5. Type Classifications & Output Gate Routing

> **Note:** These payload types, envelope aliases, and gate constraints are captured here as architectural targets; formal codification and static/runtime enforcement will be specified during subsequent ADR authoring.

### 5.1 Canonical Payload & Envelope Types

| Category | Concrete Payload Type(s) | Envelope Type Alias | Source Package(s) |
| :--- | :--- | :--- | :--- |
| **`raw_telemetry`** | `RawPayload = dict[str, Any]` | `RawTelemetryEnvelope = HarnessEnvelope[RawPayload]` | `ed-telemetry` |
| **`hydrated_model`** | `HydratedDomainPayload = JournalEvent \| StatusTelemetry \| GameProcessEvent \| FileDeltaEvent \| TelemetryAuditEvent \| GameState` | `HydratedModelEnvelope = HarnessEnvelope[HydratedDomainPayload]` | `ed-models`, `ed-event-client`, `ed-state-client` |
| **`rule_outcome`** | `Decision` | `RuleOutcomeEnvelope = HarnessEnvelope[Decision]` | `ed-rules` |
| **`observability_metric`** | `MetricRecord` | `ObservabilityEnvelope = HarnessEnvelope[MetricRecord]` | `ed-monitor` (`ed-probes`) |

Composite aliases:

* `DomainEnvelope = RawTelemetryEnvelope | HydratedModelEnvelope | RuleOutcomeEnvelope`
* `AnyHarnessEnvelope = DomainEnvelope | ObservabilityEnvelope`

### 5.2 Downstream Output Gate Routing

| Sink Adapter | Typed Port Signature | Static Gate (`mypy`) | Runtime Gate & Behavior |
| :--- | :--- | :--- | :--- |
| **`OtlpSinkAdapter`** | `DataSinkPort[MetricRecord]` | **Rejects** `DomainEnvelope` at type-check time | Verifies `isinstance(payload, MetricRecord)`; emits OTLP metrics/spans. (`ed-rules` `Decision`s only enter OTel if summarized into `MetricRecord` via `ed_monitor.DecisionObserverAdapter`.) |
| **`JsonlSinkAdapter`** | `DataSinkPort[Any]` (accepts `AnyHarnessEnvelope`) | Accepts all 4 envelope types | Dispatches serializer by payload type (`dict`, Pydantic `.model_dump()`, or `dataclasses.asdict()`). |
| **`ParquetSinkAdapter`** | `DataSinkPort[Any]` (accepts `AnyHarnessEnvelope`) | Accepts all 4 envelope types | Writes typed columnar batches per `(category, topic)` for offline analytics. |
| **`SqliteSinkAdapter`** | `DataSinkPort[RawPayload \| HydratedDomainPayload \| Decision]` | **Rejects** `ObservabilityEnvelope` at type-check time | Persists domain/rule records for local indexing; blocks high-volume `MetricRecord` latency bloat. |
| **`CompositeSinkAdapter`** | `DataSinkPort[Any]` (accepts `AnyHarnessEnvelope`) | Accepts all 4 envelope types | **Category-aware router:** forwards `ObservabilityEnvelope` → `[OtlpSinkAdapter, JsonlSinkAdapter]` and `DomainEnvelope` → `[JsonlSinkAdapter, SqliteSinkAdapter]`. |

## 6. Invariants

1. **`INV-PORT-TYPED-01` (Domain-Typed Boundary):** `DataSinkPort.write()` MUST accept structured `HarnessEnvelope[T]` objects, never pre-formatted JSON strings, so columnar (`ParquetSinkAdapter`) and relational (`SqliteSinkAdapter`) adapters can write typed columns directly.
2. **`INV-PORT-ISOLATION-01` (Zero Format Leakage):** Core workflows, ad-hoc calculations, and tests MUST NOT import `sqlite3`, `pyarrow`, `opentelemetry`, or file-path serialization logic directly; all I/O occurs behind `IngressPort`, `DataSinkPort`, or `BundleExportPort`.
3. **`INV-PORT-OTLP-SCOPE-01` (Observability Separation):** `OtlpSinkAdapter` handles `observability_metric` records only; full domain payloads (`raw_telemetry`, `hydrated_model`) MUST route to `JsonlSinkAdapter`, `ParquetSinkAdapter`, or `SqliteSinkAdapter`.
4. **`INV-PORT-FAILSAFE-01` (Isolated Fan-Out):** `CompositeSinkAdapter` MUST isolate adapter errors (or apply explicit per-adapter error policies) so a transient failure in one sink (e.g., `OtlpSinkAdapter`) does not drop writes to local `JsonlSinkAdapter`.
