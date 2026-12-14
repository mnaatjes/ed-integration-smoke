---
title: "RFC 0003: Declarative Test-Session Runner, Remote Telemetry Preflight, and Consumer Diagnostics Harness"
tags: ["rfc", "architecture", "ed-integration-smoke", "ed-telemetry", "ed-event-client", "observability", "dx"]
created_at: "2026-12-14"
last_updated_at: "2026-12-14"
---

# RFC 0003: Declarative Test-Session Runner, Remote Telemetry Preflight, and Consumer Diagnostics Harness

## 1. Executive Summary & Problem Context

Live LAN dogfooding of `ed-event-client` (`v0.1.1`) against `ed-telemetry` on `michael-desktop` immediately uncovered a major server-side defect (`ed-telemetry` Issue `#117` / ADR 0045: $O(N^2)$ journal self-rollover storm that inflated `telemetry.db` to 1.71 GB) and directly motivated SQLite producer provenance (`ed-telemetry` `v1.1.0` / ADR 0046).

However, running ad-hoc diagnostic scripts manually during Elite Dangerous play sessions introduces recurring operational friction:

1. **Version Drift:** Forgetting to verify whether the target game host (`michael-desktop`) is running the latest released `ed-telemetry` version before starting a test session.
2. **Silent Daemon Downtime:** Forgetting to confirm that `ed-telemetry.service` is running, healthy (`db.ok == true`), and bound to a valid `journal_dir`.
3. **Forgotten Diagnostic Consumers:** Forgetting to start complementary scripts (`tail_events.py`, client-side hydration auditors, or future `ed-state-client` validators) alongside gameplay, causing missed observation windows.
4. **Orphan Process Risk:** Manually launching multiple background scripts across terminals risks orphaned processes, duplicate writers, and scattered logs.

This RFC proposes a **Declarative Test-Session Runner** (`scripts/run_session.py`), a checked-in **Script Registry** (`smoke_registry.toml`), and a lightweight **Consumer Diagnostics Auditor** inside `ed-integration-smoke` while preserving strict separation of concerns across the `ed-*` library ecosystem.

---

## 2. Architectural Principles & Boundaries

1. **Libraries Stay Pure:** `ed-transport`, `ed-client-core`, `ed-event-client`, and future `ed-state-client` must remain storage-free, daemon-free reusable libraries. All cross-package orchestration and diagnostics live in `ed-integration-smoke`.
2. **Single Source of Raw Truth:** `ed-telemetry`'s WAL-mode SQLite database (`telemetry.db`, now stamped with `producer_version`) remains the authoritative raw flight recorder on the game host. Consumer diagnostics tools record **processing outcomes and anomalies**, not blind full-payload duplicates.
3. **Fail-Fast Preflight Over Implicit Remote Mutation:** By default, the runner verifies remote host health and version parity over HTTP (`GET /api/v1/health`) with zero SSH dependency. If the remote host is unreachable or outdated, the runner halts and prints the exact copy-paste remediation command. Optional SSH remediation (`--ssh-remediate`) may be added only as an explicit opt-in flag.
4. **Foreground Process Supervision:** Registered diagnostic scripts run as managed child processes of a single foreground runner (the `foreman` / `docker compose up` pattern). A single `Ctrl+C` (`SIGINT`/`SIGTERM`) cleanly terminates all children, flushes SQLite connections, and prints a session summary—eliminating orphaned background daemons.

---

## 3. Proposed System Architecture

```mermaid
flowchart TD
    Dev["Operator on prd-mgr-01"] --> Runner["scripts/run_session.py"]
    Reg["smoke_registry.toml"] --> Runner

    subgraph Preflight ["Phase 1: Remote Preflight Gate (HTTP)"]
        Runner --> Health["GET /api/v1/health"]
        Health --> VerCheck{"version >= expected\n& db.ok & journal_dir"}
        VerCheck -- "Fail / Outdated" --> Halt["Fail-Fast + Print Upgrade/Start Command"]
        VerCheck -- "Pass" --> Supervise["Phase 2: Foreground Process Supervisor"]
    end

    subgraph LocalProcs ["Managed Child Processes (ed-integration-smoke)"]
        Supervise --> Tail["tail_events.py (Live Console)"]
        Supervise --> Audit["sync_audit.py / live_auditor.py"]
        Supervise --> Future["Future: ed-state-client Validator"]
    end

    Audit --> DiagDB[(".local/diagnostics.db\n(Hydration Metrics & Anomalies)")]
    Supervise -- "SIGINT / SIGTERM" --> Teardown["Graceful Child Shutdown + Summary Report"]
```

