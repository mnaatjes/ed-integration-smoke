---
title: "RFC 0003: Declarative Test-Session Harness (`ed_smoke_harness`), Remote Telemetry Preflight, and Diagnostics Persistence"
tags: ["rfc", "architecture", "ed-integration-smoke", "ed-telemetry", "ed-smoke-harness", "observability", "dx"]
created_at: "2026-12-14"
last_updated_at: "2026-12-14"
---

# RFC 0003: Declarative Test-Session Harness (`ed_smoke_harness`), Remote Telemetry Preflight, and Diagnostics Persistence

## 1. Executive Summary & Problem Context

Live LAN dogfooding of `ed-event-client` (`v0.1.1`) against `ed-telemetry` on `michael-desktop` immediately uncovered a major server-side defect (`ed-telemetry` Issue `#117` / ADR 0045: $O(N^2)$ journal self-rollover storm that inflated `telemetry.db` to 1.71 GB) and directly motivated SQLite producer provenance (`ed-telemetry` `v1.1.0` / ADR 0046).

However, running ad-hoc diagnostic scripts manually during Elite Dangerous play sessions introduces recurring operational friction:

1. **Version Drift:** Forgetting to verify whether the target game host (`michael-desktop`) is running the latest released `ed-telemetry` version before starting a test session.
2. **Silent Daemon Downtime:** Forgetting to confirm that `ed-telemetry.service` is running, healthy (`db.ok == true`), and bound to a valid `journal_dir`.
3. **Forgotten Diagnostic Consumers:** Forgetting to start complementary headless diagnostic workers alongside gameplay, causing missed observation windows.
4. **Orphan Process Risk:** Manually launching multiple background scripts across terminals risks orphaned processes, duplicate writers, and scattered logs.

Because this system encompasses a read-only HTTP preflight engine, a declarative TOML registry validator, an async foreground process supervisor, a shared SQLite CRUD store, and a 3-layer AST compliance suite, it belongs in a proper installable Python package under **`src/ed_smoke_harness/`** inside `ed-integration-smoke` rather than loose `scripts/` files.

This RFC proposes **`src/ed_smoke_harness/`**, a checked-in **Worker Registry** (`smoke_registry.toml`), and a single business-logic-independent reference worker — **`TestWorker`** (`ed_smoke_harness.workers.test_worker`) — to prove the entire harness architecture end-to-end before introducing any `ed-*` domain-specific workers.

---

## 2. Architectural Principles & Boundaries

1. **Core `ed-*` Libraries Stay Pure:** `ed-transport`, `ed-client-core`, `ed-event-client`, and future `ed-state-client` must remain storage-free, daemon-free reusable libraries. All cross-package orchestration and diagnostics live in `ed-integration-smoke`'s `src/ed_smoke_harness/`.
2. **Single Source of Raw Truth:** `ed-telemetry`'s WAL-mode SQLite database (`telemetry.db`, stamped with `producer_version`) remains the authoritative raw flight recorder on the game host. Consumer diagnostics tools record **processing outcomes and anomalies**, not blind full-payload duplicates.
3. **Strictly Read-Only Fail-Fast Preflight:** The harness never executes remote commands, mutates, or overrides `ed-telemetry` on the target host. Instead, it performs a read-only HTTP preflight check against the supplied target host (defaulting to `michael-desktop` on port `8080` / LAN IP `192.168.1.214:8080`) via `GET /api/v1/health` and fails fast with a non-zero exit code if the host is unreachable, unhealthy, or running a mismatched version.
4. **Foreground Process Supervision:** Registered workers run as managed child processes of a single foreground CLI (`uv run ed-smoke-session`, following the `foreman` / `docker compose up` pattern). A single `Ctrl+C` (`SIGINT`/`SIGTERM`) cleanly terminates all children, flushes SQLite connections, and prints a session summary—eliminating orphaned background daemons.
5. **Clean `src/` Packaging Over Loose `scripts/`:** All shared harness engine code, `DiagnosticsStore`, and supervised workers live in `src/ed_smoke_harness/` with clean PEP 8 absolute imports (`from ed_smoke_harness.store import DiagnosticsStore`), native `mypy`/`ruff`/`pytest` support, and zero `sys.path` hacks.

