---
title: "ed-runtime (Incubator): Architecture Notes & Graduation Checklist"
tags: ["incubator", "ed-runtime", "hexagonal", "composition", "rfc-0009", "rfc-0042"]
created_at: "2027-01-02"
last_updated_at: "2027-01-02"
---

# `ed-runtime` (Incubator)

Incubated headless runtime package composing the `ed-*` Domain Pipeline (`ed-client-core`, `ed-event-client`, `ed-state-client`, `ed-models`, `ed-translator`, `ed-connector`) and supervising `ed-telemetry` as a Managed Sidecar (`RFC 0009`).

## 1. Architectural Tally

* **Architecture Style:** Hexagonal Architecture (Ports & Adapters) + `bootstrap/` Composition Root.
  * **Driving Side:** CLI (`RFC 0031`), Python Facade (`RFC 0030`, deferred to Phase 2), and optional read-only MCP (`RFC 0033`).
  * **Core / Application Layer:** Lifecycle orchestration and Domain Pipeline wiring (`event -> state -> translator -> connector`).
  * **Driven Ports & Adapters:** Pluggable `TelemetrySourcePort` (`ManagedSidecarAdapter`, `RemoteSseAdapter`, and test/prototype `ReplayAdapter`) and outbound `ConnectorDispatchPort`.
* **Phase 1 Policy (Spike & Exploration):** Do **not** lock in a formal `RFC 0030` facade class yet. Build the `bootstrap/` Composition Root and small use-case drivers first, then derive the facade API from empirical findings in `architecture/use-cases/README.md`.
* **Boundary Rule (`ADR 0036` / `ADR 0046`):** `incubator/ed_runtime/src/` must maintain **zero** runtime imports from `ed-harness`. Replay verification uses `ed-harness` only in `tests/` or `prototypes/` drivers per `RFC 0042`.

## 2. Fleet Auditor & Inspector Graduation Checklist

Before graduating `incubator/ed_runtime/` to its own standalone repository (`RFC 0009`), it must pass all fleet-wide checks in `scripts/`:

| Standard | Auditor (`scripts/audit_*.py`) | Inspector (`scripts/inspect_*.py`) | Target Gate |
| :--- | :--- | :--- | :--- |
| **`RFC 0030` (Facade & `ADR 0007` prefixes)** | `audit_facades.py` | `inspect_package_facade.py` | Phase 2 (after `UC-01`–`UC-05` stabilize) |
| **`RFC 0031` (CLI conventions)** | `audit_clis.py` | — | Phase 2 |
| **`RFC 0032` (Agent context & skills)** | `audit_agent_context.py` | `inspect_agent_context.py`, `inspect_package_skills.py` | Graduation |
| **`RFC 0033` (MCP contract, if exposed)** | `audit_mcp.py` | `inspect_mcp.py` | Graduation (optional) |
| **`RFC 0036`/`0039` (SDD invariants)** | `audit_sdd.py` | `inspect_sdd.py` | Graduation (if codegen used) |
| **`RFC 0035` (`uv` workspace & lockfile)** | `audit_uv.py` | `inspect_uv.py` | Graduation |

## 3. Use-Case Traceability

See [architecture/use-cases/README.md](architecture/use-cases/README.md) for the RUP Use-Case Specifications (`UC-01`–`UC-05`), `ed-harness` replay corpora, and empirical findings.
