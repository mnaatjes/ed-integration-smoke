---
title: "Use-Case Specification: UC-03 Telemetry Watcher Status and Stream Control"
use_case_id: "UC-03"
status: "draft"
version: "1.0.0"
level: "sea_level"
primary_actor: "Operator / Downstream Client Application"
created_at: "2027-01-02"
last_updated_at: "2027-01-02"
---

# Use-Case Specification: `UC-03` Telemetry Watcher Status and Stream Control

## 1. Goal & Scope

Inspect the operational health of the active `ed-telemetry` instance (whether local sidecar or remote host) and pause or resume journal watching/streaming on demand through `ed-runtime` without restarting the application.

## 2. Pre-Conditions

1. `ed-runtime` is initialized and attached to either a local managed sidecar (`UC-01`) or a remote `ed-telemetry` host (`UC-02`).
2. Valid `api_key` credentials are present if the target `ed-telemetry` endpoint requires authentication.

## 3. Basic Flow (Main Success Scenario)

1. The primary actor requests current telemetry status from `ed-runtime`.
2. `ed-runtime` queries `/api/v1/system/health`, `/api/v1/system/watcher`, and `/api/v1/system/game-process` on the active `ed-telemetry` endpoint.
3. `ed-runtime` returns a normalized status summary (endpoint reachability, watcher active state, discovered journal directory, and game process status).
4. When the primary actor requests pausing or resuming telemetry watching, `ed-runtime` dispatches `POST /api/v1/system/control` with `{"action": "stop"}` or `{"action": "start"}`.
5. `ed-runtime` confirms the updated watcher state and returns the control result to the primary actor.

## 4. Alternative Flows (Extensions)

* **2a. `ed-telemetry` endpoint is not running, unreachable, or timed out:**
  1. `ed-runtime` returns an offline/unhealthy status report including the underlying connection or HTTP error rather than raising an unhandled exception during status inspection.
* **2b. Authentication rejected (`401` / `403`):**
  1. `ed-runtime` surfaces an authentication error with `--api-key` / `ED_API_KEY` remediation.
* **4a. Control request rejected (`401` / `400` / `503`) or unreachable:**
  1. `ed-runtime` surfaces the structured error reason (authentication failure, invalid watcher transition, or connection error) and leaves the runtime lifecycle state consistent.

## 5. Post-Conditions

* **Success:** Primary actor observes accurate watcher/game-process status and can pause/resume telemetry streaming without tearing down `ed-runtime`.
* **Failure:** Clear status or control diagnostic is returned without corrupting pipeline state.