---

## 3. Proposed System Architecture

```mermaid
flowchart TD
    Dev["Operator on prd-mgr-01"] --> CLI["uv run ed-smoke-session\n(ed_smoke_harness.cli)"]
    Reg["smoke_registry.toml"] --> CLI

    subgraph Preflight ["Phase 1: Read-Only HTTP Preflight Gate (preflight.py)"]
        CLI --> Health["GET /api/v1/health"]
        Health --> VerCheck{"version == expected\n& db.ok & journal_dir"}
        VerCheck -- "Fail / Outdated" --> Halt["Fail-Fast (Exit Non-Zero + Diagnostic Report)"]
        VerCheck -- "Pass" --> Supervise["Phase 2: Foreground Supervisor (supervisor.py)"]
    end

    subgraph LocalProcs ["Managed Headless Workers (ed_smoke_harness.workers.*)"]
        Supervise --> TestW["python -m ed_smoke_harness.workers.test_worker\n(Business-Logic-Independent TestWorker)"]
    end

    Dev -. "Separate Terminal (After Preflight Passes)" .-> Interactive["Interactive CLI / UI\n(scripts/tail_events.py, apps/*)"]
    TestW --> Store["DiagnosticsStore\n(ed_smoke_harness.store)"]
    Store --> DiagDB[(".local/db/diagnostics.db")]
    Supervise -- "SIGINT / SIGTERM" --> Teardown["Graceful Child Shutdown + Summary Report"]
```

---

## 4. Component Design

### 4.1 Read-Only Remote Preflight Gate (`ed_smoke_harness.preflight`)

Before spawning any registered workers, `ed-smoke-session` executes deterministic, read-only HTTP checks against `--base-url` (default: `http://michael-desktop:8080`, LAN IP `http://192.168.1.214:8080`):

1. **Reachability & Health:** Calls `GET <base_url>/api/v1/health` with a short timeout (`3.0s`). Verifies:
   - HTTP `200 OK`
   - `status == "ok"`
   - `db.ok == True`
   - `journal_dir.configured == True`
2. **Version Parity Check:** Compares `health["version"]` strictly against the expected `ed-telemetry` version pinned in `ed-integration-smoke/pyproject.toml` (`[tool.uv.sources.ed-telemetry].rev`).
3. **Fail-Fast Diagnostics:** On any connectivity, health, or version mismatch failure, the runner halts immediately (non-zero exit code) and prints a clear diagnostic summary showing target host, expected version, observed version, and failing health fields—without attempting any remote command execution or service overrides on the target host.

### 4.2 Directory Topology & Process Organization

`ed-integration-smoke` adopts a standard `src/` package layout for the harness engine and headless workers, cleanly separated from ad-hoc CLI scripts and interactive UIs:

```text
ed-integration-smoke/
├── pyproject.toml                       # Exposes [project.scripts] ed-smoke-session = "ed_smoke_harness.cli:main"
├── smoke_registry.toml                  # Declarative manifest of supervised headless workers
├── src/
│   └── ed_smoke_harness/                # Installable, typed, import-clean harness package
│       ├── __init__.py
│       ├── cli.py                       # Foreground `ed-smoke-session` entrypoint
│       ├── preflight.py                 # Read-only HTTP health + version parity gate
│       ├── registry.py                  # smoke_registry.toml loader + module legality validator
│       ├── supervisor.py                # Async foreground process supervisor + signal teardown
│       ├── store.py                     # DiagnosticsStore (stdlib-only SQLite WAL CRUD repository)
│       └── workers/                     # Headless supervised workers (EXCLUSIVE namespace for smoke_registry.toml)
│           ├── __init__.py
│           └── test_worker.py           # Business-logic-independent TestWorker verifying full harness lifecycle
├── scripts/                             # Standalone interactive viewers (tail_events.py) & offline one-shot mappers
├── apps/                                # Interactive TUI/GUI prototypes (Textual/Rich Live; always own terminal)
├── tests/                               # Clean absolute imports (`from ed_smoke_harness...`)
└── .local/                              # Gitignored runtime artifacts (db/, logs/, handoff notes)
```

