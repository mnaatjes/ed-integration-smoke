---
title: "RFC 0042: Use-Case Driven Prototyping and ed-harness Replay Verification Procedure"
tags: ["rfc", "architecture", "prototyping", "use-cases", "ed-harness", "replay", "incubator"]
created_at: "2027-01-02"
last_updated_at: "2027-01-02"
status: "draft"
---

# RFC 0042: Use-Case Driven Prototyping and `ed-harness` Replay Verification Procedure

* **References:**
  * `architecture/adr/0021_repository_taxonomy_incubator_and_apps_topology.md`
  * `architecture/adr/0036_workbench_directory_topology_and_legacy_cleanup.md`
  * `architecture/adr/0046_workbench_directory_boundaries_and_enforcement.md`
  * `architecture/rfcs/0009_end_product_application_composition.md`
  * `architecture/rfcs/0030_fleet_facade_standards_and_invariants.md`
  * `architecture/rfcs/0031_fleet_cli_standards_and_conventions.md`

## 1. Purpose & Scope

This RFC defines the repeatable, end-to-end procedure for:

1. **Defining** a concrete behavioral use-case before writing implementation code.
2. **Building** a bounded prototype in `ed-integration-smoke` (`incubator/` or `prototypes/`) that respects boundary isolation rules.
3. **Verifying** the prototype deterministically using `ed-harness` JSONL replay corpora—without requiring a live Elite Dangerous game session.

## 2. Where Prototypes Live (`ADR 0036` & `ADR 0046`)

Choose the target directory based on whether the code is a **reusable library** or a **runnable app/workflow**:

| Target Root | What Belongs Here | `ed-harness` Dependency Rule | Graduation Path |
| :--- | :--- | :--- | :--- |
| **`incubator/<pkg>/`** | Graduating reusable libraries (`src/`-layout), such as `incubator/ed_runtime/`. | **Forbidden in `src/`** (allowed only in `tests/` or driving adapters in `prototypes/`). | Extracted to a dedicated `ed-*` repository once the facade stabilizes. |
| **`prototypes/<app>/`** | Experimental runnable apps, TUIs, and workflow drivers (e.g., `prototypes/event_board/`). | **Allowed** (`JsonlReplayIngressAdapter`, `open_replay`, `HarnessEnvelope`). | Promoted to an external product app or retained as a reference workbench app. |

## 3. Standard 5-Step Prototyping Procedure

### Step 1: Define the Use-Case Specification

Before writing code, capture the behavior as a short specification (in `architecture/use-cases/UC-XX_<name>.md` for `incubator/` libraries, or in the prototype's `README.md` for `prototypes/` spikes):

* **Actor & Trigger:** Who or what invokes the behavior (CLI command, Python facade call, or UI action).
* **Preconditions & Inputs:** Required configuration, sidecar mode (`--telemetry-url` vs. local sidecar vs. replay corpus), and expected input event types.
* **Observable Postconditions:** Exact state mutations, facade return DTOs, outbound dry-run payloads, or UI updates expected after the sequence completes.
* **Failure & Edge Paths:** Missing health check, malformed event, offline replay fallback, or clean shutdown on `SIGINT`/`SIGTERM`.

### Step 2: Select or Capture a Replay Corpus

Deterministic verification requires a frozen `.jsonl` (or `.jsonl.gz`) capture of `HarnessEnvelope` records:

* **Existing corpus:** Reuse a captured session under `.local/captures/` (e.g., `.local/captures/session_20261228_024040.jsonl`).
* **Targeted synthetic corpus:** For edge cases not yet captured live, construct envelopes in tests using `ed_harness.testing.pytest_plugin.make_envelope()` or write minimal `HarnessEnvelope` JSONL fixtures under the prototype's `tests/fixtures/` directory.

### Step 3: Build the Minimal Prototype Slice

Implement only the slice needed to satisfy the active use-case:

1. **For `incubator/<pkg>/`:** Expose the candidate Python facade (`RFC 0030`) and domain logic under `incubator/<pkg>/src/<pkg>/`, keeping `src/` completely free of `ed-harness` imports. Wire replay inputs in `tests/` or a thin `prototypes/` driver.
2. **For `prototypes/<app>/`:** Implement a dual-mode ingress adapter (`--live` via `ed-telemetry` / `ed-event-client`, `--replay` via `ed-harness` `open_replay` or `JsonlReplayIngressAdapter`) with pace control (`1x`/`max`) so the workflow runs identically in live and offline modes.

### Step 4: Verify Deterministically with `ed-harness` Replay

Run three levels of replay verification:

1. **Unit & Integration `pytest` Replay (Fast, CI-Safe):**
   Use `ed_harness.testing.pytest_plugin` helpers (`load_replay_envelopes`, `make_replay_ingress`, `make_envelope`) to feed frozen envelopes into the prototype and assert exact postconditions:

   ```python
   def test_use_case_replay(load_replay_envelopes):
       envelopes = load_replay_envelopes(FIXTURE_CORPUS)
       # Feed envelopes through the prototype pipeline/facade and assert final state
   ```

2. **Interactive / CLI Replay Smoke Run (End-to-End):**
   Drive the prototype or `session.py` against a real capture to inspect timing, state transitions, and error handling:

   ```bash
   .venv/bin/python scripts/session.py replay .local/captures/session_20261228_024040.jsonl --no-otel
   ```

3. **Boundary & Quality Gates:**
   Confirm no architectural boundary violations were introduced:

   ```bash
   .venv/bin/ruff check .
   .venv/bin/mypy src/ scripts/ tests/
   .venv/bin/lint-imports
   .venv/bin/pytest -m "not smoke"
   ```

### Step 5: Harvest Findings & Graduate or Prune

After running the use-case prototype:

* **Record discovered API needs:** Update the candidate facade contract (`RFC 0030`), error types, and configuration flags based on what the replay run exposed.
* **Graduate (`incubator/`):** Once all planned use-cases pass replay verification, author the formal ADR/SDD and extract the package to its own repository.
* **Prune:** If a prototype spike is superseded or invalidated, remove it cleanly rather than leaving dead code in `incubator/` or `prototypes/`.

## 4. Applying This Procedure to `ed-runtime` (`RFC 0009`)

To validate `RFC 0009`, `incubator/ed_runtime/` will execute this 5-step loop across five core use-cases:

1. **UC-01:** Single-host startup, managed `ed-telemetry` sidecar health check, and clean shutdown.
2. **UC-02:** Remote game-host attach via `--telemetry-url` (bypassing local sidecar spawn).
3. **UC-03:** Live Commander state reduction and event subscription for UI consumers (tested against `prototypes/event_board/`).
4. **UC-04:** Outbound connector routing and dry-run/toggle controls (`ed-translator` + `ed-connector`).
5. **UC-05:** Offline replay driver feeding frozen `ed-harness` JSONL corpora through the `ed-runtime` pipeline.
