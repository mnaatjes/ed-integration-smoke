---
title: "RFC 0006: Staging & Snapshot Acquisition Controller (`ed-data-sync`) and Provenance Manifest"
tags: ["rfc", "architecture", "ed-data-sync", "ed-state-client", "staging", "manifest", "data-engineering"]
created_at: "2026-12-15"
last_updated_at: "2026-12-15"
---

# RFC 0006: Staging & Snapshot Acquisition Controller (`ed-data-sync`) and Provenance Manifest

## 1. Executive Summary & Problem Context

In [RFC 0005](0005_canonical_deterministic_derivation_pipeline_blueprint.md) and [RFC 0004](0004_ed_state_client_deterministic_derivation_architecture.md), derivation pipelines (such as `ed-corpus-miner`) need access to real *Elite Dangerous* telemetry harvested by `ed-integration-smoke` (`ed-smoke-harness`).

Allowing derivation pipelines to pull directly from live external databases creates three problems:

1. **Moving Targets (Non-Reproducibility):** Live SQLite databases mutate every time the game is played. Two runs 10 minutes apart yield different statistics, making historical bug bisection impossible.
2. **Scattered Acquisition Logic:** Derivation pipelines should perform pure analysis, not know how to safely back up external SQLite databases, resolve host paths, or enforce version hygiene.
3. **Accidental Git Leaks:** Ad-hoc copying of `.db` files into a workspace risks accidentally committing hundreds of megabytes of binary data to Git.

This RFC defines **`ed-data-sync`** (`tools/ed-data-sync/`): a dedicated, dev-only **Staging & Snapshot Acquisition Controller** that pulls registered external data sources into immutable, checksummed local snapshots indexed by `.local/data/manifest.json`. Derivation pipelines **never** pull external data directly; they consume only registered snapshots staged by `ed-data-sync`.

---

## 2. Scope & Clear Responsibility Boundaries

### 2.1 Why `ed-models` Stays in `pyproject.toml` (Not `sources.toml`)

`ed-data-sync` manages **out-of-band external data files** (SQLite telemetry databases), **not** Python library dependencies:

- **`pyproject.toml` + `uv.lock`** remains the sole source of truth for **`ed-models`** (because `ed-models` is a runtime Python package imported directly by `src/ed_state_client/`, type-checked by `mypy`, and packaged in wheels).
- **`tools/ed-data-sync/sources.toml`** is the declarative registry for **external empirical data sources** staged into `.local/data/snapshots/`.

### 2.2 Explicitly Excluded Sources

- **Raw Frontier Journal Files (`Journal.*.log`) on the game host are NOT ingested.** `ed-telemetry` already transmits all journal and companion snapshot data to `ed-integration-smoke`, where `ed-smoke-harness` (`raw_corpus_harvester` and `event_client_harvester`) persists it cleanly with `producer_version` and `source_endpoint` provenance.

---

## 3. Declarative Source Registry (`tools/ed-data-sync/sources.toml`)

All external data sources and their acquisition methods are declared in a single checked-in TOML file (parsed via Python 3.13 stdlib `tomllib`, matching `pyproject.toml` and `smoke_registry.toml`):

```toml
[staging]
data_root = ".local/data"
manifest_path = ".local/data/manifest.json"
default_retention_count = 5

[sources.corpus_cache]
description = "Raw /api/v1/events/query payloads harvested by ed-smoke-harness"
adapter = "sqlite_backup"
default_origin = "../ed-integration-smoke/.local/db/corpus_cache.db"
origin_env_var = "ED_CORPUS_CACHE_DB"
required_tables = ["raw_corpus_events"]
min_producer_version = "1.1.0"
enabled = true

[sources.diagnostics]
description = "Hydrated observations and fallback anomalies from ed-smoke-harness"
adapter = "sqlite_backup"
default_origin = "../ed-integration-smoke/.local/db/diagnostics.db"
origin_env_var = "ED_DIAGNOSTICS_DB"
required_tables = ["sessions", "hydrated_observations"]
min_producer_version = "1.1.0"
enabled = false
```

---

## 4. Staging Directory Topology & Manifest Schema

Snapshots are stored **per source in their native format** (never merged into a single mega-database) under `.local/data/snapshots/<source>/` and indexed centrally by `.local/data/manifest.json`:

