---
title: "RFC 0009: End-Product Application Composition Patterns (ed-telemetry & ed-* Fleet)"
tags: ["rfc", "architecture", "composition", "ed-telemetry", "sidecar", "ed-integration-smoke"]
created_at: "2026-12-21"
last_updated_at: "2026-12-21"
status: "draft"
---

# RFC 0009: End-Product Application Composition Patterns (`ed-telemetry` & `ed-*` Fleet)

## 1. Context & Problem Statement

With the core `ed-*` libraries (`ed-telemetry`, `ed-event-client`, `ed-state-client`, `ed-models`, `ed-translator`, `ed-transport`, `ed-connector`) in place, we need to decide how a formal, single-install end-product application composes `ed-telemetry` alongside the client/orchestration packages.

During development, running `ed-telemetry` on the game-host while running client code on a separate development host is highly convenient. In a shipped end-product, however, users expect a single deployable application without manually launching multiple processes or configuring IP/port pairs.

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
  3. Fault isolation is preserved between journal tailing (`ed-telemetry`) and downstream UI/connector workers.
* **Fallback to Option 3 (Dual-Mode Port)** only if a hard distribution constraint forbids binding a `127.0.0.1` loopback port.

### 3.1 Managed Sidecar Architecture Model

```mermaid
flowchart LR
    subgraph Launcher["Single Application Launcher / Supervisor"]
        subgraph App["App Container (Core Functionality)"]
            EC["ed-event-client"]
            SC["ed-state-client"]
            TR["ed-translator"]
            CN["ed-connector"]
            UI["ed-ui / Calculators"]
            EC --> SC --> TR --> CN
            SC --> UI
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
| **Packages** | `ed-event-client`, `ed-state-client`, `ed-models`, `ed-translator`, `ed-connector`, `ed-ui`, analytics/calculators. | `ed-telemetry` (`v1.2.2+`). |
| **Primary Responsibility** | Domain state reduction, schema translation, third-party API orchestration, user interface, and analytics. | OS-specific journal discovery, filesystem watching, SQLite WAL event persistence, single-instance lockfile, and HTTP/SSE serving. |
| **Lifecycle Owner** | Primary user-facing process (entry point). | Automatically provisioned, started, restarted on crash, stopped on exit, and updated by the app launcher (or OS service on remote game-host in dev). |
| **Network Boundary** | Consumes HTTP/SSE via `ed-transport`; dispatches outbound HTTPS to third-party APIs via `ed-connector`. | Binds `127.0.0.1` loopback in shipped mode (zero auth friction) or LAN with API key auth (ADR 0032) in remote dev mode. |
| **Out of Scope** | Direct OS journal file polling, file-handle locking, Wine/Windows path discovery. | Domain state reduction, third-party API credentials/envelopes, UI rendering. |

## 4. Open Questions for Review

1. Should the managed sidecar bind an ephemeral loopback port (`127.0.0.1:0`) discovered via stdout/IPC, or a configurable default port (`127.0.0.1:8080`)?
2. Should the formal orchestrator live in a new repository (for example, `ed-app` / `ed-daemon`) or evolve directly out of `ed-integration-smoke`?