| Location | Execution Class | Terminal / TTY Ownership | Legal in `smoke_registry.toml`? |
| :--- | :--- | :--- | :--- |
| `src/ed_smoke_harness/workers/` | Long-running headless diagnostic/recording workers (`python -m ed_smoke_harness.workers.<name>`) | None (`stdin=DEVNULL`, piped logs) | **Yes (Exclusive)** |
| `scripts/` | Standalone interactive CLI viewers (`tail_events.py`) & offline one-shot scripts (`map_*.py`) | Owns operator terminal or runs ad-hoc | **No** |
| `apps/` | Full interactive TUI / GUI prototypes (e.g., Textual dashboards, Rich Live views) | Owns full-screen alt-buffer TTY | **No** |

### 4.3 Registration Legality Rules (`smoke_registry.toml`)

A worker is **legal** to register and run under `smoke_registry.toml` **if and only if** it satisfies all five headless worker invariants:

1. **Strict Module Namespace Boundary:** Every registered worker must be declared by Python module path under `ed_smoke_harness.workers.<module>` (invoked via `uv run python -m ed_smoke_harness.workers.<module>`). `ed_smoke_harness.registry` and `tests/test_worker_compliance.py` reject any entry outside `ed_smoke_harness.workers.*` (preventing `apps/` or `scripts/tail_events.py` from being multiplexed).
2. **Zero `stdin` / Zero TTY Dependency:** Must operate cleanly with `stdin=DEVNULL` and non-TTY piped `stdout`/`stderr`. Calls to `input()`, curses, Textual alt-screen buffers, or interactive prompts are forbidden.
3. **Line-Oriented Structured Logging:** Must emit plain, line-delimited stdout/stderr messages suitable for `.local/logs/<name>_<timestamp>.log` and prefixed terminal mirroring—never ANSI cursor-rewriting progress bars or full-screen redraws.
4. **Graceful `SIGTERM` / `SIGINT` Teardown:** Must trap `SIGTERM`/`SIGINT`, close active connections cleanly, flush SQLite transactions, and exit `0` within `5.0s`.
5. **CLI Parameterization:** Must accept target connection and output paths via CLI flags interpolated by `smoke_registry.toml` (`--base-url`, `--db-path`)—never hardcoded hostnames or credentials.

**Interactive Companion Workflow:** Once `uv run ed-smoke-session` passes preflight and its `ed_smoke_harness.workers.*` processes are active in Terminal 1, the operator freely launches interactive tools (`scripts/tail_events.py`, `apps/*`, or `preview_*.py`) in Terminal 2+ with full TTY/UI fidelity and zero multiplexing interference.

### 4.4 Declarative Worker Registry (`smoke_registry.toml`)

Diagnostic workers are declared in a version-controlled TOML manifest at the repository root:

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

Key properties:

- **Module-First Invocation:** The supervisor constructs `[sys.executable, "-m", worker.module, *interpolated_args]` directly—zero shell parsing, zero brittle relative file paths, and automatic reuse of the active `.venv`.
- **Profile Filtering:** Operators can launch everything (`--profile default`) or targeted subsets (`--profile verify`, `--only test_worker`).
- **Template Interpolation:** `{base_url}`, `{api_key}`, `{log_dir}`, and `{db_dir}` are safely substituted into `args` (never `shell=True`).
- **Isolated Logging:** Each child worker streams to `.local/logs/<name>_<timestamp>.log` and optionally mirrors prefixed lines (`[test_worker]`) to the supervisor terminal.

### 4.5 Foreground Process Supervisor Lifecycle (`ed_smoke_harness.supervisor`)

1. Validates `smoke_registry.toml` schema and enforces the `ed_smoke_harness.workers.*` namespace boundary invariant.
2. Spawns each enabled worker via `asyncio.create_subprocess_exec(sys.executable, "-m", ..., stdin=asyncio.subprocess.DEVNULL)` (no shell injection, no TTY contention).
3. Monitors child exit codes; optionally restarts transient workers (`restart_on_failure = true`) with bounded backoff.
4. Registers `SIGINT` and `SIGTERM` handlers:
   - Propagates `SIGTERM` to all active children.
   - Waits up to `5.0s` for clean flush/exit before escalating to `SIGKILL`.
   - Prints a concise end-of-session table (runtime duration, exit code, log file path, and summary counts).

