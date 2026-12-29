---
title: "Reference: Domain Analyzers, Metrics, and Outputs"
tags: ["reference", "diataxis", "ed-integration-smoke", "analyzers", "grafana", "prometheus"]
created_at: "2026-12-29"
last_updated_at: "2026-12-29"
---

# Reference: Domain Analyzers, Metrics, and Outputs

This reference documents every canonical analyzer registered in `src/analyzers/registry.py`, what its telemetry represents, the files and Prometheus metrics it produces, and how to interpret its outputs with concrete examples.

---

## 1. Output Channels

Every analyzer implements `ed_harness.EnvelopeAnalyzerPort` and emits data across three channels during `live` and `replay` sessions:

| Channel | Destination | Update Timing | Purpose |
| :--- | :--- | :--- | :--- |
| **Metrics (`MetricRecord`)** | OTLP -> Prometheus -> Grafana (`ED Harness Analyzers`) | Real-time per `process()` call | Time-series graphs (`counter`, `gauge`, `timing`) |
| **Findings (`*_findings.jsonl`)** | `.local/captures/<session>_findings.jsonl` | Real-time + `flush()` on close | Structured anomaly records (spikes, drift, missing events) |
| **Summary (`*.json`)** | Session summary JSON / `analyzer.summary()` | End of session (`close()`) | Aggregated counts, ratios, percentiles, and breakdowns |

### Running Analyzers via CLI

```bash
# Run all 9 canonical analyzers against a recorded capture with Grafana enabled
.venv/bin/python scripts/session.py replay .local/captures/session_20261228_024040.jsonl \
  --analyzer all \
  --otel \
  --speed 5

# Run specific analyzers only
.venv/bin/python scripts/session.py replay .local/captures/session_20261228_024040.jsonl \
  --analyzer hydration-coverage \
  --analyzer state-transition-audit
```

---

## 2. Canonical Analyzer Catalog

### 2.1 `event-counts` (`EventCountsAnalyzer`)

Tracks total envelope throughput and discovers every unique `(source, topic)` pair seen in the stream.

* **Categories:** `raw_telemetry`, `hydrated_model`, `rule_outcome`, `observability_metric`
* **Grafana Panel:** *Analyzer Events Processed (Total)* (`id: 4`)
* **Prometheus Metric:** `analyzer_event_total` (`counter`, running total of envelopes processed)
* **Findings (`*_findings.jsonl`):**
  * `new_source_topic`: Emitted once the first time a `(source, topic)` pair appears.
  * `milestone`: Emitted every `milestone_interval` envelopes (default `100`).

#### Example Output & Interpretation

```json
{
  "analyzer": "event-counts",
  "event": "new_source_topic",
  "category": "hydrated_model",
  "source": "ed-event-client",
  "topic": "FSDJump",
  "total_seen": 42
}
```

* **What it means:** `ed-event-client` emitted its first `FSDJump` envelope at envelope #42. If `analyzer_event_total` stops climbing during a `live` session while Elite Dangerous is active, the upstream ingress adapter or WebSocket stream has stalled.

---

### 2.2 `timing-skew` (`TimingSkewAnalyzer`)

Measures arrival-time skew (in milliseconds) when two *different* sources (`ed-telemetry`, `ed-event-client`, `ed-state-client`) populate the same canonical property (such as `star_system`, `docked`, or `hull_health`) within a `window_ms` window (default `2000 ms`).

* **Categories:** `raw_telemetry`, `hydrated_model`
* **Grafana Panel:** *Confluence Arrival Skew (ms)* (`id: 2`)
* **Prometheus Metric:** `property_confluence_delta_ms` (`timing`, `abs(ts_b - ts_a)` in ms)
* **Findings (`*_findings.jsonl`):** Emitted for each cross-source pair within `window_ms`.

#### Example Output & Interpretation

```json
{
  "analyzer": "timing-skew",
  "property": "star_system",
  "source_a": "ed-telemetry",
  "source_b": "ed-event-client",
  "delta_ms": 14.823
}
```

* **What it means:** `ed-event-client` hydrated `star_system` 14.8 ms after `ed-telemetry` emitted the raw journal line. Rising `property_confluence_delta_ms` indicates hydration or reducer backlog.

---

### 2.3 `value-divergence` (`ValueDivergenceAnalyzer`)

Compares normalized values of canonical properties populated by different sources within `window_ms` (default `2000 ms`) to detect semantic disagreements.

* **Categories:** `raw_telemetry`, `hydrated_model`
* **Grafana Panels:**
  * *Cross-Source Agreement Score (0.0-1.0)* (`id: 1`)
  * *Value Conflict Events* (`id: 3`)
* **Prometheus Metrics:**
  * `property_confluence_agreement_score` (`gauge`, `0.0` to `1.0` rolling match ratio per `(property, source_a, source_b)`)
  * `property_confluence_conflict_total` (`counter`, running total of value mismatches)
