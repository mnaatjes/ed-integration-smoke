---
title: "Use-Case Specification: UC-01 Single-Host Managed Sidecar Lifecycle"
use_case_id: "UC-01"
status: "draft"
version: "1.0.0"
level: "sea_level"
primary_actor: "Operator / Downstream Client Application"
created_at: "2027-01-02"
last_updated_at: "2027-01-02"
---

# Use-Case Specification: `UC-01` Single-Host Managed Sidecar Lifecycle

## 1. Goal & Scope

Launch the consolidated headless runtime on a single game-host so it automatically starts the local `ed-telemetry` sidecar, verifies readiness, activates the Domain Pipeline, and cleanly terminates the sidecar on shutdown without manual multi-process setup.

## 2. Pre-Conditions

1. `ed-runtime` and its pinned `ed-telemetry` dependency are installed in the runtime environment.
2. No remote `--telemetry-url` (`ED_TELEMETRY_URL`) override is provided.
3. Elite Dangerous journal/status directories are configured or discoverable by `ed-telemetry`.

## 3. Basic Flow (Main Success Scenario)

1. The primary actor invokes `ed-runtime` startup in single-host mode.
2. `ed-runtime` spawns `ed-telemetry` as a managed child process bound to `127.0.0.1` on the configured loopback port.
3. `ed-runtime` polls `/api/v1/system/health` until `ed-telemetry` reports healthy readiness.
4. `ed-runtime` connects the Domain Pipeline (`ed-event-client` -> `ed-state-client` -> `ed-translator` -> `ed-connector`) to the sidecar's HTTP/SSE stream.
5. `ed-runtime` transitions to `running` state and begins processing incoming telemetry events.
6. Upon receiving a shutdown request (`SIGINT`, `SIGTERM`, or explicit `stop`), `ed-runtime` drains active pipeline work, closes the SSE stream, terminates the `ed-telemetry` child process cleanly, and exits with status `0`.

## 4. Alternative Flows (Extensions)

* **2a. Existing local `ed-telemetry` lockfile / port already bound:**
  1. `ed-runtime` detects an already-running local `ed-telemetry` instance via health probe or lockfile conflict.
  2. `ed-runtime` attaches to the existing healthy local instance without spawning a duplicate child process (and skips terminating it on shutdown), OR fails fast with a clear conflict error if the existing endpoint is unhealthy or incompatible.
* **3a. Sidecar fails to become healthy within startup timeout:**
  1. `ed-runtime` terminates the unresponsive child process.
  2. `ed-runtime` captures startup stderr diagnostics and exits/raises a non-zero startup error without leaving an orphan process.
* **5a. Managed sidecar crashes unexpectedly while `running`:**
  1. `ed-runtime` detects child process exit or broken SSE connection.
  2. `ed-runtime` attempts bounded restart with backoff (or transitions to `degraded`/`stopped` and notifies the primary actor if restart budget is exhausted).

## 5. Post-Conditions

* **Success:** Pipeline ran cleanly against the local sidecar; upon shutdown, no orphan `ed-telemetry` child process remains running.
* **Failure:** Clear diagnostic error is reported and any spawned child process is terminated.
