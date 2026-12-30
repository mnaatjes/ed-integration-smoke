---
title: "RFC 0009: End-Product Application Composition Patterns (ed-telemetry & ed-* Fleet)"
tags: ["rfc", "architecture", "composition", "ed-telemetry", "sidecar", "ed-harness", "ed-integration-smoke"]
created_at: "2026-12-21"
last_updated_at: "2026-12-30"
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

## 1. Context & Problem Statement

With the core `ed-*` libraries (`ed-telemetry`, `ed-transport`, `ed-schema`, `ed-models`, `ed-client-core`, `ed-event-client`, `ed-state-client`, `ed-translator`, `ed-connector`, and `ed-harness`) in place, we need to decide how a formal, single-install end-product application (`ed-app`) composes `ed-telemetry` alongside the client and orchestration packages.

During development, running `ed-telemetry` on the game-host while running client or workbench code on a separate development host is convenient. In a shipped end-product, however, users expect a single deployable application without manually launching multiple processes or configuring IP/port pairs.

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
    subgraph Launcher["Single Application Launcher / Supervisor (ed-app)"]
        subgraph App["App Container (Core Functionality)"]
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

### 3.2 Responsibilities & Scope: App Container vs. Managed Sidecar

| Dimension | App Container (Core Functionality) | Managed Sidecar (Operational Functionality) |
| :--- | :--- | :--- |
| **Packages** | `ed-client-core`, `ed-event-client`, `ed-state-client`, `ed-models`, `ed-translator`, `ed-connector`, and optional `ed-harness[otel]`. | `ed-telemetry` (`v1.4.1+`). |
| **Primary Responsibility** | Domain state reduction, schema translation, third-party API orchestration, user interface, and optional harness diagnostics/analyzers. | OS-specific journal discovery, filesystem watching, SQLite WAL event persistence, single-instance lockfile, and HTTP/SSE serving. |
| **Lifecycle Owner** | Primary user-facing process (entry point). | Automatically provisioned, started, restarted on crash, stopped on exit, and updated by the app launcher (or OS service on remote game-host in dev). |
| **Network Boundary** | Consumes HTTP/SSE via `ed-transport`; dispatches outbound HTTPS to third-party APIs via `ed-connector`. | Binds `127.0.0.1` loopback in shipped mode (zero auth friction) or LAN with API key auth in remote dev mode. |
| **Out of Scope** | Direct OS journal file polling, file-handle locking, Wine/Windows path discovery. | Domain state reduction, third-party API credentials/envelopes, UI rendering. |

### 3.3 How `ed-app` Ships `ed-telemetry`

`ed-app` ships with a pinned version of `ed-telemetry` so that single-host users require zero manual setup and protocol compatibility is guaranteed across releases.

| Distribution Format | How `ed-telemetry` Is Included | How `ed-app` Spawns It |
| :--- | :--- | :--- |
| **Python package (`uv` / `pip`)** | Pinned runtime dependency in `ed-app`'s `pyproject.toml` (e.g., `ed-telemetry>=1.4.1,<2.0`). | `subprocess.Popen([sys.executable, "-m", "ed_telemetry", ...])` |
| **Standalone desktop bundle** | Bundled executable packaged alongside `ed-app`. | `subprocess.Popen([bundled_ed_telemetry_path, ...])` |

**Runtime Supervision Flow (`bootstrap/sidecar.py`):**

1. **`--telemetry-url` omitted (Shipped / Single-Host):** `ed-app` spawns its pinned `ed-telemetry` bound to `127.0.0.1`, polls `/api/v1/system/health` until ready, connects `ed-event-client` / `ed-state-client`, and terminates the child process cleanly on shutdown.
2. **`--telemetry-url` provided (Dev / Two-Host):** `ed-app` skips sidecar spawning and connects directly to the specified remote game-host URL.
3. **Existing local `ed-telemetry` instance:** Because `ed-telemetry` enforces a single-instance lockfile, `ed-app` either attaches to an already-running local instance or binds an ephemeral loopback port.

## 4. Resolved Topology & Open Questions

* **Repository boundary (Resolved by ADR 0021, ADR 0036, ADR 0046):** `ed-integration-smoke` is strictly the integration, smoke, and analytics workbench. The formal end-product `ed-app` must live in its own dedicated application repository rather than evolving out of `ed-integration-smoke`.
* **Fleet standards compliance:** When `ed-app` is scaffolded, its CLI, Agent & LLM context (`GEMINI.md`, `AGENTS.md`, `.agents/`), and optional read-only MCP surface must conform to `RFC 0030`–`RFC 0033`.
* **Open Question:** Should the managed sidecar bind an ephemeral loopback port (`127.0.0.1:0`) discovered via stdout/IPC, or a configurable default port (`127.0.0.1:8080`)?