### 4.6 Business-Logic-Independent Reference Worker (`ed_smoke_harness.workers.test_worker`)

To prove the harness architecture in isolation—independent of any `ed-models`, `ed-client-core`, `ed-event-client`, or `ed-state-client` domain logic—RFC 0003 ships a single self-contained **`TestWorker`** (`src/ed_smoke_harness/workers/test_worker.py`) that exercises every architectural contract of the harness:

1. **CLI Parameterization & Headless Execution:** Accepts `--base-url`, `--db-path`, and `--interval` (default `1.0s`), runs with `stdin=DEVNULL`, and emits clean line-oriented heartbeat logs.
2. **Full `DiagnosticsStore` CRUD Lifecycle:** Opens a session in `.local/db/diagnostics.db` (stamping `session_uuid`, `worker_name="test_worker"`, and the full `ed-*` version vector), periodically writes synthetic heartbeat counts (`event_type="TestHeartbeat"`, `topic="harness.synthetic"`), optionally records a synthetic test anomaly (`--emit-test-anomaly`), and queries back its own rows to verify WAL reads.
3. **Graceful Signal Teardown:** Traps `SIGTERM`/`SIGINT`, flushes and closes its `audit_sessions` row (`exit_status="clean"`), and exits `0` well within the `5.0s` supervisor grace window.
4. **Compliance Proof:** Passes all 3 layers of `tests/test_worker_compliance.py` (zero direct `sqlite3` imports, zero TTY calls, valid `smoke_registry.toml` entry, clean `--help` exit).

Future domain-specific workers (for `ed-event-client`, `ed-state-client`, etc.) will be proposed and implemented in separate follow-on RFCs/PRs once `TestWorker` confirms the harness foundation is sound.

### 4.7 Diagnostics Storage Topology, Common Access Interface, and Provenance Metadata Standard

All runtime SQLite databases created by `ed_smoke_harness` workers follow a single storage, access, and metadata standard so multiple workers, offline analysis scripts, and future domain validators interoperate cleanly.

#### A. Storage Directory Topology (`.local/db/`)

All runtime databases live strictly under gitignored `.local/db/` (never under tracked `data/` or `architecture/`):

```text
.local/
├── db/
│   ├── diagnostics.db       # Shared consumer diagnostics store (sessions, event counts, anomalies)
│   └── corpus_cache.db      # (Optional/Future) Local raw event cache pulled via since_id for offline replay
├── logs/                    # Per-worker line-oriented logs (<worker>_<YYYYMMDD_HHMMSS>.log)
└── session_handoff_*.md     # Local operator/agent hydration notes
```

#### B. Common Database Access Interface (`ed_smoke_harness.store`)

Workers and offline query scripts must **never** open ad-hoc `sqlite3.connect()` handles or author raw SQL. All persistence goes through a single lightweight, **stdlib-only** (zero ORM dependencies such as SQLAlchemy) context-managed CRUD repository class — `DiagnosticsStore` (`src/ed_smoke_harness/store.py`) — that enforces:

1. **Mandatory SQLite Pragmas on Every Connection:**
   - `PRAGMA journal_mode=WAL;` (enables concurrent readers while workers write)
   - `PRAGMA synchronous=NORMAL;`
   - `PRAGMA foreign_keys=ON;`
   - `PRAGMA busy_timeout=5000;` (prevents lock contention when multiple supervised workers write concurrently)
2. **Idempotent Schema Migration via `PRAGMA user_version`:** Automatically initializes and forward-migrates tables on startup without manual SQL steps.
3. **Standardized CRUD Method Surface:**
   - **Create:** `open_session(session_uuid, worker_name, target_url, versions) -> int`, `record_event_count(session_id, event_type, topic, delta=1) -> None`, `record_anomaly(session_id, category, detail, raw_payload_json=None, raw_hash=None, source_event_id=None) -> int`
   - **Read:** `get_last_cursor(target_url, worker_name) -> int | None`, `query_anomalies(session_id=None, category=None, ed_telemetry_version=None, limit=100) -> list[dict[str, Any]]`
   - **Update:** `close_session(session_id, exit_status, last_cursor_id=None) -> None`
   - **Delete:** `prune_sessions(older_than_days=None, ed_telemetry_version=None) -> int`
