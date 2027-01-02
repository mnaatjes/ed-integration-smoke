---
title: "Use-Case Specification: UC-02 Remote Telemetry Host Attach"
use_case_id: "UC-02"
status: "draft"
version: "1.0.0"
level: "sea_level"
primary_actor: "Operator / Downstream Client Application"
created_at: "2027-01-02"
last_updated_at: "2027-01-02"
---

# Use-Case Specification: `UC-02` Remote Telemetry Host Attach

## 1. Goal & Scope

Attach `ed-runtime` to an already-running remote (or externally managed) `ed-telemetry` instance over HTTP/SSE without spawning a local sidecar process, using the same Domain Pipeline and authentication controls.

## 2. Pre-Conditions

1. An `ed-telemetry` instance is reachable at a configured `telemetry_url` (`--telemetry-url` or `ED_TELEMETRY_URL`).
2. If the remote `ed-telemetry` instance binds a non-loopback interface with authentication enabled, a matching `api_key` (`--api-key` or `ED_API_KEY`) is configured.

## 3. Basic Flow (Main Success Scenario)

1. The primary actor invokes `ed-runtime` startup with `telemetry_url` (and optional `api_key`) configured.
2. `ed-runtime` skips local sidecar process spawning (ignoring local-only `journal_dir` overrides).
3. `ed-runtime` probes `/api/v1/system/health` on the target `telemetry_url` using the configured `api_key` credentials.
4. Once healthy, `ed-runtime` connects the Domain Pipeline (`ed-event-client` -> `ed-state-client` -> `ed-translator` -> `ed-connector`) to the remote HTTP/SSE stream.
5. `ed-runtime` transitions to `running` state and processes incoming events identically to single-host mode.
6. Upon shutdown, `ed-runtime` closes the remote SSE stream and exits cleanly without attempting to terminate the remote `ed-telemetry` process.

## 4. Alternative Flows (Extensions)

* **3a. Remote endpoint unreachable or connection refused:**
  1. `ed-runtime` retries within `startup_timeout_s` or fails fast with a clear connection diagnostic naming the target `telemetry_url`.
* **3b. Authentication rejected (`401 Unauthorized` / `403 Forbidden`):**
  1. `ed-runtime` halts startup immediately and reports an authentication configuration error without retrying indefinitely.
* **5a. Remote SSE stream disconnects mid-session:**
  1. `ed-runtime` transitions to `degraded` and attempts bounded reconnects to `telemetry_url` while keeping downstream state intact.

## 5. Post-Conditions

* **Success:** Pipeline consumes live telemetry from the remote `ed-telemetry` host; shutdown leaves the remote server running undisturbed.
* **Failure:** Clear network or authentication diagnostic is surfaced and no local sidecar process was spawned.
