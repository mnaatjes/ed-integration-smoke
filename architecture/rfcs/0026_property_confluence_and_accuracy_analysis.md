---
title: "RFC 0026: Cross-Model Property Confluence and Accuracy Analysis"
tags: ["rfc", "ed-integration-smoke", "ed-harness", "ed-probes", "ed-monitor", "grafana", "invariants"]
created_at: "2026-12-28"
last_updated_at: "2026-12-28"
---

# RFC 0026: Cross-Model Property Confluence and Accuracy Analysis

* **Status:** Draft
* **Date:** 2026-12-28
* **Author:** `@mnaatjes`
* **References:**
  * `architecture/adr/0035_ed_harness_standalone_scaffold_and_invariants.md`
  * `architecture/rfcs/0018_ed_harness_architectural_invariants_catalog.md`
  * `architecture/adr/0041_multi_ingress_live_session_and_grafana_dashboards.md`

---

## 1. Context and Problem Statement

Multiple ingress sources in the *Elite Dangerous* fleet (`ed-telemetry`, `ed-event-client`, `ed-state-client`, `ed-rules`) independently populate overlapping domain concepts (such as `ship`, `star_system`, or `docked`). In practice, two distinct failure modes occur:

1. **Timing / Race Skew (Confluence):** Different models populate the same logical property at different latencies relative to an underlying journal or status event, or fail to update within an expected window.
2. **Semantic / Value Divergence (Accuracy & Source Reliability):** Two models expose a property with the same name (e.g., `ship`), but one holds a ship type string while another holds a ship ID, stale value, or incompatible representation.

Operators need a principled way to measure **confluence** (how closely in time multiple sources populate a shared property) and **value agreement / reliability** (how consistently each source matches the canonical or peer value), and to visualize those metrics in **Grafana** without violating `ed-harness` architectural invariants.

---

## 2. Architectural Placement & Invariant Compliance

Under `architecture/adr/0035` and `architecture/rfcs/0018`, placement is strictly governed by the hexagonal package boundary:

| Component / Location | Allowed? | Governing Invariants |
| :--- | :--- | :--- |
| **`ed-harness` core or ingress (`src/ed_harness/`)** | **Forbidden** | `INV-HAR-CORE-01` & `INV-HAR-WHEEL-01` forbid importing `ed-models` / `ed-state-client` or embedding domain property semantics inside `ed-harness`. `INV-HAR-PROTO-01` forbids experimental analysis inside `src/ed_harness/`. |
| **`ed-integration-smoke/prototypes/` (or `incubator/`)** | **Legal (Phase 1)** | `INV-HAR-PROTO-01` & `INV-PROTO-ONEWAY-01` designate `prototypes/` / `incubator/` for cross-stream domain prototypes consuming `ed-harness` captures or fleet `ed-*` models. |
| **`ed-probes` / `ed-monitor` (Live Fleet)** | **Legal (Phase 2)** | `INV-PROTO-GRAD-01` graduates validated probes into standalone fleet packages emitting `MetricRecordDTO` via `MonitorBusIngressAdapter` → `OtlpSinkAdapter` (`INV-PORT-OTLP-SCOPE-01`) → Prometheus → Grafana. |
| **Stage 2 `export` Calculator (Offline)** | **Legal (Post-Run)** | `INV-EGR-STAGE2-01` & `INV-EGR-RO-01` allow read-only offline calculators reading persisted `.local/captures/*.jsonl` or `.db` files to compute session-level confluence and reliability reports. |

**Key Rule:** The analyzer **never** emits `DomainEnvelope` records into `OtlpSinkAdapter` (`INV-PORT-OTLP-SCOPE-01`). It emits only `ObservabilityEnvelope` (`MetricRecordDTO`) records containing aggregated timing deltas and agreement scores.

---

## 3. Proposed Design

### 3.1 Property Mapping & Normalization Registry

