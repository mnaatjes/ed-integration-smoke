---
title: "RFC 0028: Domain Analyzers, Output Routing, and Session CLI Wiring"
tags: ["rfc", "ed-integration-smoke", "analyzers", "session", "cli"]
created_at: "2026-12-29"
last_updated_at: "2026-12-29"
---

# RFC 0028: Domain Analyzers, Output Routing, and Session CLI Wiring

* **Status:** Accepted (Promoted to `architecture/adr/0047_domain_analyzers_and_session_cli_wiring.md`)
* **Date:** 2026-12-29
* **Author:** `@mnaatjes`
* **References:**
  * `architecture/adr/0046_workbench_directory_boundaries_and_enforcement.md`
  * `architecture/rfcs/0026_property_confluence_and_accuracy_analysis.md`
  * `ed-harness/architecture/adr/0011_sink_invariants_and_enforcement.md`
  * `ed-harness/architecture/adr/0012_envelope_analyzer_port_and_facade_improvements.md`
  * `ed-harness/architecture/designs/SDD-002_envelope_analyzer_port_and_facade.md`

---

## 1. Context and Problem Statement

Analytical tools such as **Timing / Race Skew** and **Semantic / Value Divergence** (RFC 0026) need to run across **both** `session.py live` and `session.py replay` inside `ed-integration-smoke`. `ed-harness` (`v0.6.0`, ADR 0012 / SDD-002) now provides the domain-blind `EnvelopeAnalyzerPort`, `AnalyzerOutput`, `AnalyzerSinkAdapter`, and top-level facade helpers (`create_composite_sink`, `open_replay`, `iter_envelopes`); this RFC defines how `ed-integration-smoke` implements domain-aware analyzers, isolates their outputs by regime (`live` vs. `replay`), and wires them into `scripts/session.py`.

---

## 2. Placement & Fleet Boundary (`src/analyzers/`, ADR 0046)

* **Canonical Workbench Analyzers (`src/analyzers/`):** Reusable, CLI-togglable `EnvelopeAnalyzerPort` implementations (which know about *Elite Dangerous* models, `ed-state-client`, and property paths) live under `src/analyzers/`:

```text
src/analyzers/
├── __init__.py          # Public exports: build_analyzers, list_analyzers
├── registry.py          # Canonical name -> EnvelopeAnalyzerPort factory registry
└── ...                  # Individual analyzer modules (e.g. timing_skew.py, value_divergence.py)
```