* **Findings (`*_findings.jsonl`):** Emitted whenever normalized values differ within the window.

#### Example Output & Interpretation

```json
{
  "analyzer": "value-divergence",
  "property": "docked",
  "source_a": "ed-telemetry",
  "value_a": true,
  "source_b": "ed-state-client",
  "value_b": false,
  "delta_ms": 120.5
}
```

* **What it means:** An agreement score of `1.0` means all overlapping sources agree 100%. A drop below `1.0` paired with a jump in `property_confluence_conflict_total` means either a reducer bug or a stale state projection (for example, `ed-state-client` still reporting `docked=false` after `Status.json` or `Docked` reported `true`).

---

### 2.4 `sequence-latency` (`SequenceLatencyAnalyzer`)

Measures inter-event cadence latency (`ts_n - ts_{n-1}` in ms) independently for each `(source, topic)` stream.

* **Categories:** `raw_telemetry`, `hydrated_model`, `rule_outcome`, `observability_metric`
* **Grafana Panel:** *Sequence / Cadence Latency (ms)* (`id: 5`)
* **Prometheus Metric:** `analyzer_sequence_latency_ms` (`timing`, milliseconds since the previous envelope on the same `(source, topic)`)
* **Findings (`*_findings.jsonl`):** Emitted as `latency_spike` when `delta_ms >= spike_threshold_ms` (default `5000.0 ms`).
* **Summary (`*.json`):** Reports `intervals`, `min_ms`, `avg_ms`, `p95_ms`, `max_ms`, and `spikes` per `<source>:<topic>` key.

#### Example Output & Interpretation

```json
{
  "intervals": 1185,
  "min_ms": 12.4,
  "avg_ms": 480.2,
  "p95_ms": 1950.0,
  "max_ms": 6200.5,
  "spikes": 1
}
```

* **What it means:** Use `p95_ms` to calibrate confluence `window_ms` values. If `ed-state-client:game_state` has `p95_ms = 1950.0`, a `2000 ms` confluence window is tight and may miss late updates during busy gameplay.

---

### 2.5 `hydration-coverage` (`HydrationCoverageAnalyzer`)

Compares raw journal event names from `ed-telemetry` (`telemetry.journal`) against hydrated topics emitted by `ed-event-client` to detect silent event drops or missing schema models.

* **Categories:** `raw_telemetry`, `hydrated_model`
* **Grafana Panel:** *Hydration Coverage Ratio (0.0-1.0)* (`id: 6`)
* **Prometheus Metrics:**
  * `analyzer_hydration_coverage_ratio` (`gauge`, `min(1.0, total_hydrated / total_raw)`)
  * `analyzer_hydration_unmatched_total` (`counter`, sum of `max(0, raw_count - hydrated_count)` across journal event types)
* **Findings (`*_findings.jsonl`):** Emitted on `flush()` as `unhydrated_journal_events` for any journal event type where `raw_count > hydrated_count`.

#### Example Output & Interpretation

```json
{
  "total_raw": 1185,
  "total_hydrated": 1186,
  "coverage_ratio": 1.0,
  "unhydrated_by_event": {
    "MaterialCollected": 1,
    "ShipTargeted": 6
  }
}
```

* **What it means:** Even though overall throughput looks `1.0`, `unhydrated_by_event` reveals that 1 `MaterialCollected` and 6 `ShipTargeted` raw journal events were never hydrated by `ed-event-client` (indicating missing or failing event decoders in `ed-schema` / `ed-event-client`).

---

### 2.6 `status-journal-drift` (`StatusJournalDriftAnalyzer`)

Cross-checks the `Flags` bitmask (`0x1` = `Docked`) from `ed-telemetry` (`telemetry.status`) against `location.docked` from `ed-state-client` (`game_state`) to detect reducer lag or desynchronization.

* **Categories:** `raw_telemetry`, `hydrated_model`
* **Grafana Panel:** *Status vs GameState Drift* (`id: 7`)
* **Prometheus Metrics:**
  * `analyzer_status_drift_active` (`gauge`, `1.0` when `status_docked != state_docked`, else `0.0`)
  * `analyzer_status_drift_total` (`counter`, cumulative drift episodes exceeding `drift_threshold_ms`, default `2000.0 ms`)
* **Findings (`*_findings.jsonl`):** Emitted as `docked_state_drift` when a mismatch persists beyond `drift_threshold_ms`.

#### Example Output & Interpretation

```json
{
  "comparisons": 2168,
  "drift_events": 10,
  "currently_drifted": true,
  "last_status_docked": true,
  "last_state_docked": false
}
```