4. **Minimal Worker Ergonomics (Zero SQL in Workers):**

```python
from ed_smoke_harness.store import DiagnosticsStore

with DiagnosticsStore(args.db_path) as store:
    sid = store.open_session(session_uuid, "test_worker", args.base_url, versions)
    store.record_event_count(sid, "TestHeartbeat", "harness.synthetic")
    store.record_anomaly(sid, "synthetic_test", detail, raw_payload_json=raw, raw_hash=digest)
    store.close_session(sid, "clean", last_cursor_id=cursor)
```

#### C. Common Storage & Provenance Metadata Patterns

1. **Full Ecosystem Version Matrix (Every Session):** Because hydration bugs can arise from any layer in the stack, every `audit_sessions` row stamps the **entire `ed-*` version vector** captured at startup (remote `/api/v1/health` for `ed-telemetry`, `importlib.metadata.version(...)` for installed client packages, and short git SHA for `ed-integration-smoke`):
   - `ed_telemetry_version` (indexed column)
   - `ed_models_version`
   - `ed_transport_version`
   - `ed_client_core_version`
   - `ed_event_client_version`
   - `ed_state_client_version` *(nullable until installed)*
   - `smoke_git_sha` (e.g., `7ddc75b` or `7ddc75b-dirty`)
2. **Cross-Artifact Correlation & Temporal Standards:**
   - `session_uuid` (UUIDv4) links rows in `diagnostics.db` directly to corresponding `.local/logs/<worker>_<timestamp>.log` files.
   - All timestamps are stored as **UTC ISO-8601 strings** with explicit `+00:00` offset (`datetime.now(UTC).isoformat()`).
