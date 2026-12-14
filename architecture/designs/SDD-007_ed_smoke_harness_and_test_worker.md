---
title: "SDD-007: `ed_smoke_harness` Architecture, `DiagnosticsStore` Specification, and `TestWorker` Reference Design"
tags: ["design", "sdd", "ed-integration-smoke", "ed-smoke-harness", "sqlite", "supervisor"]
created_at: "2026-12-14"
last_updated_at: "2026-12-14"
---

# SDD-007: `ed_smoke_harness` Architecture, `DiagnosticsStore` Specification, and `TestWorker` Reference Design

## 1. Overview & Scope

This Software Design Document specifies the concrete module layout, data contracts, SQLite schema, supervision state machine, and verification matrix for **`src/ed_smoke_harness/`** inside `ed-integration-smoke`, implementing [RFC 0003](../rfcs/0003_declarative_test_session_runner_and_telemetry_diagnostics.md) and [ADR 0022](../adr/0022_declarative_smoke_harness_and_diagnostics_store.md).

Out of scope for SDD-007:
- Domain-specific workers consuming `ed-event-client` or `ed-state-client` business logic (deferred to follow-on PRs once `TestWorker` validates the harness foundation).
- Remote SSH service management or remote upgrades on `michael-desktop`.

---

## 2. Package & Packaging Configuration

### 2.1 `pyproject.toml` Updates

- Bump `[tool.uv.sources.ed-telemetry].rev` from `"v1.0.7"` to `"v1.1.0"`.
- Configure `setuptools` `src/` discovery (`where = ["src"]`) and register CLI entrypoint:

```toml
[project.scripts]
ed-smoke-session = "ed_smoke_harness.cli:main"

[tool.setuptools.packages.find]
where = ["src"]
```

### 2.2 Module Map

| Module | Responsibility |
| :--- | :--- |
| `src/ed_smoke_harness/__init__.py` | Package marker and public version helper (`collect_ecosystem_versions`). |
| `src/ed_smoke_harness/preflight.py` | Read-only HTTP health probe + `pyproject.toml` expected version resolver. |
| `src/ed_smoke_harness/registry.py` | `smoke_registry.toml` parser, schema/namespace validator, and argv interpolator. |
| `src/ed_smoke_harness/store.py` | `DiagnosticsStore` stdlib-only SQLite WAL CRUD repository and migration engine. |
| `src/ed_smoke_harness/supervisor.py` | Async foreground subprocess manager, log router, and `SIGINT`/`SIGTERM` teardown. |
| `src/ed_smoke_harness/cli.py` | Argument parsing (`ed-smoke-session`), preflight execution, and supervisor bootstrap. |
| `src/ed_smoke_harness/workers/test_worker.py` | Business-logic-independent `TestWorker` exercising full lifecycle and `DiagnosticsStore` CRUD. |

---

## 3. Detailed Component Specifications

### 3.1 `preflight.py` — Read-Only HTTP Preflight Gate

#### Data Contracts

```python
@dataclass(frozen=True, slots=True)
class PreflightResult:
    ok: bool
    base_url: str
    expected_version: str
    observed_version: str | None
    db_ok: bool
    journal_dir_configured: bool
    errors: tuple[str, ...]
```

#### Functions

- `resolve_expected_telemetry_version(pyproject_path: Path) -> str`:
  - Parses `pyproject.toml` via stdlib `tomllib`.
  - Reads `[tool.uv.sources.ed-telemetry].rev` and strips leading `"v"` (e.g., `"v1.1.0"` → `"1.1.0"`).
- `run_preflight(base_url: str, expected_version: str, timeout_s: float = 3.0) -> PreflightResult`:
  - Sends `GET <base_url.rstrip("/")>/api/v1/health` using stdlib `urllib.request.urlopen` (zero extra runtime dependencies).
  - Validates:
    1. HTTP `200` and valid JSON body.
    2. `payload.get("status") == "ok"`.
    3. `payload.get("db", {}).get("ok") is True`.
    4. `payload.get("journal_dir", {}).get("configured") is True`.
    5. `payload.get("version") == expected_version`.
  - Returns `PreflightResult(ok=len(errors) == 0, ...)`. Never executes remote commands or modifies remote state.

---

### 3.2 `registry.py` — Declarative Worker Registry

#### `smoke_registry.toml` Schema

```toml
[defaults]
base_url = "http://michael-desktop:8080"
log_dir = ".local/logs"
db_dir = ".local/db"
strict_version = true

[[workers]]
name = "test_worker"
module = "ed_smoke_harness.workers.test_worker"
enabled = true
profiles = ["verify", "default"]
args = [
    "--base-url", "{base_url}",
    "--db-path", "{db_dir}/diagnostics.db",
]
restart_on_failure = true
```

#### Data Contracts & Validation Invariants

```python
ALLOWED_PLACEHOLDERS: frozenset[str] = frozenset({"base_url", "api_key", "log_dir", "db_dir"})
WORKER_MODULE_PREFIX = "ed_smoke_harness.workers."

@dataclass(frozen=True, slots=True)
class WorkerSpec:
    name: str
    module: str
    enabled: bool
    profiles: tuple[str, ...]
    args: tuple[str, ...]
    restart_on_failure: bool = False

@dataclass(frozen=True, slots=True)
class SmokeRegistry:
    base_url: str
    log_dir: str
    db_dir: str
    strict_version: bool
    workers: tuple[WorkerSpec, ...]
```