```text
.local/
└── data/                                    # Gitignored! Verified by ed-data-sync before every pull
    ├── manifest.json                        # Central provenance registry of all local snapshots
    ├── snapshots/
    │   ├── corpus_cache/
    │   │   ├── 2026-12-14T220000Z_v1.1.0_a1b2c3d4.db   # Immutable (chmod 444)
    │   │   └── 2026-12-15T013000Z_v1.1.0_e5f6a7b8.db   # Active / latest
    │   └── diagnostics/
    │       └── 2026-12-15T013000Z_v1.1.0_99aa11bb.db
    └── cache/                               # Disposable per-pipeline scratch caches (if needed)
```

### 4.1 Common Snapshot Metadata Parameters (`manifest.json` Contract)

Every snapshot pulled and stored by `ed-data-sync` — regardless of source or adapter — **must** record the following canonical metadata parameters in `.local/data/manifest.json`:

| Field | Type | Required | Propagated Downstream? | Purpose |
| :--- | :--- | :---: | :---: | :--- |
| `snapshot_id` | `str` | Yes | **Yes** | Unique immutable identifier (`<source>_<YYYYMMDDTHHMMSSZ>_<sha8>`). |
| `source` | `str` | Yes | **Yes** | Registered source name from `sources.toml` (e.g., `corpus_cache`). |
| `adapter` | `str` | Yes | **Yes** | Acquisition adapter used (e.g., `sqlite_backup`). |
| `sha256` | `str` | Yes | **Yes** | Full SHA-256 content digest of the immutable snapshot file. |
| `row_count` | `int` | Yes | **Yes** | Total number of records captured in the snapshot. |
| `producer_versions` | `list[str]` | Yes | **Yes** | Sorted unique upstream producer versions observed (e.g., `["1.1.0"]`). |
| `min_timestamp_utc` | `str \| null` | Yes | **Yes** | Earliest event timestamp in the snapshot (ISO 8601 UTC) for time-window provenance. |
| `max_timestamp_utc` | `str \| null` | Yes | **Yes** | Latest event timestamp in the snapshot (ISO 8601 UTC) for time-window provenance. |
| `size_bytes` | `int` | Yes | No (local) | File size on disk for local storage monitoring and pruning. |
| `origin_path` | `str` | Yes | No (local) | Local host path the snapshot was pulled from (excluded downstream to prevent host-path leakage in Git). |
| `relative_path` | `str` | Yes | No (local) | Relative path under `.local/data/` (e.g., `snapshots/corpus_cache/...`). |
| `pulled_at_utc` | `str` | Yes | No (local) | Wall-clock time of the local pull (excluded downstream to preserve byte-for-byte determinism). |

Example `.local/data/manifest.json`:

```json
{
  "manifest_version": "1.0",
  "active": {
    "corpus_cache": "corpus_cache_20261215T013000Z_e5f6a7b8"
  },
  "snapshots": [
    {
      "snapshot_id": "corpus_cache_20261215T013000Z_e5f6a7b8",
      "source": "corpus_cache",
      "adapter": "sqlite_backup",
      "origin_path": "/home/michael/src/github.com/mnaatjes/ed-integration-smoke/.local/db/corpus_cache.db",
      "relative_path": "snapshots/corpus_cache/2026-12-15T013000Z_v1.1.0_e5f6a7b8.db",
      "pulled_at_utc": "2026-12-15T01:30:00Z",
      "sha256": "e5f6a7b8...",
      "size_bytes": 4194304,
      "row_count": 14820,
      "producer_versions": ["1.1.0"],
      "min_timestamp_utc": "2026-12-14T01:56:21Z",
      "max_timestamp_utc": "2026-12-15T01:28:04Z"
    }
  ]
}
```

---

## 5. Formal CLI Commandset (`ed-data-sync`)

Registered via `tools/ed-data-sync/pyproject.toml` (`[project.scripts]` -> `ed-data-sync`), never shipped in the `ed-state-client` wheel:

