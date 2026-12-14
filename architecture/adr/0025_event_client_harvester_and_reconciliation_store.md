---
title: "ADR 0025: Live `ed-event-client` Harvester Worker (`event_client_harvester`) and Hydrated Observation Schema"
tags: ["architecture", "adr", "ed-integration-smoke", "ed-event-client", "ed-smoke-harness", "reconciliation", "sqlite"]
created_at: "2026-12-14"
last_updated_at: "2026-12-14"
status: "accepted"
---

# ADR 0025: Live `ed-event-client` Harvester Worker (`event_client_harvester`) and Hydrated Observation Schema

## Context

With `raw_corpus_harvester` ([ADR 0024](0024_raw_corpus_harvester_and_corpus_store.md)) capturing lossless raw `ed-telemetry` rows from `GET /api/v1/events/query` into `.local/db/corpus_cache.db`, we now have the upstream ground truth on `prd-mgr-01`.

To verify end-to-end delivery parity, `ed-models` hydration fidelity, deduplication behavior, and LAN streaming latency for `ed-event-client` (`v0.1.1`), we need a complementary live SSE worker that consumes `GET /api/v1/events/stream` through the full client stack (`ed-transport` → `ed-client-core` → `ed-event-client`) and records deterministic reconciliation metadata without duplicating raw JSON payloads.

## Decision

We will extend `DiagnosticsStore` to schema `user_version = 2` and add **`event_client_harvester`** under `src/ed_smoke_harness/workers/`:

1. **`DiagnosticsStore` Schema Migration (`PRAGMA user_version = 2` in `src/ed_smoke_harness/store.py`):**
   - Add an idempotent migration creating `hydrated_observations` linked to `audit_sessions(session_id)` via `ON DELETE CASCADE` (inheriting the full `ed-*` version vector, `started_at`/`ended_at` live window bounds, and `prune_sessions()` cascade cleanup):

     ```sql
     CREATE TABLE IF NOT EXISTS hydrated_observations (
         id INTEGER PRIMARY KEY AUTOINCREMENT,
         session_id INTEGER NOT NULL,
         source_endpoint TEXT NOT NULL,
         hydrated_class TEXT NOT NULL,
         event_name TEXT,
         is_generic_fallback INTEGER NOT NULL DEFAULT 0,
         event_timestamp TEXT,
         received_at TEXT NOT NULL,
         latency_ms REAL,
         field_count INTEGER NOT NULL DEFAULT 0,
         FOREIGN KEY (session_id)
             REFERENCES audit_sessions(session_id) ON DELETE CASCADE
     );

     CREATE INDEX IF NOT EXISTS idx_obs_session ON hydrated_observations(session_id);
     CREATE INDEX IF NOT EXISTS idx_obs_class ON hydrated_observations(hydrated_class);
     CREATE INDEX IF NOT EXISTS idx_obs_event_name ON hydrated_observations(event_name);
     CREATE INDEX IF NOT EXISTS idx_obs_fallback ON hydrated_observations(is_generic_fallback);
     ```

   - Add CRUD methods to `DiagnosticsStore`:
     - `record_observation(session_id, source_endpoint, hydrated_class, event_name, is_generic_fallback, event_timestamp, received_at, latency_ms, field_count) -> int`
     - `query_observations(session_id=None, hydrated_class=None, generic_fallback_only=False, limit=100) -> list[dict[str, Any]]`
   - Include `total_observations` in `DiagnosticsStore.get_summary()`.
2. **Headless Worker `event_client_harvester` (`src/ed_smoke_harness/workers/event_client_harvester.py`):**
   - Accepts `--base-url`, `--db-path` (`.local/db/diagnostics.db`), `--telemetry-version`, `--heartbeat-interval` (default `15.0s`), `--max-events` (`0` = run until `SIGTERM`/`SIGINT`), and `--no-filter-historical` (defaults to `filter_historical=True`).
   - Connects live via `ed_event_client.create_event_client(base_url=..., filter_historical=...)` targeting `source_endpoint = "/api/v1/events/stream"`.
   - Subscribes via `@client.on(...)` to:
     - `JournalEvent` (covers all 287 `ed-models` subclasses + base `JournalEvent` fallback)
     - `StatusTelemetry`
     - `StreamConnectedEvent`, `FileDeltaEvent`, `TelemetryAuditEvent` (ADR-0005 control plane)
   - For each received event:
     - Computes `received_at` (UTC ISO-8601) and `latency_ms` (`(received_at - event_timestamp) * 1000` when a valid inner UTC timestamp exists).
     - Writes a compact observation via `DiagnosticsStore.record_observation(...)` and increments `DiagnosticsStore.record_event_count(...)`.
     - Flags `is_generic_fallback = True` when `type(event) is JournalEvent` (unmodeled Frontier event), recording a `generic_fallback` anomaly in `DiagnosticsStore` and emitting `reporter.warn("generic_fallback", ...)`.
     - Records a `control_audit` anomaly on non-routine `TelemetryAuditEvent` actions (e.g., `part_rollover`, `error`, `truncated`).
   - Emits bounded Logfmt status lines exclusively via `WorkerReporter("event_client_harvester")` (`started`, `connected`, `heartbeat`, `generic_fallback`, `stream_error`, `signal_received`, `stopped`).
   - Traps `SIGINT`/`SIGTERM`, stops `EliteEventClient` cleanly, closes `DiagnosticsStore` (`exit_status="clean"`), and exits `0` within `5.0s`.
3. **Registry & Compliance Integration:**
   - Register `event_client_harvester` in `smoke_registry.toml` under `profiles = ["harvest", "default"]` with `--base-url "{base_url}"`, `--db-path "{db_dir}/diagnostics.db"`, and `--telemetry-version "{telemetry_version}"`.
   - Passes all 3 layers of `tests/test_worker_compliance.py` (zero direct `sqlite3`, zero bare `print()`, zero TTY imports, valid `smoke_registry.toml` entry, clean `--help` exit).
   - Add `tests/test_event_client_harvester.py` verifying `user_version = 2` migration, observation recording, generic `JournalEvent` fallback detection, latency calculation, and clean teardown using a fake/mocked event stream.

## Consequences

### Positive

- **End-to-End Parity Auditing:** Running `raw_corpus_harvester` and `event_client_harvester` concurrently under `uv run ed-smoke-session start` enables deterministic SQL reconciliation of raw `/api/v1/events/query` vs. hydrated `/api/v1/events/stream` delivery within exact `[started_at, ended_at]` windows.
- **Automatic `ed-models` Drift Detection:** Any new Frontier event that falls back to base `JournalEvent` is immediately surfaced in `diagnostic_anomalies` and live `WARN` output.
- **Compact Storage:** ~120 bytes per hydrated observation with zero duplicate raw JSON payloads; cascades automatically with `ed-smoke-session db prune`.

### Negative

- `diagnostics.db` grows linearly (~120 bytes/event, ~0.3–1 MB/hr of active play) during live sessions; cleanly bounded via `ed-smoke-session db prune --days <N>`.
