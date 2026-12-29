---
title: "RFC 0030: Fleet Facade Standards, Lifecycle Conventions, and Invariant Enforcement"
tags: ["rfc", "facade", "architecture", "invariants", "ux", "ed-integration-smoke"]
created_at: "2026-12-29"
last_updated_at: "2026-12-29"
status: "draft"
---

# RFC 0030: Fleet Facade Standards, Lifecycle Conventions, and Invariant Enforcement

* **Status:** Draft
* **Date:** 2026-12-29
* **Author:** `@mnaatjes`
* **Machine-Readable Inventory:** `architecture/reference/data/fleet_facade_deep_dive.json`
* **References:**
  * `architecture/rfcs/0029_fleet_facade_cli_agent_and_mcp_audit.md` (PR #91)

---

## 1. Context and Goal

Across the 11 `ed-*` repositories, most libraries follow a hexagonal composition pattern (`__init__.py` `__all__` + `create_*()` factory + `adapters/driving/` facade + `.importlinter` / `pytest-archon`), but lifecycle methods, error/version exports, and enforcement mechanisms vary. This RFC documents the current facade state across the fleet and establishes **10 binding facade best-practices (`FAC-01`–`FAC-10`)** for a uniform developer UX across all `ed-*` packages.

---

## 2. Fleet Facade & Invariant Inventory

| Repository | Exports (`__all__`) | `__version__` | Factory (`create_*` / `open_*`) | Lifecycle & State Behaviors | Enforcement Mechanisms | Registered Invariants |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`ed-telemetry`** | `1` | Yes | None | Daemon-only (`cli_health.py` stub; no Python facade) | `.importlinter` + `test_boundaries.py`, `test_api_standards.py` | `HEXA-TRUTH-27` |
| **`ed-transport`** | `16` | Yes | `create_transport_client`, `create_async_transport_client` | Stateful HTTP/SSE clients: `close()`, `aclose()`, `__enter__`, `__aenter__` | `.importlinter` + `pytest-archon` + `test_boundaries.py` | `HEXA-TRUTH-27` |
| **`ed-schema`** | `23` | Yes | `create_schema_engine` | Stateful registry/engine (`SchemaEngine`); no close/context-mgr | `.importlinter` + `pytest-archon` + `test_boundaries.py` | `HEXA-TRUTH-27` |
| **`ed-models`** | `28` | Yes | `create_domain_facade` | Stateless DTO parsers & `EliteDomainFacade` | `.importlinter` + `pytest-archon` + `test_boundaries.py`, `test_facade.py` | `HEXA-TRUTH-01`, `06`, `10`, `27` |
| **`ed-client-core`** | `13` | Yes | None (functional helpers + `HydratedStream`) | Pure functions (`hydrate_*`, `unwrap_envelope`) + stream wrapper | AST tests (`test_facade.py`, `test_import_graph.py`, `test_dependencies.py`); no `.importlinter` | None (`INV-*` tags absent) |
| **`ed-event-client`** | `12` | Yes | `create_event_client` | Stateful async pub/sub: `__aenter__`/`__aexit__`, `subscribe()` | `.importlinter` + `pytest-archon` + `test_boundaries.py`, `test_event_bus_invariants.py` | `HEXA-TRUTH-27` |
| **`ed-state-client`** | `8` | Yes | `create_state_client` | Stateful projection: `apply()`, `hydrate()`, `subscribe()`; omits `SystemExplorationState` in `__all__` | `.importlinter` + `pytest-archon` + 5 `tests/architecture/` suites + `test_state_client_facade.py` | `HEXA-TRUTH-27`, `INV-BND-*`, `INV-COMP-*`, `INV-DET-*`, `INV-RED-*`, `INV-STG-*`, `INV-TOP-*`, `INV-UNI-*` |
| **`ed-translator`** | `4` | Yes | `create_translator` | Stateless `EdTranslator`; no close/context-mgr | `.importlinter` + `pytest-archon` + `test_boundaries.py`, `test_staging_invariants.py` | `HEXA-TRUTH-27`, `INV-BND-03`, `INV-STG-*`, `INV-TOP-02` |
| **`ed-connector`** | `14` | Yes | `create_connector`, `create_async_connector` | Stateful async/sync dispatch: `aclose()`, `__aenter__`/`__aexit__` | `.importlinter` + `pytest-archon` + `test_boundaries.py` | `HEXA-TRUTH-27` |
| **`ed-harness`** | `20` | **No** | `create_capture_pipeline`, `create_composite_sink`, `create_multi_capture_pipeline`, `open_replay` | Stateful supervisor/sinks: `close()` (async); missing `__version__` in `__all__` | `.importlinter` + `pytest-archon` + `test_boundaries.py`, `test_harness_invariants.py` | `HEXA-TRUTH-27`, `INV-HAR-*`, `INV-ING-NORM-01`, `INV-RPL-*`, `INV-SMK-*` |
| **`ed-integration-smoke`** | `0` | No | None (workbench, not a library) | Control plane (`scripts/session.py`) + `src/analyzers/` | `.importlinter` + `test_workbench_boundaries.py`, `test_workbench_invariants.py` | `INV-PROTO-ONEWAY-01`, `INV-WB-*` |

---

## 3. Enumerated Fleet Facade Best-Practices (`FAC-01`–`FAC-10`)

1. **`FAC-01` — Single Public Root (`__init__.py` + Explicit `__all__`):**
   Every library package MUST expose its entire supported public API from `src/<pkg>/__init__.py` with an alphabetically sorted `__all__` including `__version__`. Callers must never need to import from `core/` or `adapters/` directly.

2. **`FAC-02` — Composition-Root Factory (`create_<noun>()`):**
   Stateful facades MUST provide a top-level `create_<noun>(...)` factory (and `create_async_<noun>(...)` when async variants exist) that wires internal adapters/ports cleanly, hiding `Container` plumbing from normal consumers.

3. **`FAC-03` — Symmetric Sync & Async Lifecycle (`close` / `aclose` & Context Managers):**
   Any facade holding network connections, background tasks, file handles, or queues MUST implement `close()` + `__enter__`/`__exit__` (for sync) and `aclose()` + `__aenter__`/`__aexit__` (for async), and `close()`/`aclose()` MUST be idempotent.

4. **`FAC-04` — Complete Return-Type Exports:**
   Every DTO, state slice, or exception class returned or raised by a public facade method or property MUST be exported in `__init__.py.__all__` (e.g., `SystemExplorationState` in `ed-state-client`) so `mypy --strict` callers can annotate variables from the root import.

5. **`FAC-05` — Package-Root Exception Hierarchy:**
   Each package MUST define a single base exception (e.g., `TransportError`, `ConnectorError`, `TranslationError`) and export all raised domain/validation errors from `__init__.py`. Never leak raw stdlib or third-party transport exceptions across the facade boundary without wrapping or documenting them.

6. **`FAC-06` — Subscription & Callback Symmetry (`subscribe` -> Unsubscribe Handle):**
   Reactive facades (`ed-event-client`, `ed-state-client`) MUST return a callable or `SubscriptionHandle` from `subscribe()` whose unsubscribe operation is idempotent and non-raising.

7. **`FAC-07` — Strict Input Boundary Guards:**
   Facades accepting hydrated domain objects (e.g., `EdStateClient.apply()`) MUST validate inputs at the facade/use-case boundary and fail fast with a typed package error rather than silently no-oping on raw `dict`/`str`/`bytes`.

8. **`FAC-08` — Pure-Domain Core Isolation (`HEXA-TRUTH-27`):**
   `core/` MUST never import `adapters/` or `bootstrap/`. Facades live in `adapters/driving/` and are wired in `bootstrap/`, keeping domain logic testable offline with zero I/O.

9. **`FAC-09` — Dual Enforcement (`.importlinter` + Architecture Tests):**
   Every library repository MUST enforce package boundaries using **both** `.importlinter` (`lint-imports`) and `tests/architecture/` (`pytest-archon` or AST checks) with explicit `INV-*` / `HEXA-*` IDs, plus a dedicated `tests/unit/test_*_facade.py` testing only root `__init__.py` imports.

10. **`FAC-10` — No Dead Template Stubs:**
    Remove unused scaffolding artifacts (such as unreferenced `adapters/driving/cli_health.py` stubs in library-only packages) unless exposed via a documented CLI or health endpoint.