Validation rules enforced in `load_registry(path: Path) -> SmokeRegistry`:
1. Every `worker.name` must be unique and non-empty (`^[a-zA-Z0-9_-]+$`).
2. Every `worker.module` must start with `ed_smoke_harness.workers.` and have no path traversal or extra whitespace.
3. Every `{placeholder}` token inside `worker.args` must belong to `ALLOWED_PLACEHOLDERS`.
4. `select_workers(registry, profile: str, only: tuple[str, ...] = ()) -> tuple[WorkerSpec, ...]` filters enabled workers cleanly.
5. `build_worker_command(spec, context: dict[str, str]) -> list[str]` returns `[sys.executable, "-m", spec.module, *interpolated_args]`.

---

### 3.3 `store.py` — `DiagnosticsStore` CRUD Repository

#### Provenance Version Vector

```python
@dataclass(frozen=True, slots=True)
class EcosystemVersions:
    ed_telemetry: str
    ed_models: str | None = None
    ed_transport: str | None = None
    ed_client_core: str | None = None
    ed_event_client: str | None = None
    ed_state_client: str | None = None
    smoke_git_sha: str | None = None
```

Helper `collect_ecosystem_versions(ed_telemetry_version: str, repo_root: Path | None = None) -> EcosystemVersions` resolves installed client versions via `importlib.metadata.version(...)` (gracefully returning `None` if a package such as `ed-state-client` is not yet installed) and captures short git SHA + `-dirty` suffix when inside a git repo.

#### Connection & Migration Policy

- Creates parent directory (`.local/db/`) automatically on initialization.
- Every opened SQLite connection executes:
  - `PRAGMA journal_mode=WAL;`
  - `PRAGMA synchronous=NORMAL;`
  - `PRAGMA foreign_keys=ON;`
  - `PRAGMA busy_timeout=5000;`
- Checks `PRAGMA user_version`:
  - When `user_version < 1`: creates `audit_sessions`, `hydrated_event_counts`, `diagnostic_anomalies`, indexes, and sets `PRAGMA user_version = 1`.

#### SQLite DDL (`user_version = 1`)

```sql
CREATE TABLE IF NOT EXISTS audit_sessions (
    session_id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_uuid TEXT NOT NULL UNIQUE,
    worker_name TEXT NOT NULL,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    exit_status TEXT DEFAULT 'running',
    target_url TEXT NOT NULL,
    ed_telemetry_version TEXT NOT NULL,
    ed_models_version TEXT,
    ed_transport_version TEXT,
    ed_client_core_version TEXT,
    ed_event_client_version TEXT,
    ed_state_client_version TEXT,
    smoke_git_sha TEXT,
    last_cursor_id INTEGER
);

CREATE INDEX IF NOT EXISTS idx_sessions_telemetry_ver ON audit_sessions(ed_telemetry_version);

CREATE TABLE IF NOT EXISTS hydrated_event_counts (
    session_id INTEGER NOT NULL,
    event_type TEXT NOT NULL,
    topic TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (session_id, event_type, topic),
    FOREIGN KEY (session_id) REFERENCES audit_sessions(session_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS diagnostic_anomalies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL,
    observed_at TEXT NOT NULL,
    category TEXT NOT NULL,
    source_event_id TEXT,
    raw_hash TEXT,
    detail TEXT NOT NULL,
    raw_payload_json TEXT,
    FOREIGN KEY (session_id) REFERENCES audit_sessions(session_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_anomalies_session ON diagnostic_anomalies(session_id);
CREATE INDEX IF NOT EXISTS idx_anomalies_category ON diagnostic_anomalies(category);
```

#### CRUD Method Signatures

```python
class DiagnosticsStore:
    def __init__(self, db_path: Path | str) -> None: ...
    def __enter__(self) -> DiagnosticsStore: ...
    def __exit__(self, exc_type: object, exc: object, tb: object) -> None: ...
    def close(self) -> None: ...

    # Create
    def open_session(
        self,
        session_uuid: str,
        worker_name: str,
        target_url: str,
        versions: EcosystemVersions,
    ) -> int: ...

    def record_event_count(
        self,
        session_id: int,
        event_type: str,
        topic: str,
        delta: int = 1,
    ) -> None: ...

    def record_anomaly(
        self,
        session_id: int,
        category: str,
        detail: str,
        raw_payload_json: str | None = None,
        raw_hash: str | None = None,
        source_event_id: str | None = None,
    ) -> int: ...

    # Read
    def get_last_cursor(self, target_url: str, worker_name: str) -> int | None: ...
    def query_anomalies(
        self,
        session_id: int | None = None,
        category: str | None = None,
        ed_telemetry_version: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]: ...

    # Update
    def close_session(
        self,
        session_id: int,
        exit_status: str = "clean",
        last_cursor_id: int | None = None,
    ) -> None: ...

    # Delete
    def prune_sessions(
        self,
        older_than_days: int | None = None,
        ed_telemetry_version: str | None = None,
    ) -> int: ...
```