* **What it means:** `Status.json` reports the ship is docked (`Flags & 0x1 == 1`), while `ed-state-client` still reports `location.docked == false`. Brief sub-second mismatches during docking are normal; sustained `analyzer_status_drift_active == 1.0` means the state reducer missed or misapplied a `Docked` or `Location` event.

---

### 2.7 `state-transition-audit` (`StateTransitionAuditAnalyzer`)

Audits consecutive `ed-state-client` (`game_state`) frames against state-machine invariants:

1. `sequence_regression`: `sequence` decreased compared to the previous frame.
2. `docked_without_station`: `location.docked` is `True`, yet both `location.station_name` and `location.market_id` are `null`.
3. `unexplained_system_jump`: `location.star_system` changed without a preceding `FSDJump`, `Location`, or `CarrierJump` from `ed-event-client` within `jump_grace_ms` (default `10000.0 ms`).

* **Categories:** `hydrated_model`
* **Grafana Panel:** *State Transition Audit* (`id: 8`)
* **Prometheus Metrics:**
  * `analyzer_state_audit_frames_total` (`counter`, total `game_state` frames audited)
  * `analyzer_state_audit_violations_total` (`counter`, cumulative invariant violations)
* **Findings (`*_findings.jsonl`):** Emitted as `state_invariant_violation` with `rule`, `sequence`, and `detail`.

#### Example Output & Interpretation

```json
{
  "frames_audited": 1186,
  "violations_total": 14,
  "violations_by_rule": {
    "docked_without_station": 14
  }
}
```

* **What it means:** Across 1,186 `game_state` frames, 14 frames had `docked: true` with no `station_name` or `market_id` (commonly caused by starting a capture while already docked before a `Location` or `Docked` event arrives, or a reducer clearing station fields prematurely).

---

### 2.8 `file-delta-cadence` (`FileDeltaCadenceAnalyzer`)

Measures the write lag (in milliseconds) between journal trigger events (`Market`, `Cargo`, `NavRoute`, `Outfitting`, `Shipyard`, `Backpack`, `ShipLocker`, `ModulesInfo`) and the corresponding `telemetry.file_delta` notification (`target` field).

* **Categories:** `raw_telemetry`, `hydrated_model`
* **Grafana Panel:** *Companion File-Delta Lag (ms)* (`id: 9`)
* **Prometheus Metric:** `analyzer_file_delta_lag_ms` (`timing`, milliseconds between journal trigger and `telemetry.file_delta`)
* **Findings (`*_findings.jsonl`):** Emitted as `file_delta_lag_spike` when lag `>= spike_threshold_ms` (default `5000.0 ms`).

#### Example Output & Interpretation

```json
{
  "matched_count": 55,
  "avg_lag_ms": 1371.193,
  "max_lag_ms": 48954.458,
  "by_target": {
    "Cargo.json": { "matched": 1, "avg_ms": 23.15, "max_ms": 23.15 },
    "Market.json": { "matched": 1, "avg_ms": 46.585, "max_ms": 46.585 },
    "NavRoute.json": { "matched": 10, "avg_ms": 7343.747, "max_ms": 48954.458 }
  },
  "unmatched_triggers": ["Cargo.json"]
}
```

* **What it means:** `Market.json` and `Cargo.json` normally flush within ~25–50 ms of their journal trigger. High lag on `NavRoute.json` or entries in `unmatched_triggers` indicates either delayed filesystem writes by the game or missed `file_delta` events.

---

### 2.9 `eddn-context-readiness` (`EddnContextReadinessAnalyzer`)

Evaluates EDDN-eligible events (`Scan`, `FSSSignalDiscovered`, `Docked`, `Market`, `Outfitting`, `Shipyard`, `FSDJump`, `SAASignalsFound`) to verify that required header context (`star_system`, `system_address`, `ship_type`) is populated from either the event payload or `ed-state-client` `game_state`.

* **Categories:** `raw_telemetry`, `hydrated_model`
* **Grafana Panel:** *EDDN Context Readiness (0.0-1.0)* (`id: 10`)
* **Prometheus Metrics:**
  * `analyzer_eddn_readiness_ratio` (`gauge`, `ready_total / eligible_total`)
  * `analyzer_eddn_incomplete_total` (`counter`, count of eligible events missing one or more required context fields)
* **Findings (`*_findings.jsonl`):** Emitted as `eddn_incomplete_context` with `journal_event` and `missing_fields`.

#### Example Output & Interpretation

```json
{
  "eligible_total": 194,
  "ready_total": 194,
  "incomplete_total": 0,
  "readiness_ratio": 1.0,
  "missing_field_counts": {}
}
```

* **What it means:** `readiness_ratio: 1.0` means every EDDN-eligible event had complete `star_system`, `system_address`, and `ship_type` context and could be safely published without dropping or corrupting EDDN schema headers. Any `incomplete_total > 0` pinpoints which context field (`missing_field_counts`) was uninitialized when the event fired.
