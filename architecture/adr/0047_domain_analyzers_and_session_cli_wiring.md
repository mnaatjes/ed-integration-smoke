---
title: "ADR 0047: Domain Analyzers, Output Routing, and Session CLI Wiring"
tags: ["adr", "ed-integration-smoke", "analyzers", "session", "cli", "invariants"]
created_at: "2026-12-29"
last_updated_at: "2026-12-29"
status: "accepted"
---

# ADR 0047: Domain Analyzers, Output Routing, and Session CLI Wiring

* **Status:** Accepted
* **Date:** 2026-12-29
* **Deciders:** `@mnaatjes`
* **Promoted From:** `architecture/rfcs/0028_domain_analyzers_and_session_cli_wiring.md`
* **References:**
  * `architecture/adr/0046_workbench_directory_boundaries_and_enforcement.md`
  * `architecture/rfcs/0026_property_confluence_and_accuracy_analysis.md`
  * `ed-harness/architecture/adr/0011_sink_invariants_and_enforcement.md`
  * `ed-harness/architecture/adr/0012_envelope_analyzer_port_and_facade_improvements.md`
  * `ed-harness/architecture/designs/SDD-002_envelope_analyzer_port_and_facade.md`

---

## 1. Context and Problem Statement

`ed-harness` (`v0.6.0`, ADR 0012 / SDD-002) now provides the domain-blind `EnvelopeAnalyzerPort`, `AnalyzerOutput`, `AnalyzerSinkAdapter`, and top-level facade helpers (`create_composite_sink`, `open_replay`, `iter_envelopes`). `ed-integration-smoke` needs a binding placement, output-isolation, and CLI wiring standard so domain-aware analyzers (such as Timing / Race Skew and Semantic / Value Divergence) can be toggled cleanly across both `session.py live` and `session.py replay` without violating ADR 0046 or polluting primary capture files.

---

## 2. Decision

### 2.1 Canonical Placement & Registry (`src/analyzers/`)

1. **Reusable Workbench Analyzers (`src/analyzers/`):** Canonical, CLI-togglable `EnvelopeAnalyzerPort` implementations live in `src/analyzers/` with a central `registry.py` mapping canonical names (e.g. `timing-skew`, `value-divergence`) to factories.
2. **Prototype Segregation (`INV-PROTO-ONEWAY-01`):** Experimental calculators stay in `prototypes/` until promoted to `src/analyzers/`.
3. **Boundary Enforcement (ADR 0046):** Add `analyzers` to `.importlinter` (`analyzers` ↛ `scripts`, `prototypes`) and run `.venv/bin/mypy src/ scripts/ tests/` in CI and local verification.
4. **Fleet Boundary:** `ed-probes` and `ed-monitor` remain upstream fleet packages and never import `ed-harness` or consume `HarnessEnvelope`.

### 2.2 Storage Isolation & Output Routing (`ROUTE_A` vs. `ROUTE_B`)

| Output Type | Carrier / Format | Destination | Governing Invariant |
| :--- | :--- | :--- | :--- |
| **Quantitative time-series** | `MetricRecordDTO` | `OtlpSinkAdapter` tagged with `regime="live" \| "replay"` (or suppressed via `--no-otel`) | `INV-PORT-OTLP-SCOPE-01` |
| **Real-time descriptive findings** | `AnalyzerOutput.findings` JSON lines | `.local/reports/<regime>_<ts>_<analyzer>_findings.jsonl` (live on `write()`/`flush()`) | `INV-SNK-APPEND-01`, ADR 0046 |
| **Tabular summary snapshots** | `analyzer.summary()` dict | CLI stdout + `.local/reports/<regime>_<ts>_<analyzer>.json` (`flush()` checkpoints + `close()`) | `INV-PORT-OTLP-SCOPE-01`, `INV-SNK-SQLITE-01`, ADR 0046 |

`ROUTE_B` analyzer files never share `.local/captures/session_<ts>.jsonl` or `.db` with `ROUTE_A` captures, and `replay` runs never pollute `live` outputs.

### 2.3 Unified `session.py` CLI Wiring

Pin `ed-harness` to `tag = "v0.6.0"` in `pyproject.toml`, add `--analyzer`, `--report-dir` (default `.local/reports/`), and `--no-otel` (on `replay`) to `scripts/session.py`, and wire `AnalyzerSinkAdapter` into `create_composite_sink(...)` inside `scripts/lib/ingress_runners.py`.

---

## 3. Consequences

* **Positive:** One analyzer implementation runs identically on `live` and `replay`, outputs are isolated by route and regime, and `src/analyzers/` is type-checked and import-boundary enforced.
* **Negative:** Requires updating `ed-harness` pin to `v0.6.0` and maintaining `src/analyzers/registry.py` entries as new canonical analyzers graduate from `prototypes/`.
