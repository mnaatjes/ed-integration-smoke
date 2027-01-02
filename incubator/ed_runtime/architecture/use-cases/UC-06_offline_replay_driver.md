---
title: "Use-Case Specification: UC-06 Offline ed-harness Replay Driver"
use_case_id: "UC-06"
status: "draft"
version: "1.0.0"
level: "sea_level"
primary_actor: "Developer / Automated Test Suite"
created_at: "2027-01-02"
last_updated_at: "2027-01-02"
---

# Use-Case Specification: `UC-06` Offline `ed-harness` Replay Driver

## 1. Goal & Scope

Drive the `ed-runtime` Domain Pipeline (`UC-04` and `UC-05`) deterministically from a frozen `ed-harness` `.jsonl` / `.jsonl.gz` capture (`RFC 0042`) without running Elite Dangerous or `ed-telemetry`, while preserving zero `ed_harness` imports inside `incubator/ed_runtime/src/`.

## 2. Pre-Conditions

1. A valid `HarnessEnvelope` replay corpus exists (e.g., `.local/captures/session_20261228_024040.jsonl` or a test fixture).
2. `ed-harness` is available in the test/workbench driver environment (`tests/` or `prototypes/`), not imported by `incubator/ed_runtime/src/`.

## 3. Basic Flow (Main Success Scenario)

1. A test or `prototypes/` driver loads `HarnessEnvelope` records via `ed-harness` (`open_replay` or `ed_harness.testing.pytest_plugin`).
2. The driver injects a `ReplayTelemetryAdapter` (implementing `TelemetrySourcePort` / event stream port) into `build_runtime_context(...)`.
3. `ed-runtime` starts in offline replay mode without spawning `ed-telemetry` or opening network sockets.
4. `ed-runtime` processes all replayed events through `UC-04` (state reduction) and `UC-05` (`--dry-run` translation/connector routing) at controlled or maximum speed.
5. On end-of-corpus, `ed-runtime` drains pending work, exposes the final Commander state and recorded dry-run payloads for assertions, and stops cleanly.

## 4. Alternative Flows (Extensions)

* **1a. Replay corpus file is missing or unreadable:**
  1. The driver fails fast with `FileNotFoundError` / structured CLI error (`exit 1`) before starting the runtime.
* **4a. Replay corpus contains malformed or partial envelope lines:**
  1. The driver/adapter logs a warning and skips or fails according to strictness configuration without leaving background tasks hanging.

## 5. Post-Conditions

* **Success:** `UC-04` state reduction and `UC-05` dry-run connector outputs are deterministically verified offline; `incubator/ed_runtime/src/` maintains zero `ed_harness` imports (`ADR 0036`).
* **Failure:** Clear corpus diagnostic is reported and runtime stops cleanly.
