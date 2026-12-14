---
title: "ADR 0022: Declarative Smoke Harness (`src/ed_smoke_harness/`), Read-Only Preflight Gate, and DiagnosticsStore"
tags: ["architecture", "adr", "ed-integration-smoke", "ed-smoke-harness", "sqlite", "testing"]
created_at: "2026-12-14"
last_updated_at: "2026-12-14"
status: "accepted"
---

# ADR 0022: Declarative Smoke Harness (`src/ed_smoke_harness/`), Read-Only Preflight Gate, and DiagnosticsStore

## Context

Following [RFC 0003](../rfcs/0003_declarative_test_session_runner_and_telemetry_diagnostics.md), live LAN dogfooding of `ed-event-client` against `ed-telemetry` on `michael-desktop` demonstrated high diagnostic value (uncovering `ed-telemetry` `#117` and motivating `v1.1.0` SQLite `producer_version` provenance), while exposing four operational gaps in ad-hoc script execution:

1. No automated preflight verification that the target host (`michael-desktop:8080`) is reachable, healthy (`db.ok`, `journal_dir.configured`), and running the expected `ed-telemetry` version.
2. No declarative registry or lifecycle supervisor for launching and cleanly tearing down headless diagnostic workers alongside gameplay.
3. No standardized, concurrency-safe persistence layer or ecosystem provenance schema for client-side diagnostic records.
4. Placing a multi-module harness engine inside loose `scripts/` files would introduce brittle `sys.path` splits between CLI execution and `pytest`.

## Decision

We will implement **`ed_smoke_harness`** as a first-class installable package under `src/ed_smoke_harness/` inside `ed-integration-smoke` with the following architectural invariants:

1. **Package Topology (`src/ed_smoke_harness/`):**
   - Core engine modules live in `src/ed_smoke_harness/` (`cli.py`, `preflight.py`, `registry.py`, `supervisor.py`, `store.py`) and expose `[project.scripts] ed-smoke-session = "ed_smoke_harness.cli:main"` in `pyproject.toml`.
   - Supervised headless workers live exclusively under `src/ed_smoke_harness/workers/` and are invoked via `sys.executable -m ed_smoke_harness.workers.<module>`.
   - Standalone interactive CLI viewers (`scripts/tail_events.py`), offline batch scripts (`scripts/map_*.py`), and full-screen TUI/GUI apps (`apps/*`) remain outside `src/ed_smoke_harness/workers/` and are never multiplexed by the supervisor.
2. **Strictly Read-Only HTTP Preflight Gate:**
   - Before spawning any workers, `ed-smoke-session` queries `GET <base_url>/api/v1/health` (default `http://michael-desktop:8080`, LAN IP `http://192.168.1.214:8080`).
   - Verifies HTTP `200`, `status == "ok"`, `db.ok == True`, `journal_dir.configured == True`, and exact version parity against the `ed-telemetry` version pinned in `pyproject.toml` (`[tool.uv.sources.ed-telemetry].rev`).
   - Fails fast with a non-zero exit code and diagnostic report on any mismatch; remote SSH execution or service overrides on the target host are explicitly rejected.
3. **Foreground Process Supervision & Declarative Registry (`smoke_registry.toml`):**
   - Workers are declared in `smoke_registry.toml` using `module = "ed_smoke_harness.workers.<name>"` and parameterized `args` (template variables `{base_url}`, `{api_key}`, `{log_dir}`, `{db_dir}`).
   - `supervisor.py` launches workers with `stdin=DEVNULL`, logs line-oriented output to `.local/logs/`, and propagates `SIGTERM` on `Ctrl+C` (`SIGINT`/`SIGTERM`) with a `5.0s` graceful flush window before `SIGKILL`.
