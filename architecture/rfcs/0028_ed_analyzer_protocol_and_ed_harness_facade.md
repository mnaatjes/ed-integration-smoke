---
title: "RFC 0028: EnvelopeAnalyzerPort in ed-harness, Output Routing, and Facade Improvements"
tags: ["rfc", "ed-harness", "analyzers", "ports", "architecture"]
created_at: "2026-12-29"
last_updated_at: "2026-12-29"
---

# RFC 0028: `EnvelopeAnalyzerPort` in `ed-harness`, Output Routing, and Facade Improvements

* **Status:** Draft
* **Date:** 2026-12-29
* **Author:** `@mnaatjes`
* **References:**
  * `architecture/adr/0035_ed_harness_standalone_scaffold_and_invariants.md`
  * `architecture/rfcs/0018_ed_harness_architectural_invariants_catalog.md`
  * `architecture/rfcs/0026_property_confluence_and_accuracy_analysis.md`
  * `architecture/rfcs/0027_workbench_directory_boundaries_and_enforcement.md`

---

## 1. Context and Problem Statement

Analytical tools such as **Timing / Race Skew** and **Semantic / Value Divergence** (RFC 0026) need to inspect streams of `HarnessEnvelope` objects across **both** `session.py live` and `session.py replay`. Without a shared contract:

1. Each new analyzer becomes an ad-hoc script in `scripts/` or `prototypes/` that duplicates JSONL parsing, live sink wiring, and report formatting.
2. Putting `HarnessEnvelope` analyzers into `ed-probes` or `ed-monitor` confuses fleet-side instrumentation (which has no dependency on `ed-harness`) with downstream harness analysis.
3. Callers in `ed-integration-smoke` must currently import internal `ed_harness.adapters.*` modules directly and wrap single-ingress pipelines manually.

`ed-harness` already solves the analogous problem for Stage 2 offline exports by exposing a **domain-blind** `BundleCalculatorPort` internally while letting host repositories pass custom domain calculators into `export_corpus_bundle()`. This RFC applies the exact same hexagonal pattern to streaming analysis: **`EnvelopeAnalyzerPort` + `AnalyzerSinkAdapter` live in `ed-harness`**, while **domain-specific analyzer implementations** live in `ed-integration-smoke`.

---

## 2. Architectural Placement & Regime Unity

| Responsibility | Repository / Layer | Knows About *Elite Dangerous* Domain? |
| :--- | :--- | :--- |
| **`EnvelopeAnalyzerPort` (`Protocol`)** | `ed-harness` (`core/ports/driven/analyzer_port.py`) | **No** (typed only against `HarnessEnvelope` & `MetricRecord`) |
| **`AnalyzerSinkAdapter` (`DataSinkPort`)** | `ed-harness` (`adapters/driven/analyzer_sink.py`) | **No** |
| **`BundleCalculatorPort` (Stage 2 batch)** | `ed-harness` (`core/ports/driven/calculator_port.py`, existing) | **No** |
| **Concrete analyzers** (`TimingSkewAnalyzer`, `ValueDivergenceAnalyzer`, property maps) | `ed-integration-smoke` (`prototypes/` or `src/`) | **Yes** (imports `ed-models`, `ed-state-client`, property paths) |
| **CLI `--analyzer` wiring & `.local/reports/`** | `ed-integration-smoke` (`scripts/session.py`, `scripts/lib/ingress_runners.py`) | **Yes** |

**Single Streaming Port (`INV-ING-PARITY-01`):** We intentionally define **one** `EnvelopeAnalyzerPort` rather than separate `LiveAnalyzerPort` and `ReplayAnalyzerPort` interfaces. Because both `live` and `replay` stream identical `HarnessEnvelope` objects through `CompositeSinkAdapter`, one port guarantees write-once, run-everywhere parity. Stage 2 offline bundles continue to use the existing `BundleCalculatorPort`.

**Fleet Boundary:** `ed-probes` and `ed-monitor` remain strictly upstream fleet packages observing live `ed-*` libraries via `monitor-bus`; they never ingest `HarnessEnvelope` or depend on `ed-harness`.

---

## 3. `ed-harness` Analyzer Port & Bridge Design

### 3.1 `EnvelopeAnalyzerPort` (`ed_harness.core.ports.driven.analyzer_port`)

```python
from collections.abc import Sequence
from typing import Any, Protocol

from ed_harness.core.domain.envelope import DataCategory, HarnessEnvelope
from ed_harness.core.ports.base import DrivenPort


class EnvelopeAnalyzerPort(DrivenPort, Protocol):
    """Domain-blind streaming analyzer port over HarnessEnvelope streams."""

    @property
    def name(self) -> str:
        """Unique identifier for registry lookup and report naming."""
        ...

    @property
    def categories(self) -> frozenset[DataCategory]:
        """Envelope categories this analyzer inspects."""
        ...

    def process(self, envelope: HarnessEnvelope[Any]) -> Sequence[Any]:
        """Consume one envelope and return 0+ MetricRecord objects."""
        ...

    def flush(self) -> Sequence[Any]:
        """Emit any pending window-expiry or timeout MetricRecord objects."""
        ...

    def summary(self) -> dict[str, Any]:
        """Return structured end-of-run summary data."""
        ...
```