---

### 3.4 `supervisor.py` — Foreground Process Supervisor

#### Lifecycle Flow

1. Ensures `log_dir` (`.local/logs/`) and `db_dir` (`.local/db/`) exist.
2. For each selected `WorkerSpec`:
   - Opens `.local/logs/<name>_<YYYYMMDD_HHMMSS>.log` in line-buffered append mode.
   - Spawns `asyncio.create_subprocess_exec(*cmd, stdin=asyncio.subprocess.DEVNULL, stdout=PIPE, stderr=STDOUT)`.
   - Streams each decoded line both to the worker's log file and (when `mirror_logs=True`) prefixed as `[<name>] <line>` to the foreground terminal.
3. Restart Policy:
   - If a worker exits unexpectedly before shutdown and `restart_on_failure=True`, restarts with bounded exponential backoff (`1s`, `2s`, `4s`, capped at `max_restarts=3`).
4. Graceful Shutdown (`SIGINT` / `SIGTERM`):
   - Sets shared `shutdown_event`.
   - Sends `SIGTERM` to all live child processes.
   - Awaits exit with `grace_timeout_s = 5.0`; escalates any remaining process to `SIGKILL`.
   - Returns a tuple of `WorkerRunSummary(name, exit_code, restarts, duration_s, log_path)` for final summary rendering.

---

### 3.5 `workers/test_worker.py` — Business-Logic-Independent `TestWorker`

#### CLI Interface

```text
python -m ed_smoke_harness.workers.test_worker \
    --base-url http://michael-desktop:8080 \
    --db-path .local/db/diagnostics.db \
    [--telemetry-version 1.1.0] \
    [--interval 1.0] \
    [--max-ticks 0] \
    [--emit-test-anomaly]
```

#### Behavior

1. Registers `SIGINT` and `SIGTERM` handlers setting a local `stop_event`.
2. Collects `EcosystemVersions` (reading `ed_telemetry` from `--telemetry-version` or `GET <base_url>/api/v1/health` if omitted) and opens a session via `with DiagnosticsStore(args.db_path) as store:`.
3. Emits a startup line with `session_id` and `session_uuid`.
4. Loops until `stop_event` is set (or `ticks >= --max-ticks` when `--max-ticks > 0`):
   - Increments `TestHeartbeat` count (`topic="harness.synthetic"`).
   - On tick 1 (if `--emit-test-anomaly` is set), records a synthetic anomaly (`category="synthetic_test"`) with SHA-256 `raw_hash` and reads it back via `store.query_anomalies(session_id=sid)`.
   - Logs a plain line-oriented heartbeat and sleeps interruptibly for `--interval` seconds.
5. On teardown, calls `store.close_session(sid, exit_status="clean", last_cursor_id=ticks)`, logs shutdown confirmation, and exits `0`.

---

### 3.6 `cli.py` — `ed-smoke-session` Entrypoint

```text
uv run ed-smoke-session \
    [--registry smoke_registry.toml] \
    [--base-url http://michael-desktop:8080] \
    [--profile default] \
    [--only test_worker] \
    [--skip-preflight] \
    [--no-mirror]
```

1. Loads and validates `smoke_registry.toml`.
2. Resolves `expected_version` from `pyproject.toml` and executes `run_preflight()` (unless `--skip-preflight` is explicitly passed for offline testing).
3. On preflight failure, prints a structured failure summary and exits `1` without spawning any workers.
4. On preflight pass, prints active host/version banner and runs `Supervisor.run(...)`, exiting `0` on clean `Ctrl+C` teardown.

---

## 4. Verification & Automated Compliance Test Matrix

| Test Suite | Coverage |
| :--- | :--- |
| `tests/test_session_runner.py` | Preflight pass/unreachable/unhealthy/version-mismatch (mocked HTTP server); `pyproject.toml` version extraction; `smoke_registry.toml` loading, profile filtering, and invalid placeholder/module rejection; `Supervisor` spawning `TestWorker`, capturing logs, and clean `SIGTERM` teardown within `< 5s`. |
| `tests/test_diagnostics_store.py` | `DiagnosticsStore` WAL/FK/busy_timeout/`user_version` pragmas; full CRUD round-trip (`open_session`, `record_event_count`, `record_anomaly`, `query_anomalies`, `get_last_cursor`, `close_session`, `prune_sessions` by version and age); cascade deletes; concurrent writer safety. |
| `tests/test_worker_compliance.py` | **Layer 1 (AST):** Every module in `src/ed_smoke_harness/workers/` bans `sqlite3`, `input()`, `textual`, `curses`, `rich.live`, and imports `DiagnosticsStore` when accepting `--db-path`. **Layer 2 (Registry):** Every `smoke_registry.toml` worker resolves inside `ed_smoke_harness.workers.*`, is importable, and uses only allowed placeholders. **Layer 3 (Contract):** Every registered worker exits `0` on `python -m <module> --help` with `stdin=DEVNULL`. |