4. **Stdlib-Only `DiagnosticsStore` CRUD Repository (`.local/db/diagnostics.db`):**
   - All worker persistence goes through `ed_smoke_harness.store.DiagnosticsStore` (zero ORM dependencies; stdlib `sqlite3` only).
   - Enforces `PRAGMA journal_mode=WAL`, `PRAGMA synchronous=NORMAL`, `PRAGMA foreign_keys=ON`, `PRAGMA busy_timeout=5000`, and `PRAGMA user_version` forward migrations.
   - Stamps every `audit_sessions` row with `session_uuid`, `worker_name`, UTC ISO-8601 timestamps, `target_url`, `smoke_git_sha`, and the complete `ed-*` version vector (`ed_telemetry`, `ed_models`, `ed_transport`, `ed_client_core`, `ed_event_client`, `ed_state_client`).
   - Stores raw JSON payloads and SHA-256 `raw_hash` exclusively on `diagnostic_anomalies`.
5. **Business-Logic-Independent Proof (`TestWorker`) & 3-Layer Compliance Gate:**
   - The initial implementation ships a single domain-independent worker (`ed_smoke_harness.workers.test_worker`) to validate preflight, supervision, `DiagnosticsStore` CRUD, and signal teardown end-to-end before any `ed-*` domain workers are added.
   - `tests/test_worker_compliance.py` enforces Layer 1 (AST ban on direct `sqlite3`, `input()`, and TTY frameworks in `workers/`), Layer 2 (`smoke_registry.toml` module namespace and template legality), and Layer 3 (`DiagnosticsStore` pragmas and `python -m <worker> --help` non-blocking contract).
6. **Operator CLI Surface (`ed-smoke-session`):**
   - Registered in `pyproject.toml` under `[project.scripts]` as `ed-smoke-session = "ed_smoke_harness.cli:main"` (also runnable via `uv run python -m ed_smoke_harness`).
   - Exposes four subcommands delegating directly to `preflight.py`, `registry.py`, `supervisor.py`, and `store.py`:
     - `start [--registry PATH] [--base-url URL] [--profile NAME] [--only NAME ...] [--skip-preflight] [--no-mirror]`: Runs read-only preflight, then supervises enabled workers in the foreground until `Ctrl+C`.
     - `check [--registry PATH] [--base-url URL] [--json]`: Runs the read-only HTTP health and version parity check only (exits `0` on pass, `1` on fail) without spawning workers.
     - `list [--registry PATH] [--profile NAME]`: Validates `smoke_registry.toml` and prints registered workers, modules, profiles, and enabled state.
     - `db {status,anomalies,prune} [--db-path .local/db/diagnostics.db]`: Inspects session/anomaly counts, queries recorded anomalies (`--category`, `--version`, `--limit`), or prunes sessions (`--days`, `--version`, `--force`) via `DiagnosticsStore`.

### Example CLI Invocations

```bash
# 1. Verify target host health & version parity before launching Elite Dangerous
uv run ed-smoke-session check --base-url http://michael-desktop:8080

# 2. List all validated workers registered in smoke_registry.toml
uv run ed-smoke-session list

# 3. Run preflight gate and supervise all enabled default-profile workers (Ctrl+C to stop cleanly)
uv run ed-smoke-session start --base-url http://michael-desktop:8080

# 4. Run a single named worker quietly (logs to .local/logs/ only) or offline for local harness testing
uv run ed-smoke-session start --only test_worker --no-mirror
uv run ed-smoke-session start --only test_worker --skip-preflight

# 5. Inspect diagnostics DB status, anomalies, or prune old sessions
uv run ed-smoke-session db status
uv run ed-smoke-session db anomalies --limit 20
uv run ed-smoke-session db prune --days 14 --force
```

## Consequences

### Positive

- **Zero `sys.path` Fragility:** Clean PEP 8 absolute imports across workers, CLI, and `pytest`, with native `mypy` and `ruff` support.
- **Zero Orphan Processes & Zero Remote Side Effects:** Read-only preflight + foreground supervision guarantees deterministic startup and teardown.
- **Reusable Foundation:** Future `ed-event-client` and `ed-state-client` diagnostic workers simply drop into `src/ed_smoke_harness/workers/`, use `DiagnosticsStore`, and register in `smoke_registry.toml` without modifying the harness engine.

### Negative

- Operators must manually start or upgrade `ed-telemetry` on `michael-desktop` when the read-only preflight gate reports an unreachable or outdated daemon.
- Adds `src/ed_smoke_harness/` package configuration to `ed-integration-smoke/pyproject.toml`.