3. **Compact Summaries + Raw Payloads for Anomalies Only:**
   - Normal traffic is aggregated into `hydrated_event_counts` (zero payload duplication against `ed-telemetry`'s `telemetry.db`).
   - Full `raw_payload_json` + SHA-256 `raw_hash` + upstream `source_event_id` are stored **only** in `diagnostic_anomalies` for reproducible regression tests.

```sql
CREATE TABLE IF NOT EXISTS audit_sessions (
    session_id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_uuid TEXT NOT NULL UNIQUE,
    worker_name TEXT NOT NULL,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    exit_status TEXT DEFAULT 'running',      -- 'running' | 'clean' | 'error'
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
    category TEXT NOT NULL,                  -- 'synthetic_test' | 'hydration_error' | 'unknown_event' | 'control_audit' | 'stream_reconnect'
    source_event_id TEXT,
    raw_hash TEXT,
    detail TEXT NOT NULL,
    raw_payload_json TEXT,                   -- stored ONLY for anomalous/failing frames
    FOREIGN KEY (session_id) REFERENCES audit_sessions(session_id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_anomalies_session ON diagnostic_anomalies(session_id);
CREATE INDEX IF NOT EXISTS idx_anomalies_category ON diagnostic_anomalies(category);
```

### 4.8 Automated Worker & Storage Compliance Enforcement (`tests/test_worker_compliance.py`)

To guarantee that every worker under `src/ed_smoke_harness/workers/` respects the headless contract and routes all database persistence exclusively through `DiagnosticsStore`, `ed-integration-smoke` enforces a 3-layer automated compliance suite in `pytest`:

1. **Layer 1 — AST Isolation Gate (Static Analysis):**
   - Inspects every `*.py` file under `src/ed_smoke_harness/workers/` (excluding `__init__.py`) via Python's `ast` module.
   - **Fails `pytest`** if any worker directly imports `sqlite3` (or invokes `sqlite3.connect()`), calls `input()`, or imports forbidden interactive TTY frameworks (`textual`, `curses`, `rich.live`).
   - Verifies that any worker accepting `--db-path` imports `DiagnosticsStore` from `ed_smoke_harness.store`.
2. **Layer 2 — Registry Legality Gate (`smoke_registry.toml`):**
   - Parses `smoke_registry.toml` and asserts that every `[[workers]]` module starts with `ed_smoke_harness.workers.`, resolves to an importable module under `src/ed_smoke_harness/workers/`, and uses only approved template placeholders (`{base_url}`, `{db_dir}`, `{log_dir}`, `{api_key}`).
3. **Layer 3 — Store & Subprocess Contract Tests:**
   - Verifies `DiagnosticsStore` applies `journal_mode=WAL`, `foreign_keys=ON`, `busy_timeout=5000`, and `PRAGMA user_version` on every opened connection.
   - Executes each registered worker via `python -m <module> --help` with `stdin=DEVNULL` to verify non-blocking CLI startup and flag parameterization.

---

## 5. Trade-Offs & Alternatives Considered

| Option | Pros | Cons | Verdict |
| :--- | :--- | :--- | :--- |
| **A. `src/ed_smoke_harness/` + Read-Only HTTP Preflight + Foreground Runner (Proposed)** | Clean PEP 8 absolute imports; native `mypy`/`ruff`/`pytest`; first-class `ed-smoke-session` CLI; zero remote host mutation; zero orphan processes. | Operator updates or starts `ed-telemetry` manually on the target host when preflight flags a mismatch. | **Recommended** |
| **B. Loose `scripts/workers/` Layout** | No `[build-system]`/`src/` package wiring needed. | Brittle `sys.path` split between CLI execution and `pytest`; awkward shared `_diagnostics_store.py` imports. | **Rejected** |
| **C. Remote SSH Start / Upgrade Overrides** | Automates remote host updates from the dev host. | Brittle over non-interactive SSH (`systemd --user` DBus/session environment pitfalls); introduces remote side effects and security surface. | **Rejected** (out of scope) |
| **D. Detached Background Daemons (`nohup` / `systemd` per script)** | Survives closing terminal. | Easy to leak duplicate processes; harder to coordinate ad-hoc test sessions vs. permanent services. | **Use only for** a future dedicated homelab deployment under `/opt/...` |

---

## 6. Phased Implementation Plan

1. **Phase 1 — Package Scaffolding, Preflight, Registry Runner & Compliance Gate:**
   - Bump `ed-telemetry` pin in `ed-integration-smoke/pyproject.toml` to `v1.1.0`, configure `src/ed_smoke_harness/` package discovery, and register `[project.scripts] ed-smoke-session = "ed_smoke_harness.cli:main"`.
   - Implement `preflight.py`, `registry.py`, `supervisor.py`, `cli.py`, and `smoke_registry.toml`.
   - Add `tests/test_session_runner.py` and `tests/test_worker_compliance.py` enforcing Layer 1 (AST isolation) and Layer 2 (registry legality) gates.
2. **Phase 2 — `DiagnosticsStore` & Reference `TestWorker`:**
   - Implement `src/ed_smoke_harness/store.py` (`DiagnosticsStore`) with WAL/FK/busy-timeout pragmas, full `ed-*` version vector stamping, and `PRAGMA user_version` migrations writing to `.local/db/diagnostics.db`.
   - Implement `src/ed_smoke_harness/workers/test_worker.py` (`TestWorker`) exercising CLI parameterization, `DiagnosticsStore` CRUD operations, synthetic heartbeats/anomalies, and clean `SIGTERM`/`SIGINT` teardown, register it in `smoke_registry.toml`, and enable Layer 3 store/subprocess contract tests in `tests/test_worker_compliance.py`.
3. **Phase 3 — Future Domain Workers (Separate Follow-On PRs):**
   - Once `TestWorker` proves the harness end-to-end against `michael-desktop`, author domain-specific workers (for `ed-event-client`, `ed-state-client`, etc.) under `src/ed_smoke_harness/workers/` and register them in `smoke_registry.toml` with zero changes to `supervisor.py` or `DiagnosticsStore`.

---

## 7. Open Questions for Review

1. **Version Source of Truth:** Should the preflight gate compare the target host's running version strictly against `ed-integration-smoke/pyproject.toml` (deterministic, offline-safe) or also check GitHub Releases for newer `ed-telemetry` tags?
2. **Combined vs. Split Delivery:** Should Phase 1 (`preflight.py`, `registry.py`, `supervisor.py`, `cli.py`, `smoke_registry.toml`) and Phase 2 (`store.py`, `workers/test_worker.py`, `test_worker_compliance.py`) be delivered together in a single implementation PR, or split into two PRs?
