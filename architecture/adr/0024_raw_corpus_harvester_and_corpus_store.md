---
title: "ADR 0024: Raw Corpus Harvester Worker (`raw_corpus_harvester`) and Local `CorpusStore` Persistence"
tags: ["architecture", "adr", "ed-integration-smoke", "ed-smoke-harness", "corpus", "sqlite", "workers"]
created_at: "2026-12-14"
last_updated_at: "2026-12-14"
status: "accepted"
---

# ADR 0024: Raw Corpus Harvester Worker (`raw_corpus_harvester`) and Local `CorpusStore` Persistence

## Context

With the `src/ed_smoke_harness/` foundation ([ADR 0022](0022_declarative_smoke_harness_and_diagnostics_store.md)) and `WorkerReporter` Logfmt protocol ([ADR 0023](0023_structured_worker_reporter_logfmt_protocol.md)) verified on `main`, we need our first domain-agnostic raw data harvester worker targeting `ed-telemetry` (`v1.1.0`).

`ed-telemetry` persists every raw event across all five topics (`telemetry.journal`, `telemetry.status`, `telemetry.snapshot`, `telemetry.file_delta`, `telemetry.audit`) into `telemetry.db` on `michael-desktop` and exposes cursor-paginated access via `GET /api/v1/events/query?since_id=<N>&producer_version=<ver>&order=asc&limit=<L>`. However:

1. Data on `michael-desktop` is unavailable to `prd-mgr-01` when the game PC is powered off.
2. Upcoming `ed-state-client` development (Reducer Definition Pipeline, empirical cadence $\lambda$, inter-arrival times $\Delta t$, and `Status.json` ↔ Journal lead/lag profiling) and offline regression replay require a lossless, version-stamped local raw corpus on `prd-mgr-01`.
3. Per [RFC 0003](../rfcs/0003_declarative_test_session_runner_and_telemetry_diagnostics.md) Section 4.7, raw mirrored payloads must stay isolated in `.local/db/corpus_cache.db` rather than bloating `.local/db/diagnostics.db`.

## Decision

We will implement **`CorpusStore`** and **`raw_corpus_harvester`** inside `src/ed_smoke_harness/` following all existing harness and compliance invariants:

1. **Stdlib-Only `CorpusStore` Repository (`src/ed_smoke_harness/corpus_store.py`):**
   - Manages `.local/db/corpus_cache.db` using the same mandatory SQLite pragmas as `DiagnosticsStore` (`journal_mode=WAL`, `synchronous=NORMAL`, `foreign_keys=ON`, `busy_timeout=5000`, `PRAGMA user_version = 1`).
   - Stores raw events idempotently with composite `PRIMARY KEY (source_url, source_endpoint, source_id)` so restarts, overlapping polls, multi-endpoint harvesters, or multi-host harvests never produce duplicates:

     ```sql
     CREATE TABLE IF NOT EXISTS raw_telemetry_events (
         source_url TEXT NOT NULL,
         source_endpoint TEXT NOT NULL,
         source_id INTEGER NOT NULL,
         event_id TEXT NOT NULL,
         topic TEXT NOT NULL,
         event_name TEXT,
         timestamp TEXT NOT NULL,
         created_at TEXT NOT NULL,
         harvested_at TEXT NOT NULL,
         raw_hash TEXT,
         producer_version TEXT,
         payload_bytes INTEGER NOT NULL,
         payload_json TEXT NOT NULL,
         PRIMARY KEY (source_url, source_endpoint, source_id)
     );

     CREATE INDEX IF NOT EXISTS idx_corpus_endpoint ON raw_telemetry_events(source_endpoint);
     CREATE INDEX IF NOT EXISTS idx_corpus_topic ON raw_telemetry_events(topic);
     CREATE INDEX IF NOT EXISTS idx_corpus_event_name ON raw_telemetry_events(event_name);
     CREATE INDEX IF NOT EXISTS idx_corpus_producer_ver ON raw_telemetry_events(producer_version);
     CREATE INDEX IF NOT EXISTS idx_corpus_timestamp ON raw_telemetry_events(timestamp);
     ```

   - Stamps `source_endpoint = "/api/v1/events/query"` on every row harvested by `raw_corpus_harvester`, extracts `event_name` (from top-level JSON `"event"` key when present, else `NULL`), and records `payload_bytes` (`len(payload_json.encode("utf-8"))`) on ingest to enable instant frequency and bandwidth profiling without re-parsing JSON.
   - Exposes context-managed CRUD methods: `upsert_events()`, `get_last_source_id()`, `get_summary()`, and `prune_by_version()`.
