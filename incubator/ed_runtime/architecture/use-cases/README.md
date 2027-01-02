---
title: "ed-runtime Use-Case Specifications & Prototyping Index"
tags: ["use-cases", "rup", "ed-runtime", "prototyping", "rfc-0042"]
created_at: "2027-01-02"
last_updated_at: "2027-01-02"
---

# `ed-runtime` Use-Case Specifications & Prototyping Index

Governing index for Cockburn Sea-Level RUP Use-Case Specifications (`UC-NN_*.md`) and empirical `ed-harness` replay findings (`RFC 0042`).

## 1. Use-Case Matrix & Empirical Findings

| ID | Specification | Status | Replay Corpus / Test | What Worked / What Failed | Discovered Facade & Config Needs |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`UC-01`** | [UC-01_single_host_sidecar_lifecycle.md](UC-01_single_host_sidecar_lifecycle.md) | `prototyped` | `tests/test_uc01_managed_sidecar.py` | Spawn, attach-to-existing, and orphan/cancel cleanup verified. | `start()`, `stop()`, `sidecar_host`/`port`, `api_key`, `journal_dir`, `startup_timeout_s`, `SidecarStartupError` |
| **`UC-02`** | [UC-02_remote_telemetry_attach.md](UC-02_remote_telemetry_attach.md) | `prototyped` | `tests/test_uc02_remote_attach.py` + live `michael-desktop` | Remote attach (`X-API-Key`), `401` fast-fail, `ConnectError` timeout reason, and non-destructive detach verified. | `telemetry_url`, `api_key`, `TelemetryAuthError` |
| **`UC-03`** | [UC-03_telemetry_status_and_control.md](UC-03_telemetry_status_and_control.md) | `prototyped` | `tests/test_uc03_status_and_control.md` + live `michael-desktop` | `is_active`/`monitored_directory` DTO mapping + `watch start/stop` verified live. | `get_status()`, `start_watching()`, `stop_watching()`, `TelemetryControlError` |
| **`UC-04`** | [UC-04_ui_state_and_event_subscription.md](UC-04_ui_state_and_event_subscription.md) | `draft` | Pending | Not yet prototyped | `get_state()`, `subscribe(...)` |
| **`UC-05`** | [UC-05_connector_routing_and_controls.md](UC-05_connector_routing_and_controls.md) | `draft` | Pending | Not yet prototyped | `--dry-run`, connector toggles, delivery status |
| **`UC-06`** | [UC-06_offline_replay_driver.md](UC-06_offline_replay_driver.md) | `draft` | `.local/captures/session_20261228_024040.jsonl` | Not yet prototyped | `ReplayAdapter` injection in `tests/` & `prototypes/` |

## 2. Authoring Rules (`up_inception_discipline.md`)

1. **Black-Box Boundary:** Specify observable inputs, state transitions, and outputs; omit private classes or internal module names.
2. **Sea-Level Scoping:** Each `UC-NN` must represent one complete user/operator goal in a single session (passes the *Coffee Break Test*).
3. **Mandatory Flows:** Include Pre-conditions, Post-conditions, numbered **Basic Flow**, and numbered **Alternative Flows** (`3a`, `4b`, etc.).
