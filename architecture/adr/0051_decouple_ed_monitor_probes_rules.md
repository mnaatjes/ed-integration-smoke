---
title: "ADR 0051: Decouple ed-integration-smoke from ed-monitor, ed-probes, and ed-rules"
tags: ["adr", "ed-integration-smoke", "ed-harness", "analyzers", "decoupling", "observability"]
created_at: "2026-12-29"
last_updated_at: "2026-12-29"
status: "proposed"
---

# ADR 0051: Decouple `ed-integration-smoke` from `ed-monitor`, `ed-probes`, and `ed-rules`

* **Status:** Proposed
* **Date:** 2026-12-29
* **Deciders:** `@mnaatjes`
* **References:**
  * `architecture/adr/0033_ed_monitor_ed_probes_ed_rules_architecture.md` (partially retired / superseded for this workbench)
  * `architecture/adr/0047_domain_analyzers_and_session_cli_wiring.md`
  * `architecture/adr/0050_edmc_and_fleet_diagnostic_analyzers.md`

---

## 1. Context and Problem Statement

A fleet-wide audit of `ed-integration-smoke` confirmed:

1. `ed-probes` and `ed-rules` have **zero** imports in `src/`, `scripts/`, and `tests/`.
2. `ed-monitor` is imported in `src/analyzers/` **solely** for its 6-field `MetricRecord` dataclass (`from ed_monitor import MetricRecord`). `MonitorBus`, `ed-monitor` sinks, and `DecisionObserverAdapter` are unused; all OTLP export and metric routing are handled by `ed-harness` (`OtlpSinkAdapter`).
3. `scripts/analytics/tail_otel.py` and `observability/grafana/dashboards/ed_harness_rules_monitor.json` still carry `"ed_monitor"` / `"ed-rules"` display labels from earlier prototypes.

Keeping `ed-monitor[otel]`, `ed-probes`, and `ed-rules` in `pyproject.toml` adds unnecessary cross-repo dependency churn. We want to decouple `ed-integration-smoke` from all three packages without losing any analyzer, OTLP, or Grafana functionality. (Formal archival or deletion of those upstream repositories is deferred.)

---

## 2. Decision

1. **Migrate `MetricRecord` Imports in `src/analyzers/`:**
   * Once `ed-harness` exports `MetricRecord` natively, update all 9 analyzers in `src/analyzers/` (`eddn_context_readiness.py`, `event_counts.py`, `file_delta_cadence.py`, `hydration_coverage.py`, `sequence_latency.py`, `state_transition_audit.py`, `status_journal_drift.py`, `timing_skew.py`, `value_divergence.py`) from `from ed_monitor import MetricRecord` to `from ed_harness import MetricRecord`.

2. **Remove Dependencies from `pyproject.toml` and Refresh `uv.lock`:**
   * Remove `"ed-monitor[otel]"`, `"ed-probes"`, and `"ed-rules"` from `[project.dependencies]`.
   * Remove `ed-monitor`, `ed-probes`, and `ed-rules` from `[tool.uv.sources]`.
   * Remove `ed_monitor.*`, `ed_probes.*`, and `ed_rules.*` from `[[tool.mypy.overrides]]`.
   * Bump the `ed-harness` pin to the release exporting native `MetricRecord` (and `ed-state-client` once `ed-rules` is unwired), then run `uv lock` and `uv sync`.

3. **Clean Up Observability Labels and Legacy Dashboard:**
   * Update `scripts/analytics/tail_otel.py` scope/title strings from `"ed_monitor"` / `"ed-monitor OTLP Collector Tailer"` to `"ed_harness"` / `"ed-harness OTLP Collector Tailer"`.
   * Retire `observability/grafana/dashboards/ed_harness_rules_monitor.json` (superseded by `observability/grafana/dashboards/ed_harness_analyzers.json`).

---

## 3. Consequences

* **Positive:** Eliminates three unused/redundant external package dependencies from `ed-integration-smoke`; preserves 100% of analyzer metrics, `*_findings.jsonl` output, OTLP export, and Grafana `ED Harness Analyzers` dashboards.
* **Negative:** Requires sequencing behind the `ed-harness` native `MetricRecord` release (and `ed-state-client` `ed-rules` removal so `ed-rules` is not pulled transitively).