Define a declarative mapping table in the prototype (and later `ed-probes`) that maps source-specific paths to a canonical property key:

```yaml
properties:
  ship_type:
    window_ms: 2000
    sources:
      ed-telemetry: "payload.Ship"
      ed-event-client: "ship"
      ed-state-client: "ship.ship_type"
  star_system:
    window_ms: 2000
    sources:
      ed-telemetry: "payload.StarSystem"
      ed-event-client: "star_system"
      ed-state-client: "location.star_system"
```

### 3.2 Sliding-Window Confluence & Agreement Engine

For each incoming `HarnessEnvelope` (from `JsonlReplayIngressAdapter` in offline mode or live streams in `ed-probes`):

1. Extract any mapped canonical property values along with `timestamp_ns` and `source`.
2. Within the configured sliding window `window_ms`:
   * **Confluence Delta ($\Delta t$):** Record `abs(ts_a - ts_b) / 1_000_000` (ms) when two distinct sources populate the same canonical property within `window_ms`.
   * **Value Agreement Score:** Normalize values (case-folding / type coercion per property spec) and score `1.0` for exact match or `0.0` for divergence. Maintain a rolling reliability score per `(property, source)`.
   * **Missing-Peer Timeout:** If `window_ms` expires without a peer update, record a missed-confluence counter.

### 3.3 Emitted `MetricRecordDTO` Contract (Grafana-Ready)

Emit `observability_metric` records via `MonitorBusIngressAdapter` → `OtlpSinkAdapter`:

| Metric Name | Kind | Labels | Meaning |
| :--- | :--- | :--- | :--- |
| `property_confluence_delta_ms` | `histogram` | `property`, `source_a`, `source_b` | Arrival time skew (ms) between two sources populating the same property |
| `property_confluence_agreement_score` | `gauge` | `property`, `source_a`, `source_b` | Rolling agreement ratio (`0.0–1.0`) between two sources |
| `property_confluence_conflict_total` | `counter` | `property`, `source_a`, `source_b` | Count of value mismatches within the confluence window |
| `property_confluence_timeout_total` | `counter` | `property`, `source` | Count of updates where expected peer sources did not populate within `window_ms` |

---

## 4. Grafana Visualization

Provision a dedicated dashboard (e.g., `observability/grafana/dashboards/property_confluence.json`) querying `Prometheus` (`uid: "prometheus"`):

1. **Confluence Race Latency (p95 ms):** `histogram_quantile(0.95, sum by (le, property) (rate(property_confluence_delta_ms_milliseconds_bucket[5m])))`
2. **Source Agreement Score (`0.0–1.0`):** `property_confluence_agreement_score` grouped by `property`, `source_a`, `source_b`
3. **Value Conflict Rate:** `rate(property_confluence_conflict_total[5m])`
4. **Peer Timeout Rate:** `rate(property_confluence_timeout_total[5m])`

---

## 5. Phased Rollout

1. **Phase 1 (Offline Prototype):** Implement `prototypes/property_confluence_audit.py` reading `.local/captures/session_*.jsonl` via `JsonlReplayIngressAdapter` (`INV-TST-OFFLINE-01`), printing a CLI reliability table and optionally pushing `MetricRecordDTO` to `OtlpSinkAdapter` for Grafana inspection.
2. **Phase 2 (Graduation to `ed-probes`):** Once property mappings and window thresholds stabilize, graduate the live probe into `ed-probes` / `ed-monitor` (`INV-PROTO-GRAD-01`) so `session.py live` automatically captures confluence metrics via `MonitorBusIngressAdapter`.

---

## 6. Open Questions

1. Should `ed-telemetry` (`raw_telemetry`) serve as the ground-truth baseline when scoring `ed-event-client` vs. `ed-state-client` divergence?
2. Which initial canonical properties beyond `ship_type` and `star_system` (`docked`, `hull_health`, `fuel_main`) should be included in Phase 1?