2. **Headless Worker `raw_corpus_harvester` (`src/ed_smoke_harness/workers/raw_corpus_harvester.py`):**
   - Accepts `--base-url`, `--db-path` (`.local/db/diagnostics.db`), `--corpus-db-path` (`.local/db/corpus_cache.db`), `--telemetry-version`, `--poll-interval` (default `5.0s`), `--batch-limit` (default `500`), and `--max-batches` (`0` = run until `SIGTERM`/`SIGINT`).
   - Resumes monotonically from `max(CorpusStore.get_last_source_id(base_url, "/api/v1/events/query"), DiagnosticsStore.get_last_cursor(base_url, "raw_corpus_harvester"))` (default `0`).
   - Queries `GET <base_url>/api/v1/events/query?since_id=<cursor>&producer_version=<ver>&order=asc&limit=<batch_limit>`:
     - Drains backlogs immediately without sleeping while `len(batch) == batch_limit`.
     - Sleeps interruptibly for `--poll-interval` when caught up (`len(batch) < batch_limit`).
   - Logs operational metrics strictly via `WorkerReporter("raw_corpus_harvester")` (`started`, `synced`, `poll_error`, `signal_received`, `stopped`) and records per-topic counts, cursor progress, and HTTP/JSON errors in `DiagnosticsStore`.
   - Traps `SIGINT`/`SIGTERM`, commits cleanly, closes both stores, and exits `0` within `5.0s`.
3. **Canonical `{telemetry_version}` Propagation (`registry.py` & `cli.py`):**
   - Add `"telemetry_version"` to `ALLOWED_PLACEHOLDERS` in `src/ed_smoke_harness/registry.py`.
   - Populate `"telemetry_version"` in the supervisor interpolation context inside `src/ed_smoke_harness/cli.py` using `preflight.observed_version` (or `resolve_expected_telemetry_version(args.pyproject)` when `--skip-preflight` is active).
   - Pass `"--telemetry-version", "{telemetry_version}"` in `smoke_registry.toml` so workers (`test_worker`, `raw_corpus_harvester`, and all future workers) receive the canonical verified `ed-telemetry` version directly without redundant `/api/v1/health` HTTP probes.
4. **Registry & Compliance Integration:**
   - Register `raw_corpus_harvester` in `smoke_registry.toml` under `profiles = ["harvest", "default"]` with `--base-url "{base_url}"`, `--db-path "{db_dir}/diagnostics.db"`, `--corpus-db-path "{db_dir}/corpus_cache.db"`, and `--telemetry-version "{telemetry_version}"`.
   - Extend Layer 1 of `tests/test_worker_compliance.py` so any worker declaring `--corpus-db-path` must import `CorpusStore` from `ed_smoke_harness.corpus_store` (zero direct `sqlite3` imports).
   - Add `tests/test_corpus_store.py` and `tests/test_raw_corpus_harvester.py` (using a mock HTTP `/api/v1/events/query` server) verifying cursor resumption, `source_endpoint` and `producer_version` stamping, idempotent deduplication, pagination drain, error anomaly recording, and clean teardown.

## Consequences

### Positive

- **Zero-Loss Offline Corpus:** Every `producer_version=1.1.0` event from `michael-desktop` is mirrored once into `.local/db/corpus_cache.db` on `prd-mgr-01` for offline replay and `ed-state-client` analysis.
- **Zero Impact on `diagnostics.db`:** Heavy raw JSON payloads stay segregated in `corpus_cache.db`, keeping `diagnostics.db` fast and tiny.
- **Instant Analytical Queries:** Pre-extracted `event_name`, `topic`, `payload_bytes`, and `producer_version` columns allow sub-second SQL profiling of Elite Dangerous event distributions and payload sizes.

### Negative

- Disk usage under `.local/db/corpus_cache.db` grows proportionally with clean post-`v1.1.0` play sessions (mitigated by `CorpusStore.prune_by_version()` and absence of the `#117` replay storm).
