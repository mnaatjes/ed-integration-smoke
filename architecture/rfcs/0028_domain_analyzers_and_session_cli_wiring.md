---
title: "RFC 0028: Domain Analyzers, Output Routing, and Session CLI Wiring"
tags: ["rfc", "ed-integration-smoke", "analyzers", "session", "cli"]
created_at: "2026-12-29"
last_updated_at: "2026-12-29"
---

# RFC 0028: Domain Analyzers, Output Routing, and Session CLI Wiring

* **Status:** Draft
* **Date:** 2026-12-29
* **Author:** `@mnaatjes`
* **References:**
  * `architecture/adr/0046_workbench_directory_boundaries_and_enforcement.md`
  * `architecture/rfcs/0026_property_confluence_and_accuracy_analysis.md`
  * `ed-harness/architecture/adr/0011_sink_invariants_and_enforcement.md`
  * `ed-harness/architecture/rfcs/0007_envelope_analyzer_port_and_facade_improvements.md`

---

## 1. Context and Problem Statement

Analytical tools such as **Timing / Race Skew** and **Semantic / Value Divergence** (RFC 0026) need to run across **both** `session.py live` and `session.py replay` inside `ed-integration-smoke`. `ed-harness` RFC 0007 defines the domain-blind `EnvelopeAnalyzerPort` and `AnalyzerSinkAdapter` bridge; this RFC defines how `ed-integration-smoke` implements domain-aware analyzers, routes their outputs, and wires them into `scripts/session.py`.

---

## 2. Placement & Fleet Boundary (ADR 0046)

* **Domain analyzer implementations** (which know about *Elite Dangerous* models, `ed-state-client`, and property paths) live in `ed-integration-smoke` (`src/<package>/` for reusable analyzers, or `prototypes/` during experimentation).
* **`ed-probes` and `ed-monitor`** remain strictly upstream fleet packages observing live `ed-*` libraries via `monitor-bus`; they never ingest `HarnessEnvelope` or depend on `ed-harness`.
* **`scripts/session.py` & [`scripts/lib/ingress_runners.py`](file:///home/michael/src/github.com/mnaatjes/ed-integration-smoke/scripts/lib/ingress_runners.py#L239)** wire selected `EnvelopeAnalyzerPort` instances into `ed-harness`'s `AnalyzerSinkAdapter` inside `CompositeSinkAdapter`, ensuring analyzers drink from the **exact same `ed-harness` funnel** as `JsonlSinkAdapter`, `SqliteSinkAdapter`, and `session.py tail`.

---

## 3. Practical Rule for Analyzer Outputs (Where Data Goes)

| Analyzer Output Type | Carrier / Format | Destination | Governing Invariant |
| :--- | :--- | :--- | :--- |
| **Quantitative time-series** (e.g., delta ms, agreement ratio, conflict counters) | `HarnessEnvelope(category="observability_metric", payload=MetricRecord)` | Reuse `ed-harness`'s `OtlpSinkAdapter` (Prometheus/Grafana) and optionally `JsonlSinkAdapter` | `INV-PORT-OTLP-SCOPE-01` |
| **Structured session summaries** (e.g., per-property reliability tables, divergence examples) | `dict[str, Any]` from `analyzer.summary()` | CLI stdout (`rich` / `--json`) and `.local/reports/<session>_<analyzer>.json` | `INV-PORT-OTLP-SCOPE-01`, `INV-SNK-SQLITE-01`, ADR 0046 |
| **Portable Stage 2 bundle artifacts** (post-run) | `BundleCalculatorPort` JSON artifact | `export_corpus_bundle(..., calculators=[...])` | `INV-EGR-STAGE2-01` |

**Hard Rule:** Analyzers **never** send unstructured text, raw payloads, or summary dicts into `OtlpSinkAdapter`, and **never** write high-frequency `MetricRecord` streams into `SqliteSinkAdapter` (`INV-SNK-SQLITE-01`).

---

## 4. Session CLI & Runner Integration

1. **Bump `ed-harness` dependency** in `pyproject.toml` once `ed-harness` RFC 0007 is implemented and tagged.
2. **CLI flags (`scripts/session.py` `live` and `replay`):**
   * `--analyzer <name>` (repeatable or comma-separated) selecting registered `EnvelopeAnalyzerPort` implementations.
   * `--report-dir <path>` (default `.local/reports/`).
3. **Runner wiring (`scripts/lib/ingress_runners.py`):**
   * Construct `AnalyzerSinkAdapter(analyzers=..., observability_sink=otlp_sink, report_dir=...)` and append it to `domain_sinks` in `CompositeSinkAdapter`.
   * Preserve per-sink fault isolation (`INV-PORT-FAILSAFE-01`) so analyzer errors never drop domain captures.