* **Experimental Prototypes (`prototypes/`):** Draft calculators stay in `prototypes/` (`INV-PROTO-ONEWAY-01`) until promoted into `src/analyzers/`.
* **Invariant Enforcement:** Add `analyzers` to `.importlinter` (`analyzers` ↛ `scripts`, `prototypes`) and update CI / `verify-all` to run `.venv/bin/mypy src/ scripts/ tests/`.
* **`ed-probes` and `ed-monitor`** remain strictly upstream fleet packages observing live `ed-*` libraries via `monitor-bus`; they never ingest `HarnessEnvelope` or depend on `ed-harness`.
* **`scripts/session.py` & [`scripts/lib/ingress_runners.py`](file:///home/michael/src/github.com/mnaatjes/ed-integration-smoke/scripts/lib/ingress_runners.py#L239)** resolve selected analyzers from `analyzers.registry` and wire them into `ed-harness`'s `AnalyzerSinkAdapter` inside `CompositeSinkAdapter`, ensuring analyzers drink from the **exact same `ed-harness` funnel** as `JsonlSinkAdapter`, `SqliteSinkAdapter`, and `session.py tail`.

---

## 3. Data-Flow & Storage Isolation (`ROUTE_A` vs. `ROUTE_B`)

```mermaid
flowchart LR
    CLI["session.py<br/>(live | replay --analyzer ...)"] --> ING["ed-harness Ingress<br/>(5 Live or JSONL Replay)"]
    ING --> ENV["HarnessEnvelope&lt;T&gt;"]
    ENV --> COMP["CompositeSinkAdapter<br/>(Single Event Loop Fan-Out)"]

    subgraph ROUTE_A["ROUTE_A: Primary Capture Store (.local/captures/)"]
        JSONL["JsonlSinkAdapter<br/>session_&lt;ts&gt;.jsonl"]
        SQLITE["SqliteSinkAdapter<br/>session_&lt;ts&gt;.db"]
    end

    subgraph ROUTE_B["ROUTE_B: Real-Time Analyzer Outputs (.local/reports/ &amp; OTLP)"]
        ASINK["AnalyzerSinkAdapter<br/>(Domain Analyzers)"]
        FIND["Descriptive Findings Stream<br/>.local/reports/&lt;regime&gt;_&lt;ts&gt;_&lt;analyzer&gt;_findings.jsonl"]
        SNAP["Summary Snapshot (flush/close)<br/>.local/reports/&lt;regime&gt;_&lt;ts&gt;_&lt;analyzer&gt;.json"]
        OTLP["OtlpSinkAdapter<br/>(regime='live'|'replay' tag)"]
        GRAF["Prometheus / Grafana"]
    end

    COMP --> JSONL
    COMP --> SQLITE
    COMP --> ASINK
    ASINK -->|"write() live findings"| FIND
    ASINK -->|"flush() / close() summary()"| SNAP
    ASINK -->|"write() MetricRecordDTO"| OTLP
    OTLP --> GRAF
```

---

## 4. Practical Rule for Analyzer Outputs (Where Data Goes)

| Analyzer Output Type | Carrier / Format | Destination | Governing Invariant |
| :--- | :--- | :--- | :--- |
| **Quantitative time-series** (e.g., delta ms, agreement ratio, conflict counters) | `HarnessEnvelope(category="observability_metric", payload=MetricRecordDTO)` | Reuse `ed-harness`'s `OtlpSinkAdapter` (Prometheus/Grafana) tagged with `regime="live" \| "replay"`, or omit via `--no-otel` | `INV-PORT-OTLP-SCOPE-01` |
| **Real-time descriptive findings** (e.g., individual divergence or skew events) | JSON lines (`output.findings`) | `.local/reports/<regime>_<ts>_<analyzer>_findings.jsonl` (appended live on `write()`/`flush()`, tail-able mid-run) | `INV-SNK-APPEND-01`, ADR 0046 |
| **Tabular summary snapshots** (e.g., per-property reliability tables) | `dict[str, Any]` from `analyzer.summary()` | CLI stdout (`rich` / `--json`) and `.local/reports/<regime>_<ts>_<analyzer>.json` (updated on periodic `flush()` checkpoints and final `close()`) | `INV-PORT-OTLP-SCOPE-01`, `INV-SNK-SQLITE-01`, ADR 0046 |
| **Portable Stage 2 bundle artifacts** (post-run) | `BundleCalculatorPort` JSON artifact | `export_corpus_bundle(..., calculators=[...])` | `INV-EGR-STAGE2-01` |

**Hard Rules:**

1. Analyzers **never** send unstructured text, raw payloads, or summary dicts into `OtlpSinkAdapter`, and **never** write high-frequency `MetricRecordDTO` streams into `SqliteSinkAdapter` (`INV-SNK-SQLITE-01`).
2. `ROUTE_B` analyzer files (`*_findings.jsonl` and `*.json`) **never** share `.local/captures/session_<ts>.jsonl` or `.db` with `ROUTE_A` captures.
3. Replay runs **never** pollute live outputs: reports use `<regime>_<ts>_<analyzer>` prefixes (`live_*` vs. `replay_*`), and OTLP metrics carry `regime="live" | "replay"` (or are suppressed via `--no-otel`).

---

## 5. Session CLI & Runner Integration

1. **Bump `ed-harness` dependency** in `pyproject.toml` to `tag = "v0.6.0"` and run `uv sync` to pull in `EnvelopeAnalyzerPort`, `AnalyzerOutput`, `AnalyzerSinkAdapter`, `create_composite_sink`, and `open_replay`.
2. **Unified Regime UX (`scripts/session.py` `live` and `replay`):**
   * `--analyzer <name>` (repeatable or comma-separated) selecting registered `EnvelopeAnalyzerPort` implementations—identical UX across `live` and `replay`.
   * `--report-dir <path>` (default `.local/reports/`).
   * `--no-otel` on `replay` to suppress OTLP emission when running offline analysis.
3. **Runner wiring (`scripts/lib/ingress_runners.py`):**
   * Construct `AnalyzerSinkAdapter(analyzers=..., observability_sink=otlp_sink, report_dir=..., regime=..., session_id=..., flush_interval_events=...)` and append it to `domain_sinks` via `create_composite_sink(...)` so `.json` summaries stay current via periodic `flush()` checkpoints while `*_findings.jsonl` streams immediately on `write()`.
   * Preserve per-sink fault isolation (`INV-PORT-FAILSAFE-01`) so analyzer errors never drop domain captures.
