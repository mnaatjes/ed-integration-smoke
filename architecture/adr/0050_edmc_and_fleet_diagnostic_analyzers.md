---
title: "ADR 0050: EDMC & Fleet Diagnostic Analyzers"
tags: ["adr", "ed-integration-smoke", "analyzers", "edmc", "observability"]
created_at: "2026-12-29"
last_updated_at: "2026-12-29"
status: "accepted"
---

# ADR 0050: EDMC & Fleet Diagnostic Analyzers

* **Status:** Accepted
* **Date:** 2026-12-29
* **Deciders:** `@mnaatjes`
* **References:**
  * `architecture/adr/0047_domain_analyzers_and_session_cli_wiring.md`
  * `architecture/adr/0048_variable_speed_replay_and_grafana_telemetry.md`
  * `architecture/adr/0049_sequence_latency_analyzer.md`

---

## 1. Context and Problem Statement

The initial analyzer suite (`event-counts`, `timing-skew`, `value-divergence`, `sequence-latency`) measures envelope throughput and cross-source property confluence. However, developing an *Elite Dangerous* telemetry fleet (`ed-telemetry`, `ed-event-client`, `ed-state-client`) and third-party integrations comparable to EDMC requires deeper domain-specific diagnostics:

1. Detecting silent journal event drops between raw `telemetry.journal` capture and `ed-event-client` hydration.
2. Detecting reducer lag or desynchronization between `telemetry.status` (`Flags`) and `ed-state-client` (`game_state`).
3. Auditing `GameState` state-machine invariants across consecutive frames.
4. Measuring write lag between journal triggers (`Market`, `Cargo`, `NavRoute`) and companion `telemetry.file_delta` updates.
5. Verifying EDDN context completeness (`star_system`, `system_address`, `ship_type`) on EDDN-eligible events.

---

## 2. Decision

Add five domain diagnostic analyzers under `src/analyzers/`, registered in `src/analyzers/registry.py` and wired into `observability/grafana/dashboards/ed_harness_analyzers.json`:

1. **`hydration-coverage` (`HydrationCoverageAnalyzer`):** Compares raw `telemetry.journal` event names against `ed-event-client` hydrated topics. Emits `analyzer_hydration_coverage_ratio` (gauge) and `analyzer_hydration_unmatched_total` (counter), plus `unhydrated_journal_events` findings on `flush()`.
2. **`status-journal-drift` (`StatusJournalDriftAnalyzer`):** Cross-checks `telemetry.status` bitmask `Flags` (`Docked` bit `0x1`) against `ed-state-client` `game_state.location.docked`. Emits `analyzer_status_drift_total` (counter) and `analyzer_status_drift_active` (gauge), plus `docked_state_drift` findings when drift persists past `drift_threshold_ms` (default `2000.0 ms`).
3. **`state-transition-audit` (`StateTransitionAuditAnalyzer`):** Validates `ed-state-client` `game_state` invariants (`sequence` monotonicity, `docked=True` requires non-null `station_name` or `market_id`, `star_system` changes require a recent `FSDJump`/`Location`/`CarrierJump`). Emits `analyzer_state_audit_violations_total` and `analyzer_state_audit_frames_total` (counters).
4. **`file-delta-cadence` (`FileDeltaCadenceAnalyzer`):** Measures lag (ms) between journal trigger events (`Market`, `Cargo`, `NavRoute`, `Outfitting`, `Shipyard`, `Backpack`, `ShipLocker`, `ModulesInfo`) and companion `telemetry.file_delta` `target` writes. Emits `analyzer_file_delta_lag_ms` (timing).
5. **`eddn-context-readiness` (`EddnContextReadinessAnalyzer`):** Evaluates EDDN-eligible events (`Scan`, `FSSSignalDiscovered`, `Docked`, `Market`, `Outfitting`, `Shipyard`, `FSDJump`, `SAASignalsFound`) for non-null `star_system`, `system_address`, and `ship_type`. Emits `analyzer_eddn_readiness_ratio` (gauge) and `analyzer_eddn_incomplete_total` (counter).

---

## 3. Consequences

* **Positive:** Operators gain immediate Grafana visibility into hydration completeness, reducer drift, state-machine integrity, companion file lag, and EDDN payload readiness during both `live` and `replay` sessions.
* **Negative:** None; all five analyzers are opt-in via `--analyzer <name>` or included automatically with `--analyzer all`.
