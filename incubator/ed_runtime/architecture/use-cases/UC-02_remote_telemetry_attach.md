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

1. A remote `ed-telemetry` instance is installed, running, and reachable at `telemetry_url` (`--telemetry-url` or `ED_TELEMETRY_URL`).
2. Because `ed-telemetry` defaults to `127.0.0.1:8080`, the remote host must be configured to bind a reachable interface (`--host 0.0.0.0` or LAN IP), have its TCP port open in the host firewall, and run with either `--api-key <KEY>` (recommended) or `--allow-insecure`.
3. If the remote `ed-telemetry` instance enforces API key authentication, a matching `api_key` (`--api-key` or `ED_API_KEY`) is configured.
4. Runtime auth-policy toggling on a remote `ed-telemetry` server over HTTP is out of scope (`ed-telemetry` controls auth at server startup).

## 3. Basic Flow (Main Success Scenario)

1. The primary actor invokes `ed-runtime` startup with `telemetry_url` (and optional `api_key`) configured.
2. `ed-runtime` skips local sidecar process spawning (ignoring local-only `journal_dir` overrides).
3. `ed-runtime` probes `/api/v1/system/health` on the target `telemetry_url` using the configured `api_key` credentials.
4. Once healthy, `ed-runtime` connects the Domain Pipeline (`ed-event-client` -> `ed-state-client` -> `ed-translator` -> `ed-connector`) to the remote HTTP/SSE stream.
5. `ed-runtime` transitions to `running` state and processes incoming events identically to single-host mode.
6. Upon shutdown, `ed-runtime` closes the remote SSE stream and exits cleanly without attempting to terminate the remote `ed-telemetry` process.

## 4. Alternative Flows (Extensions)

* **3a. Remote endpoint not running, not installed, unreachable, or timed out:**
  1. `ed-runtime` retries `/api/v1/system/health` within `startup_timeout_s` while recording the last underlying failure (connection refused, DNS resolution error, read timeout, or HTTP status).
  2. When `startup_timeout_s` expires, `ed-runtime` fails with a diagnostic naming `telemetry_url`, the timeout duration, and the last observed failure cause plus concrete remediation.
* **3b. Authentication rejected (`401 Unauthorized` / `403 Forbidden`):**
  1. `ed-runtime` halts startup immediately and reports an authentication configuration error without retrying indefinitely.
* **5a. Remote SSE stream disconnects mid-session:**
  1. `ed-runtime` transitions to `degraded` and attempts bounded reconnects to `telemetry_url` while keeping downstream state intact.

## 5. Post-Conditions

* **Success:** Pipeline consumes live telemetry from the remote `ed-telemetry` host; shutdown leaves the remote server running undisturbed.
* **Failure:** Clear network or authentication diagnostic is surfaced and no local sidecar process was spawned.
