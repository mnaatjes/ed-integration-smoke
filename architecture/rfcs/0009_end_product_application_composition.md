---
title: "RFC 0009: End-Product Application Composition Patterns (ed-telemetry & ed-* Fleet)"
tags: ["rfc", "architecture", "composition", "ed-telemetry", "sidecar", "ed-harness", "ed-integration-smoke"]
created_at: "2026-12-21"
last_updated_at: "2027-01-02"
status: "draft"
---

# RFC 0009: End-Product Application Composition Patterns (`ed-telemetry` & `ed-*` Fleet)

* **References:**
  * `architecture/adr/0021_repository_taxonomy_incubator_and_apps_topology.md`
  * `architecture/adr/0036_workbench_directory_topology_and_legacy_cleanup.md`
  * `architecture/adr/0046_workbench_directory_boundaries_and_enforcement.md`
  * `architecture/adr/0051_decouple_ed_monitor_probes_rules.md`
  * `architecture/rfcs/0030_fleet_facade_standards_and_invariants.md`
  * `architecture/rfcs/0031_fleet_cli_standards_and_conventions.md`
  * `architecture/rfcs/0032_fleet_agent_context_standards.md`
  * `architecture/rfcs/0033_fleet_mcp_standards_and_contracts.md`
  * `architecture/rfcs/0042_use_case_prototyping_and_replay_procedure.md`

## 1. Context & Problem Statement

With the core `ed-*` libraries (`ed-telemetry`, `ed-transport`, `ed-schema`, `ed-models`, `ed-client-core`, `ed-event-client`, `ed-state-client`, `ed-translator`, `ed-connector`, and `ed-harness`) in place, we need to decide how a consolidated, single-install headless runtime (`ed-runtime`) composes `ed-telemetry` alongside the client and orchestration packages without creating a redundant `ed-sdk` wrapper layer.

End-user UI applications (such as a TUI dashboard, desktop GUI, or Stellar Navigator) will consume `ed-runtime` rather than wiring the individual `ed-*` packages and sidecar lifecycle themselves. During development, running `ed-telemetry` on the game-host while running client or workbench code on a separate development host is convenient. In a shipped runtime, however, users expect a single deployable package without manually launching multiple processes or configuring IP/port pairs.

## 2. Considered Application Composition Options

| Pattern | How `ed-telemetry` Runs | End-User UX | Remote Dev Ergonomics | Trade-Offs |
| :--- | :--- | :--- | :--- | :--- |
| **Option 1: In-Process Library** | Imported directly into the application's Python process; events flow over an in-memory queue. | **Cleanest:** 1 process, 0 open ports, lowest memory/CPU footprint. | **Poor:** Cannot attach to a remote game-host without adding a separate network adapter. | UI or worker crash also terminates journal tailing. |
| **Option 2: Managed Sidecar** *(Recommended)* | Single application launcher spawns and supervises `ed-telemetry` as a local child process on `127.0.0.1` (auto-started and auto-stopped). | **Single app:** User launches one executable; no manual server setup. | **100% parity:** Pass `--telemetry-url http://<game-host>:8080` in dev to skip spawning the sidecar and attach remotely. | Uses loopback HTTP/SSE (negligible overhead); requires clean child-process lifecycle supervision. |
| **Option 3: Dual-Mode `TelemetrySourcePort`** | Application consumes a `TelemetrySourcePort` with `InProcessAdapter` (shipped default) and `RemoteSseAdapter` (dev `--telemetry-url` flag). | **Single process, 0 local ports** in shipped app. | **Good:** Switch to remote `ed-telemetry` via CLI flag. | Two source adapters to maintain and test. |

## 3. Recommendation

* **Adopt Option 2 (Managed Sidecar)** as the default end-product composition:
  1. Shipped users interact with a single installable application that automatically supervises a local `127.0.0.1` `ed-telemetry` sidecar.
  2. Developers pass `--telemetry-url` (or `ED_TELEMETRY_URL`) to bypass sidecar startup and attach to a remote game-host using the exact same `ed-transport` SSE pipeline.
  3. Fault isolation is preserved between journal tailing (`ed-telemetry`) and downstream state, UI, and connector workers.
* **Fallback to Option 3 (Dual-Mode Port)** only if a hard distribution constraint forbids binding a `127.0.0.1` loopback port.

### 3.1 Managed Sidecar Architecture Model

```mermaid
flowchart LR
    subgraph Launcher["Sidecar Supervisor & Composition Root (ed-runtime)"]
        subgraph App["Domain Pipeline (SDK Libraries)"]
            CC["ed-client-core"]
            EC["ed-event-client"]
            SC["ed-state-client"]
            TR["ed-translator"]
            CN["ed-connector"]
            HAR["ed-harness (Optional Diagnostics / OTLP)"]
            CC --> EC --> SC --> TR --> CN
            SC -.-> HAR
        end
        subgraph Sidecar["Managed Sidecar (Operational Functionality)"]
            TEL["ed-telemetry (Watcher, SQLite WAL, Lockfile, HTTP/SSE)"]
        end
    end

    FS["Game Journal & Status Files"] --> TEL
    TEL -- "HTTP/SSE (127.0.0.1 or --telemetry-url)" --> EC
    CN -- "ed-transport (HTTPS)" --> APIs["EDDN / Inara / Spansh / EDSM / CAPI"]
```