---

## 4. Component Design

### 4.1 Remote Preflight Gate

Before spawning any registered scripts, `scripts/run_session.py` executes three deterministic checks against `--base-url` (e.g., `http://michael-desktop:8080`):

1. **Reachability & Health:** Calls `GET <base_url>/api/v1/health` with a short timeout (`3.0s`). Verifies:
   - HTTP `200 OK`
   - `status == "ok"`
   - `db.ok == True`
   - `journal_dir.configured == True`
2. **Version Parity Check:** Compares `health["version"]` against the expected version resolved from:
   - `ed-integration-smoke/pyproject.toml` (`[tool.uv.sources.ed-telemetry].rev`), or
   - an explicit `--expected-version` CLI override (or optional `--check-github-latest` flag).
3. **Actionable Remediation Output:** On failure, exits non-zero and prints the exact host remediation command:
   - Unreachable: `ed-telemetry service start` (or `systemctl --user status ed-telemetry.service`)
   - Outdated: `ed-telemetry service stop && curl -fsSL https://raw.githubusercontent.com/mnaatjes/ed-telemetry/main/packaging/linux/install.sh | bash`

### 4.2 Declarative Script Registry (`smoke_registry.toml`)

Diagnostic and test programs are declared in a version-controlled TOML manifest at the repository root:

```toml
[defaults]
base_url = "http://michael-desktop:8080"
log_dir = ".local/logs"
strict_version = true

[[scripts]]
name = "tail_events"
enabled = true
profiles = ["live", "default"]
command = [
    "uv", "run", "python", "scripts/tail_events.py",
    "--base-url", "{base_url}",
    "--max-status", "3",
    "--wait-event", "StatusTelemetry",
]
restart_on_failure = false

[[scripts]]
name = "hydration_auditor"
enabled = true
profiles = ["live", "audit", "default"]
command = [
    "uv", "run", "python", "scripts/hydration_auditor.py",
    "--base-url", "{base_url}",
    "--db-path", ".local/diagnostics.db",
]
restart_on_failure = true
```

Key properties:

- **Profile Filtering:** Operators can launch everything (`--profile default`) or targeted subsets (`--profile audit`, `--only hydration_auditor`).
- **Template Interpolation:** `{base_url}`, `{api_key}`, and `{log_dir}` are safely substituted into argv lists (never `shell=True`).
- **Isolated Logging:** Each child process streams to `.local/logs/<name>_<timestamp>.log` and optionally mirrors prefixed output (`[tail_events]`, `[hydration_auditor]`) to the terminal.

### 4.3 Foreground Process Supervisor Lifecycle

1. Spawns each enabled script via `asyncio.create_subprocess_exec` (no shell injection, clean process group management).
2. Monitors child exit codes; optionally restarts transient workers (`restart_on_failure = true`) with bounded backoff.
3. Registers `SIGINT` and `SIGTERM` handlers:
   - Propagates `SIGTERM` to all active children.
   - Waits up to `5.0s` for clean flush/exit before escalating to `SIGKILL`.
   - Prints a concise end-of-session table (runtime duration, exit code, log file path, and summary counts).

### 4.4 Consumer Diagnostics Auditor (`scripts/hydration_auditor.py`)

To capture client-side `ed-event-client` / `ed-client-core` behavior without duplicating `ed-telemetry`'s raw database, the auditor supports two modes (or both):