| Command | Behavior |
| :--- | :--- |
| `uv run ed-data-sync pull [--source <name> \| --all]` | Runs safety gates, performs atomic SQLite online backup into a temp file, validates required tables & `min_producer_version`, computes `sha256`, sets `chmod 444`, moves into `snapshots/<source>/`, and updates `manifest.json` atomically. |
| `uv run ed-data-sync list [--source <name>]` | Displays all registered local snapshots with ID, pull timestamp, `producer_version`, row count, size, and active status. |
| `uv run ed-data-sync select <snapshot_id>` | Pins an older (or newer) snapshot as the active snapshot for its source so derivation pipelines can reproduce or bisect historical runs. |
| `uv run ed-data-sync verify` | Recomputes `sha256` checksums for all snapshots listed in `manifest.json`, checks `chmod 444` immutability, and confirms `.local/` is gitignored. |
| `uv run ed-data-sync prune [--keep N]` | Removes oldest superseded local snapshots beyond the retention window (never deletes the currently active snapshot) and updates `manifest.json`. |

---

## 6. Rules & Architectural Invariants

Every staging/acquisition controller implementing this pattern **must** enforce all eight invariants:

1. **Mandatory `.gitignore` Gate (Zero Remote Leaks):** Before writing a single byte, `ed-data-sync` executes `git check-ignore -q .local/data` (when inside a Git repo) and **fails fast** if `.local/data` is not ignored. Binary snapshots and `manifest.json` must never be committed to Git.
2. **Online Backup API Only (Never `cp` Live SQLite):** SQLite sources must be acquired via Python's `sqlite3.Connection.backup()` from a read-only source connection (`file:<origin>?mode=ro`), preventing WAL corruption or mid-write torn reads while `ed-smoke-harness` is running.
3. **Immutable Snapshots (`chmod 444` + Atomic Rename):** Every pulled snapshot is written to a `.tmp` file, hashed, marked read-only (`0o444`), and atomically renamed into `snapshots/<source>/`. Once registered, a snapshot is never modified.
4. **Content-Addressable Provenance (`sha256`):** Every snapshot carries a `sha256` digest in `manifest.json`. Downstream pipelines (`ed-corpus-miner`) verify this `sha256` in Stage 1 and stamp `snapshot_id` + `sha256` into their committed Tier-2 JSON envelope (`input_fingerprints`).
5. **Per-Source Isolation (No Schema Merging):** Each external source is stored in its own `snapshots/<source>/` folder in its native schema. `ed-data-sync` performs zero business-logic transformation.
6. **Zero Cross-Repo Writes:** `ed-data-sync` only reads external origins and writes strictly inside its own repository's `.local/data/`.
7. **Provenance Hygiene Gate:** On pull, `ed-data-sync` verifies that required tables exist and records observed `producer_versions` (warning or failing if no rows satisfy `min_producer_version`).
8. **CI Independence:** CI never runs `ed-data-sync pull` and never requires `.local/data/` to exist. CI validates committed Tier-2 artifacts offline via each derivation pipeline's `check` command.

---

## 7. Handoff Contract to Derivation Pipelines

```mermaid
flowchart LR
    EXT["External Source\n(ed-integration-smoke/.local/db/corpus_cache.db)"] -->|"1. SQLite Online Backup (Read-Only)"| SYNC["tools/ed-data-sync/\n(uv run ed-data-sync pull)"]
    SYNC -->|"2. Atomic Immutable Snapshot + sha256"| STG[".local/data/\nmanifest.json + snapshots/corpus_cache/*.db"]
    STG -->|"3. Registered Snapshot Lookup (Read-Only)"| MINE["tools/ed-corpus-miner/\n(uv run ed-corpus-mine build)"]
    MINE -->|"4. Stamps snapshot_id + sha256"| ART["architecture/reference/data/ed_corpus_miner/\nempirical_profile.json (Committed)"]
```

---

## 8. Related Documents

- [RFC 0005: Canonical Deterministic Derivation Pipeline Architecture (Ur-Blueprint)](0005_canonical_deterministic_derivation_pipeline_blueprint.md)
- [RFC 0004: `ed-state-client` Multi-Pipeline Deterministic Derivation Ecosystem](0004_ed_state_client_deterministic_derivation_architecture.md)
- [RFC 0003: Declarative Test-Session Harness (`ed_smoke_harness`)](0003_declarative_test_session_runner_and_telemetry_diagnostics.md)
- [Note 0015: Build-Time Derivation Pipelines](../notes/0015_build_time_derivation_pipelines_invariants.md)