### 3.2 Responsibilities & Scope: Domain Pipeline vs. Managed Sidecar

| Dimension | Domain Pipeline (SDK Libraries) | Managed Sidecar (Operational Functionality) |
| :--- | :--- | :--- |
| **Packages** | `ed-client-core`, `ed-event-client`, `ed-state-client`, `ed-models`, `ed-translator`, `ed-connector`, and optional `ed-harness[otel]`. | `ed-telemetry` (`v1.4.1+`). |
| **Primary Responsibility** | Domain state reduction, schema translation, third-party API orchestration, and exposing a unified Python facade (`RFC 0030`) + CLI (`RFC 0031`) for downstream UIs. | OS-specific journal discovery, filesystem watching, SQLite WAL event persistence, single-instance lockfile, and HTTP/SSE serving. |
| **Lifecycle Owner** | Primary runtime process (`ed-runtime` Composition Root). | Automatically provisioned, started, restarted on crash, stopped on exit, and updated by the `ed-runtime` Sidecar Supervisor (or OS service on remote game-host in dev). |
| **Network Boundary** | Consumes HTTP/SSE via `ed-transport`; dispatches outbound HTTPS to third-party APIs via `ed-connector`. | Binds `127.0.0.1` loopback in shipped mode (zero auth friction) or LAN with API key auth in remote dev mode. |
| **Out of Scope** | Direct OS journal file polling, file-handle locking, Wine/Windows path discovery, end-user UI rendering. | Domain state reduction, third-party API credentials/envelopes, UI rendering. |

### 3.3 How `ed-runtime` Ships `ed-telemetry`

`ed-runtime` ships with a pinned version of `ed-telemetry` so that single-host users require zero manual setup and protocol compatibility is guaranteed across releases.

| Distribution Format | How `ed-telemetry` Is Included | How `ed-runtime` Spawns It |
| :--- | :--- | :--- |
| **Python package (`uv` / `pip`)** | Pinned runtime dependency in `ed-runtime`'s `pyproject.toml` (e.g., `ed-telemetry>=1.4.1,<2.0`). | `subprocess.Popen([sys.executable, "-m", "ed_telemetry", ...])` |
| **Standalone desktop bundle** | Bundled executable packaged alongside a downstream UI app embedding `ed-runtime`. | `subprocess.Popen([bundled_ed_telemetry_path, ...])` |

**Runtime Supervision Flow (`bootstrap/sidecar.py`):**

1. **`--telemetry-url` omitted (Shipped / Single-Host):** `ed-runtime` spawns its pinned `ed-telemetry` bound to `127.0.0.1`, polls `/api/v1/system/health` until ready, connects `ed-event-client` / `ed-state-client`, and terminates the child process cleanly on shutdown.
2. **`--telemetry-url` provided (Dev / Two-Host):** `ed-runtime` skips sidecar spawning and connects directly to the specified remote game-host URL.
3. **Existing local `ed-telemetry` instance:** Because `ed-telemetry` enforces a single-instance lockfile, `ed-runtime` either attaches to an already-running local instance or binds an ephemeral loopback port.

## 4. Resolved Topology, Prototyping Plan & Open Questions

* **Repository boundary (Resolved by ADR 0021, ADR 0036, ADR 0046):** `ed-integration-smoke` is strictly the integration, smoke, and analytics workbench. The graduated `ed-runtime` package must live in its own dedicated repository rather than evolving permanently inside `ed-integration-smoke`.
* **Prototyping & graduation path (ADR 0036 & RFC 0042):** Before extracting a standalone `ed-runtime` repository, we will prototype `ed-runtime` inside `incubator/ed_runtime/` in `ed-integration-smoke` (with zero `ed-harness` runtime coupling inside `incubator/ed_runtime/src/`) and validate concrete use-cases against `ed-harness` replay corpora following `RFC 0042`. Once the facade and lifecycle contracts stabilize, `incubator/ed_runtime/` graduates to its own repository.
* **Fleet standards compliance:** When `ed-runtime` is scaffolded/graduated, its Python facade, CLI, Agent & LLM context (`GEMINI.md`, `AGENTS.md`, `.agents/`), and optional read-only MCP surface must conform to `RFC 0030`–`RFC 0033`.
* **Open Question:** Should the managed sidecar bind an ephemeral loopback port (`127.0.0.1:0`) discovered via stdout/IPC, or a configurable default port (`127.0.0.1:8080`)?
