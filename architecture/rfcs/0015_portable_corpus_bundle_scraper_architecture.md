---
title: "RFC 0015: Portable Corpus Bundle Scraper Architecture"
tags: ["rfc", "ed-integration-smoke", "ed-models", "ed-sdk", "corpus", "scraper"]
created_at: "2026-12-23"
last_updated_at: "2026-12-23"
status: "draft"
---

# RFC 0015: Portable Corpus Bundle Scraper Architecture

## 1. Context & Goal

`ed-integration-smoke` has accumulated **47,099** raw events in `.local/db/corpus_cache.db`, **163** audit sessions in `.local/db/diagnostics.db`, and **3,413+** observability records in `.local/metrics.jsonl`. Before compressing or pruning harness stores, we need a deterministic scraper to export a **portable, compact JSON/JSONL corpus bundle** for:

* **`ed-models`:** Enum/property-value inventories and schema hydration fixtures.
* **Future `ed-sdk`:** Accurate `ed-telemetry` emission facsimiles, `Status.json` / snapshot / journal log generators, and frequency-weighted stream simulators.

## 2. Location & Behavior

* **Location:** `scripts/export_corpus_bundle.py` in `ed-integration-smoke` (reads local `.local/db/` stores directly; zero coupling from `ed-models` or `ed-sdk` back to `ed-integration-smoke`).
* **Output Bundle (`.local/exports/corpus_bundle_<YYYYMMDD>/`):**
  1. `manifest.json` — Source DB counts, `ed_telemetry` / `ed_models` versions, and SHA-256 checksums.
  2. `frequencies.json` — Exact counts by `topic` and `event_name`, plus inter-event timing distributions (`avg_delta_ms`, `mutually_exclusive`).
  3. `property_inventory.json` — Observed JSON keys, Python/JSON types, min/max numeric ranges, and bounded distinct value sets (for enums/flags) extracted per `event_name`.
  4. `facsimiles/<topic>.jsonl` — Deduplicated/representative real `payload_json` samples (journal events, `Status.json`, snapshots, file deltas, lifecycle events).

## 3. Invariants

1. **`INV-EXP-RO-01` (Strictly Read-Only):** Scraper opens `corpus_cache.db` and `diagnostics.db` in SQLite read-only mode (`?mode=ro`) and never mutates or prunes source tables.
2. **`INV-EXP-DET-01` (Deterministic Output):** Sorted keys, sorted event names, and deterministic sampling/deduplication (`raw_hash` / `event_name` order) produce identical bundles for identical DB state.
3. **`INV-EXP-REDACT-01` (No Secrets / Host Leakage):** Strips or normalizes local hostnames, API keys, and absolute local filesystem paths (`source_url` host, `target_url`).
4. **`INV-EXP-CAP-01` (Bounded Cardinality):** High-cardinality free-text/ID fields do not explode `property_inventory.json` (cap distinct example values per property, e.g., `<= 50`, while preserving full enum sets).

## 4. Sources & Properties to Harvest

| Property / Data | Source (`table.column` / file) | Why It Should Be Harvested |
| :--- | :--- | :--- |
| **`topic`, `event_name`, `payload_json`** | `corpus_cache.db` -> `raw_telemetry_events` | Ground-truth raw emissions for building `Status.json`, snapshot, journal, and `file_delta` facsimiles + `ed-models` property-value inventories. |
| **`timestamp`, `created_at`, `producer_version`** | `corpus_cache.db` -> `raw_telemetry_events` | Accurate envelope metadata and version-tagged `ed-telemetry` wire format simulation. |
| **`raw_hash`, `payload_bytes`** | `corpus_cache.db` -> `raw_telemetry_events` | Deterministic deduplication of identical payloads and realistic payload-size distributions. |
| **`event_type`, `topic`, `count`** | `diagnostics.db` -> `hydrated_event_counts` | Real-world event frequency weights for `ed-sdk` synthetic stream generators. |
| **`event_a`, `event_b`, `co_occurrence_count`, `avg_delta_ms`, `mutually_exclusive`** | `diagnostics.db` -> `event_relationships` | Models realistic event ordering, timing gaps, and mutual-exclusion rules in `ed-sdk` simulators. |
| **`hydrated_class`, `event_name`, `is_generic_fallback`, `field_count`** | `diagnostics.db` -> `hydrated_observations` | Identifies which raw events hydrate to typed `ed-models` classes vs. generic fallbacks. |
| **`category`, `detail`, `raw_payload_json`** | `diagnostics.db` -> `diagnostic_anomalies` | Captures edge-case / malformed payloads for negative regression tests. |
| **`kind`, `name`, `value` (`apply_event_ms`)** | `.local/metrics.jsonl` | Baseline performance budgets and `ed-rules` decision match/miss ratios for `ed-sdk` benchmarks. |

## 5. Properties NOT to Harvest (and Why)

| Excluded Property / Table | Source | Why It Should NOT Be Harvested |
| :--- | :--- | :--- |
| **`event_latencies` (11.15M rows)** | `diagnostics.db` -> `event_latencies` | Massive machine-specific timing noise (`ingest_latency_ms`, `recorded_at`); zero value for `ed-models` or `ed-sdk` facsimiles. |
| **`source_url`, `target_url`, `api_key`** | `raw_telemetry_events` / `audit_sessions` | Local homelab hostnames (`http://michael-desktop:8080`) and credentials that leak environment details. |
| **`harvested_at`, `received_at`, `recorded_at`, `session_id`, `session_uuid`** | `corpus_cache.db` / `diagnostics.db` | Ephemeral local harness run IDs and wall-clock scrape times unrelated to game/telemetry semantics. |
| **`rss_mb`, `loop_lag_ms`, `worker_duration_ms`** | `.local/metrics.jsonl` | Local supervisor/harness process health metrics, not game-data or `ed-telemetry` contract behavior. |
| **`exobio_bayesian_resolutions` (`posterior`, `priors_used`)** | `diagnostics.db` | Prototype-specific (`exobio_scout`) derived math outputs, not `ed-models` or `ed-telemetry` wire contracts. |

## 6. Downstream End-Use & Analysis Matrix

| End-Use | Responsible Package | Bundle Inputs Used | Analysis & Derivation Processes |
| :--- | :--- | :--- | :--- |
| **1. Schema accuracy & missing `ed-models`** | **`ed-models`** | `property_inventory.json`, `hydrated_observations` (`is_generic_fallback`), `facsimiles/` | Field-diffing against Pydantic models, enum/type range validation, and identifying unmapped or generic-fallback event types. |
| **2. Deterministic derivation & mutexes** | **`ed-state-client`** | `frequencies.json` (`event_relationships`, `mutually_exclusive`, `avg_delta_ms`), `facsimiles/` | Co-occurrence graph analysis, mutual-exclusion detection, and reducer state-transition verification. |
| **3. Live simulation & synthetic streams** | **`ed-sdk`** *(future)* | `frequencies.json`, `facsimiles/<topic>.jsonl` | Frequency-weighted event sampling, inter-event delay modeling, and synthetic `ed-telemetry` / `Status.json` / journal log generation. |
| **4. Portable CI test fixtures** | **`ed-sdk`** *(and `ed-schema`)* | `facsimiles/<topic>.jsonl`, `diagnostic_anomalies` | Payload deduplication, PII/host redaction verification, and positive/negative contract fixture packaging for downstream `dev` dependencies. |
