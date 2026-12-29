---
title: "ADR 0049: Streaming Sequence Latency Analyzer (sequence-latency)"
tags: ["adr", "ed-integration-smoke", "analyzers", "latency", "observability"]
created_at: "2026-12-29"
last_updated_at: "2026-12-29"
status: "accepted"
---

# ADR 0049: Streaming Sequence Latency Analyzer (`sequence-latency`)

* **Status:** Accepted
* **Date:** 2026-12-29
* **Deciders:** `@mnaatjes`
* **References:**
  * `architecture/adr/0047_domain_analyzers_and_session_cli_wiring.md`
  * `architecture/designs/SDD-018_domain_analyzers_and_session_cli_wiring.md`
  * `architecture/rfcs/0026_property_confluence_and_accuracy_analysis.md`

---

## 1. Context and Problem Statement

`TimingSkewAnalyzer` (`timing-skew`) measures arrival-time skew *across different sources* for the same property, while `ValueDivergenceAnalyzer` (`value-divergence`) compares values within a fixed `window_ms` (`2000 ms`). To tune `window_ms` empirically—and to detect reducer or stream stalls—operators also need streaming **sequence / cadence latency** (`ts_n - ts_{n-1}`) per `(source, topic)` in both `live` and `replay` sessions.

---

## 2. Decision

Add `SequenceLatencyAnalyzer` (`src/analyzers/sequence_latency.py`), registered in `src/analyzers/registry.py` under `"sequence-latency"`:

1. **Scope:** Implements `EnvelopeAnalyzerPort` across all 4 `DataCategory` values.
2. **Measurement:** Tracks the previous `timestamp_ns` per `(source, topic)` key (clamping minor negative inversions to `0.0`), emitting `MetricRecord(kind="timing", name="analyzer_sequence_latency_ms", value=delta_ms, ...)`.
3. **Findings (`*_findings.jsonl`):** Emits a descriptive finding whenever `delta_ms >= spike_threshold_ms` (default `5000.0 ms`), plus `GameState.sequence` step metadata when `payload` exposes an integer `sequence`.
4. **Summary (`*.json`):** Reports `count`, `min_ms`, `avg_ms`, `p95_ms`, `max_ms`, and `spikes` per `<source>:<topic>` key so operators can size `PropertySpec.window_ms` from observed p95 latencies.

---

## 3. Consequences

* **Positive:** Gives empirical `p95_ms` and `max_ms` cadence data per `(source, topic)` to calibrate `PropertySpec.window_ms` and spot stalled streams.
* **Negative:** None; `--analyzer sequence-latency` is opt-in (or included via `--analyzer all`).