### 3.2 `AnalyzerSinkAdapter` (`ed_harness.adapters.driven.analyzer_sink`)

`AnalyzerSinkAdapter` implements `DataSinkPort[Any]` and bridges one or more `EnvelopeAnalyzerPort` instances into `CompositeSinkAdapter`:

1. **`write(envelope)`:** Skips envelopes whose `category` is not in `analyzer.categories`; otherwise calls `analyzer.process(envelope)` and forwards any returned `MetricRecord`s (wrapped as `HarnessEnvelope(category="observability_metric", ...)`) to the configured observability sink (`OtlpSinkAdapter`).
2. **`flush()`:** Calls `analyzer.flush()` and forwards pending `MetricRecord`s.
3. **`close()`:** Flushes pending metrics and passes each analyzer's `(name, summary())` to an optional `report_dir` writer or callback supplied by the host environment (`ed-integration-smoke`).

Because `AnalyzerSinkAdapter` is plugged into `CompositeSinkAdapter` alongside `JsonlSinkAdapter` and `SqliteSinkAdapter`, analyzers drink from the **exact same `ed-harness` funnel** (`INV-PORT-FAILSAFE-01`) with zero duplicate ingress connections.

---

## 4. Practical Rule for Analyzer Outputs (Where Data Goes)

| Analyzer Output Type | Carrier / Format | Destination | Governing Invariant |
| :--- | :--- | :--- | :--- |
| **Quantitative time-series** (e.g., delta ms, agreement ratio, conflict counters) | `HarnessEnvelope(category="observability_metric", payload=MetricRecord)` | Reuse `ed-harness`'s `OtlpSinkAdapter` (Prometheus/Grafana) and optionally `JsonlSinkAdapter` | `INV-PORT-OTLP-SCOPE-01` |
| **Structured session summaries** (e.g., per-property reliability tables, divergence examples) | `dict[str, Any]` from `analyzer.summary()` | CLI stdout (`rich` / `--json`) and host-configured `.local/reports/<session>_<analyzer>.json` | `INV-PORT-OTLP-SCOPE-01`, `INV-SNK-SQLITE-01` |
| **Portable Stage 2 bundle artifacts** (post-run) | `BundleCalculatorPort` JSON artifact | `export_corpus_bundle(..., calculators=[...])` | `INV-EGR-STAGE2-01` |

**Hard Rule:** Analyzers **never** send unstructured text, raw payloads, or summary dicts into `OtlpSinkAdapter`, and **never** write high-frequency `MetricRecord` streams into `SqliteSinkAdapter` (`INV-SNK-SQLITE-01`).

---

## 5. Additional `ed-harness` Facade Improvements

Alongside exporting `EnvelopeAnalyzerPort` and `AnalyzerSinkAdapter` at `ed_harness.__init__`, `ed-harness` can add the following domain-blind helpers (`INV-HAR-CORE-01`):

1. **Envelope Construction Helper (`HarnessEnvelope.now`):** Auto-populate `timestamp_ns=time.time_ns()` when constructing envelopes in analyzers or adapters.
2. **Filtered Replay Reader (`iter_envelopes`):** Export `iter_envelopes(path, *, categories=None, sources=None) -> Iterator[HarnessEnvelope[Any]]` reading `.jsonl` captures read-only (`INV-EGR-RO-01`), eliminating boilerplate `JsonlReplayIngressAdapter` setup in standalone scripts and tests.
3. **Top-Level Sink & Replay Factories:** Re-export `create_composite_sink(...)` and `open_replay(...)` from `ed_harness` so callers do not reach into deep internal `ed_harness.adapters.*` module paths.
4. **Multi-Ingress Pipeline Helper (`create_multi_capture_pipeline`):** Complement `create_capture_pipeline()` (currently single-ingress) with a domain-agnostic `create_multi_capture_pipeline(ingresses: Sequence[IngressPort[Any]], sink: DataSinkPort[Any])` in `ed_harness.bootstrap.supervisor` so `scripts/lib/ingress_runners.py` can delegate concurrent fault-isolated ingress execution.

---

## 6. CLI Integration (`ed-integration-smoke`)

Once `EnvelopeAnalyzerPort` and `AnalyzerSinkAdapter` ship in `ed-harness`, `scripts/session.py` (`live` and `replay`) will accept `--analyzer <name>` and `--report-dir <path>` (default `.local/reports/`), instantiating domain analyzers from `ed-integration-smoke` and attaching `AnalyzerSinkAdapter` into `CompositeSinkAdapter` via [`scripts/lib/ingress_runners.py`](file:///home/michael/src/github.com/mnaatjes/ed-integration-smoke/scripts/lib/ingress_runners.py#L239).
