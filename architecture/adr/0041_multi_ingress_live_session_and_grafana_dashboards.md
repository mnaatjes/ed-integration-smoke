---
title: "ADR 0041: Multi-Ingress Live Sessions and Grafana Dashboard Organization"
tags: ["adr", "ed-integration-smoke", "session", "ingress", "grafana", "otel"]
created_at: "2026-12-28"
last_updated_at: "2026-12-28"
status: "accepted"
---

# ADR 0041: Multi-Ingress Live Sessions and Grafana Dashboard Organization

* **Status:** Accepted
* **Date:** 2026-12-28
* **Deciders:** `@mnaatjes`
* **Related:**
  * `architecture/adr/0038_workbench_session_launcher_and_regime_orchestration.md`
  * `architecture/adr/0039_cli_ui_standardization_session_tail_and_clig_compliance.md`
  * `architecture/adr/0040_session_status_command.md`
  * `architecture/designs/SDD-017_multi_ingress_live_session_and_grafana_dashboards.md`

---

## 1. Context and Problem Statement

`scripts/session.py live` currently invokes `ed-harness capture`, which only connects `EdTelemetryHttpIngressAdapter` to `ed-telemetry` (`/api/v1/stream`). However, `ed-harness` already ships five live driving ingress adapters:

1. `EdTelemetryHttpIngressAdapter` (`raw_telemetry` from `ed-telemetry` SSE)
2. `EdEventClientIngressAdapter` (`hydrated_model` from `ed-event-client`)
3. `EdStateClientIngressAdapter` (`state_projection` from `ed-state-client`)
4. `EdRulesIngressAdapter` (`rule_decision` from `ed-rules`)
5. `MonitorBusIngressAdapter` (`observability_metric` from `ed-monitor` / `ed-probes`)

Without wiring these adapters into `session.py live`, operators cannot capture hydrated models, state projections, rule decisions, or probe/monitor metrics in live sessions—nor inspect them in Grafana.

---

## 2. Decision

Extend `scripts/session.py live` and `observability/grafana/` using the following architecture:

### 2.1 Multi-Ingress Composition in `scripts/lib/ingress_runners.py`

* **Keep `ed-harness` single-ingress-per-pipeline:** Do **not** turn `ed-harness` into a multi-worker supervisor (`RFC 0020`). Instead, `scripts/lib/ingress_runners.py` composes one `ed_harness.create_capture_pipeline(ingress=..., sink=...)` per enabled live ingress, sharing a single `CompositeSinkAdapter` (or per-source JSONL/SQLite/OTLP targets) inside `session.py live`'s managed worker process.
* **Declarative opt-in via `session.yaml` + `--ingress`:**
  * Default `session.yaml` enables `ed-telemetry` by default and allows enabling `ed-event-client`, `ed-state-client`, `ed-rules`, and `ed-monitor` individually (`ingress:` map) or via `--ingress all` / `--ingress telemetry,events,state`.
  * Fault isolation (`INV-PORT-FAILSAFE-01`): if an optional upstream (e.g., `ed-monitor` or `ed-rules`) is not active, its ingress logs a `[WARN]` and does not crash `ed-telemetry` capture.

### 2.2 OTLP `source` Tagging & Grafana Dashboard Organization

* **Tag metrics by `source`:** Include `source` (`ed-telemetry`, `ed-event-client`, `ed-state-client`, `ed-rules`, `ed-monitor`) alongside `category` and `topic` on OTLP capture metrics so Prometheus distinguishes every ingress cleanly.
* **Provision a dedicated Grafana folder (`ED Harness`) instead of one giant dashboard or 5 identical clones:**
  1. **`ED Harness Capture Overview` (Summary + `$source` filter):** Cross-adapter overview with a `$source` template variable (`All` or single ingress), showing total envelopes, errors (`or vector(0)`), and p95 sink latency.
  2. **Per-Domain Dashboards (only where metric shapes differ):**
     * **`ED Harness — Telemetry & Models`** (`ed-telemetry` + `ed-event-client` + `ed-state-client` rates by `topic` and hydration coverage).
     * **`ED Harness — Rules & Monitor`** (`ed-rules` decision rates/outcomes + `ed-monitor` / `ed-probes` latency/lag gauges).

### 2.3 Regime Coverage (`live` vs. `replay` vs. `export`)

* **`live` (5 network/bus driving adapters):** Requires all 5 driving ingress adapters because each upstream (`ed-telemetry`, `ed-event-client`, `ed-state-client`, `ed-rules`, `ed-monitor`) is an independent live stream.
* **`replay` (`JsonlReplayIngressAdapter` + `--ingress` filter):** Does **not** wire the 5 live network adapters because captured `.jsonl` files already preserve canonical `HarnessEnvelope` records (`category`, `source`, `topic`, `payload`) across all 5 types. Instead, `replay` adds optional `--ingress` filtering (matching `source` / `category`) and ensures `observability_metric` records route to `OtlpSinkAdapter` when `--otel` is enabled.
* **`export` (`CorpusBundleExporter`):** Already scans all `.jsonl`/`.jsonl.gz` files in `.local/captures/` across all envelope categories (`HydrationCoverageCalculator`, `RuleOutcomeSummaryCalculator`, etc.).

---

## 3. Rejected Alternatives

| Alternative | Reason Rejected |
| :--- | :--- |
| **Five separate identical dashboards (1 per adapter)** | Duplicates identical PromQL panels 5 times; hard to compare cross-layer lag. |
| **Single ungrouped mega-dashboard** | Clutters raw event rates with rule decisions and probe latency gauges. |
| **Multi-worker supervisor inside `ed-harness`** | Violates `ed-harness` facade scope (`ADR 0008` / `RFC 0020`). |

---

## 4. Consequences

* `session.py live` remains backward-compatible (`ed-telemetry` on by default) while supporting full-fleet live capture via `session.yaml` or `--ingress`.
* Grafana automatically provisions all dashboards under the `ED Harness` folder via `observability/grafana/ed-harness.yaml`.
