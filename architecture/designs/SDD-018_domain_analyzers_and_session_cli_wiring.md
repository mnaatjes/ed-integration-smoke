---
title: "SDD-018: Domain Analyzers (src/analyzers/) and Session CLI Wiring"
tags: ["sdd", "design", "ed-integration-smoke", "analyzers", "session", "cli"]
created_at: "2026-12-29"
last_updated_at: "2026-12-29"
status: "accepted"
---

# SDD-018: Domain Analyzers (`src/analyzers/`) and Session CLI Wiring

* **Status:** Accepted
* **Date:** 2026-12-29
* **Author:** `@mnaatjes`
* **Governing ADR:** `architecture/adr/0047_domain_analyzers_and_session_cli_wiring.md`
* **References:**
  * `architecture/adr/0046_workbench_directory_boundaries_and_enforcement.md`
  * `architecture/rfcs/0026_property_confluence_and_accuracy_analysis.md`
  * `ed-harness/architecture/designs/SDD-002_envelope_analyzer_port_and_facade.md`

---

## 1. Purpose & Scope

This Software Design Document specifies the `src/analyzers/` package layout, registry API, initial domain analyzers (`timing-skew` and `value-divergence`), `scripts/session.py` / `scripts/lib/ingress_runners.py` wiring, and boundary/test enforcement in `ed-integration-smoke`.

---

## 2. Package Layout (`src/analyzers/`)

```text
src/analyzers/
├── __init__.py          # Exports build_analyzers, list_analyzers, register_analyzer
├── registry.py          # Canonical name -> EnvelopeAnalyzerPort factory registry
├── timing_skew.py       # Timing / Race Skew analyzer (RFC 0026)
└── value_divergence.py  # Semantic / Value Divergence analyzer (RFC 0026)
```

### 2.1 `registry.py` API

* `register_analyzer(name: str, factory: Callable[[], EnvelopeAnalyzerPort]) -> None`
* `list_analyzers() -> list[str]`
* `build_analyzers(names: Sequence[str]) -> list[EnvelopeAnalyzerPort]` (raises `ValueError` with valid names if an unknown analyzer is requested).

### 2.2 Initial Domain Analyzers

1. **`TimingSkewAnalyzer` (`name="timing-skew"`):**
   * `categories = frozenset({"raw_telemetry", "hydrated_model"})`
   * Uses a bounded sliding window (`deque` / dict keyed by canonical property e.g. `ship_type`, `star_system`, `docked`) to measure arrival-time skew (`delta_ms`) between `ed-telemetry`, `ed-event-client`, and `ed-state-client`.
   * Emits `MetricRecord` (`property_confluence_delta_ms`) + descriptive skew findings (`*_findings.jsonl`) + `summary()` per-property latency stats (`count`, `avg_delta_ms`, `max_delta_ms`).
2. **`ValueDivergenceAnalyzer` (`name="value-divergence"`):**
   * `categories = frozenset({"raw_telemetry", "hydrated_model"})`
   * Compares normalized canonical property values across sources within the correlation window, tracking exact matches vs. conflicts.
   * Emits `MetricRecord` (`property_confluence_agreement_score`, `property_confluence_conflict_total`) + descriptive mismatch findings (`*_findings.jsonl`) + `summary()` reliability table per `(property, source_a, source_b)`.

---

## 3. Runner & CLI Wiring

### 3.1 `scripts/lib/ingress_runners.py`

* Accept `analyzers: Sequence[str] = ()`, `report_dir: Path = Path(".local/reports")`, `regime: str = "live"`, and `no_otel: bool = False`.
* When `analyzers` is non-empty:
  1. Resolve instances via `build_analyzers(analyzers)`.
  2. Construct `AnalyzerSinkAdapter(resolved, observability_sink=otlp_sink, report_dir=report_dir, regime=regime, flush_interval_events=50)`.
  3. Include `analyzer_sink` in `domain_sinks` passed to `create_composite_sink(...)`.
* Support both `live` (multi-ingress) and `replay` (`open_replay(file)` -> `create_capture_pipeline(...)` with `create_composite_sink(...)`).

### 3.2 `scripts/session.py`

* Add `--analyzer` (repeatable or comma-separated) and `--report-dir` (default `.local/reports/`) to `live` and `replay`.
* Add `--no-otel` to `replay` so offline analyzer runs can skip OTLP emission.

---

## 4. Boundary & Verification Updates

1. **`.importlinter`:** Add `analyzers` to `root_packages`, `workbench_independence` (`analyzers`, `prototypes`, `dashboards`, `scripts`), and `no_legacy_harness_imports`.
2. **Type-Checking:** Update `.github/workflows/ci.yml`, `GEMINI.md`, and `verify-all` to run `.venv/bin/mypy src/ scripts/ tests/`.
3. **Tests:**
   * `tests/unit/test_analyzers_registry.py`: `list_analyzers()`, `build_analyzers()`, `TimingSkewAnalyzer` & `ValueDivergenceAnalyzer` sliding-window correlation, `AnalyzerOutput`, and `summary()` assertions.
   * `tests/unit/test_session_cli_smoke.py`: `session.py replay <tmp.jsonl> --analyzer timing-skew --no-otel --report-dir <tmp_reports>` verifying `*_findings.jsonl` and `*.json` are produced cleanly.