- **Cursor Pull Mode (`sync_audit`):** Incrementally queries `GET /api/v1/events/query?since_id=<cursor>&producer_version=<ver>` from `ed-telemetry`, runs each frame through `ed-client-core` hydration, and records outcomes.
- **Live Tap Mode (`live_audit`):** Connects via `ed-event-client` SSE stream during active play sessions to exercise the full transport + deduplicator + bus pipeline in real time.

Proposed compact SQLite schema (`.local/diagnostics.db`, gitignored under `.local/`):

```sql
CREATE TABLE IF NOT EXISTS audit_sessions (
    session_id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    target_url TEXT NOT NULL,
    telemetry_version TEXT NOT NULL,
    event_client_version TEXT NOT NULL,
    last_cursor_id INTEGER
);

CREATE TABLE IF NOT EXISTS hydrated_event_counts (
    session_id INTEGER NOT NULL,
    event_type TEXT NOT NULL,
    topic TEXT NOT NULL,
    count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (session_id, event_type, topic)
);

CREATE TABLE IF NOT EXISTS diagnostic_anomalies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL,
    observed_at TEXT NOT NULL,
    category TEXT NOT NULL,      -- 'hydration_error' | 'unknown_event' | 'control_audit' | 'stream_reconnect'
    detail TEXT NOT NULL,
    raw_payload_json TEXT        -- stored ONLY for anomalous/failing frames
);
```

---

## 5. Trade-Offs & Alternatives Considered

| Option | Pros | Cons | Verdict |
| :--- | :--- | :--- | :--- |
| **A. Fail-Fast HTTP Preflight + Foreground Runner (Proposed)** | Zero SSH complexity; zero orphan processes; clean `Ctrl+C` teardown; works identically across machines. | Requires running one command on `michael-desktop` when `ed-telemetry` actually needs an upgrade. | **Recommended** |
| **B. Implicit SSH Auto-Start / Auto-Upgrade** | Fully zero-touch when `michael-desktop` is outdated. | Brittle over non-interactive SSH (`systemd --user` DBus/session environment pitfalls); silently mutates remote host state. | **Defer** to optional `--ssh-remediate` flag if ever needed |
| **C. Detached Background Daemons (`nohup` / `systemd` per script)** | Survives closing terminal. | Easy to leak duplicate processes; harder to coordinate ad-hoc test sessions vs. permanent services. | **Use only for** a future dedicated homelab deployment under `/opt/...` |

---

## 6. Phased Implementation Plan

1. **Phase 1 — Preflight & Registry Runner:**
   - Bump `ed-telemetry` pin in `ed-integration-smoke/pyproject.toml` to `v1.1.0`.
   - Add `smoke_registry.toml` and `scripts/run_session.py` with HTTP health + version preflight and foreground process supervision.
   - Add unit tests (`tests/test_session_runner.py`) covering preflight pass/fail/version-mismatch and clean child teardown.
2. **Phase 2 — Consumer Diagnostics Auditor:**
   - Add `scripts/hydration_auditor.py` writing session summaries, `ed-models` counts, and anomaly payloads to `.local/diagnostics.db`.
   - Register it in `smoke_registry.toml` under `["live", "audit", "default"]`.
3. **Phase 3 — Future `ed-state-client` Registration:**
   - Register `ed-state-client` invariant/reducer validation scripts in `smoke_registry.toml` with zero changes to `scripts/run_session.py`.

---

## 7. Open Questions for Review

1. **Version Source of Truth:** Should the preflight gate compare `michael-desktop`'s running version against `ed-integration-smoke/pyproject.toml` (deterministic, offline-safe) or query GitHub Releases for the latest `ed-telemetry` tag?
2. **Auditor Mode Priority:** For Phase 2, should `hydration_auditor.py` prioritize **Live SSE Tap** (continuously exercises `ed-event-client` live during play) or **Cursor Pull (`since_id`)** (can catch up on sessions played when `run_session.py` wasn't running), or both?
3. **SSH Remediation Flag:** Is fail-fast with a copy-paste upgrade command sufficient for Phase 1, or do you want an opt-in `--ssh-remediate` flag scoped into Phase 1?
