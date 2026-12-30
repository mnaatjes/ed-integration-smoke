---
title: "RFC 0033: Fleet MCP Standards, Tool Contracts, Testing, and Governance"
tags: ["rfc", "mcp", "invariants", "security", "testing", "standards", "fleet"]
created_at: "2026-12-30"
last_updated_at: "2026-12-30"
---

# RFC 0033: Fleet MCP Standards, Tool Contracts, Testing, and Governance

* **Status:** Draft
* **Date:** 2026-12-30
* **Author:** `@mnaatjes`
* **References:**
  * `architecture/rfcs/0030_fleet_facade_standards_and_invariants.md`
  * `architecture/rfcs/0031_fleet_cli_standards_and_conventions.md`
  * `architecture/rfcs/0032_fleet_agent_context_standards.md`
  * `https://modelcontextprotocol.io/`

---

## 1. Context and Scope

With Python facades (`RFC 0030`), CLIs (`RFC 0031`), and Agent & LLM Context (`RFC 0032`) standardized across the `ed-*` fleet, the final integration layer is **Model Context Protocol (MCP)** exposure for AI assistants.

### Target Packages vs. Non-Targets

| Package | Expose MCP? | Role & Rationale |
| :--- | :--- | :--- |
| **`ed-telemetry`** | **Yes (Primary)** | Live daemon owning HTTP/SSE state, SQLite history, game status, and diagnostic logs. |
| **`ed-harness`** | **Yes (Optional)** | Capture/replay/export supervisor (`[mcp]` extra) for offline replay and bundle inspection. |
| **`ed-integration-smoke`** | **Yes (Workbench)** | Control plane (`scripts/mcp_server.py`) for session status, bounded replay, and `.local/reports/` inspection. |
| **Pure Libraries (9 repos)** | **No** | `ed-models`, `ed-schema`, `ed-transport`, `ed-client-core`, `ed-event-client`, `ed-state-client`, `ed-translator`, `ed-connector`, `ed-fleet-client` are SDK building blocks and MUST NOT expose standalone MCP servers. |

---

## 2. Python MCP SDK & Tooling Stack

* **Primary SDK:** Official Python MCP SDK (`mcp` on PyPI, using `mcp.server.fastmcp.FastMCP`).
* **Packaging:** Installed strictly as an optional extra (`[project.optional-dependencies] mcp = ["mcp>=1.2.0"]`) in `ed-telemetry` and `ed-harness`, keeping core library installs (`dependencies = []`) lightweight and preserving `INV-HAR-WHEEL-01` / `ADR 0024`.
* **Optional Development & Inspection Tooling:**
  * **MCP Inspector** (`npx @modelcontextprotocol/inspector`): Interactive browser/CLI debugger for inspecting tool schemas, prompts, and live `stdio` tool calls.
  * **In-Memory `pytest` Client:** `mcp.client.Client(server)` (SDK v2.x) or `mcp.shared.memory.create_connected_server_and_client_session(server)` (SDK v1.x) for offline, zero-socket unit tests.

---

## 3. Enumerated Fleet MCP Standards (`MCP-01`–`MCP-10`)

### 3.1 Architecture & Packaging (`MCP-01`–`MCP-03`)

1. **`MCP-01` — Thin Driving Adapter Wrapping Ports/Facades:**
   MCP servers MUST live in `src/<pkg>/adapters/driving/mcp/` (or `scripts/mcp_server.py` in `ed-integration-smoke`) and delegate exclusively to existing driving ports or root facades (`FAC-01`). Never duplicate domain or SQLite/HTTP logic inside MCP handlers.

2. **`MCP-02` — Optional `[mcp]` Extra & Entrypoint Naming:**
   Library/daemon packages MUST declare `mcp` under `[project.optional-dependencies] mcp = [...]` and expose a dedicated script entrypoint `ed-<pkg>-mcp` (e.g., `ed-telemetry-mcp`, `ed-harness-mcp`) under `[project.scripts]`.

3. **`MCP-03` — Strict `stdio` Hygiene (`stderr`-Only Logging):**
   Over `stdio` transport, `stdout` is reserved exclusively for JSON-RPC frames. MCP server modules MUST never call `print()` to `stdout` and MUST configure all logging/diagnostics to write strictly to `sys.stderr` or rotating log files.

### 3.2 Token Budget Defaults & Enforcement (`MCP-04`–`MCP-05`)

4. **`MCP-04` — Hard Query & Payload Caps:**
   Every list/query tool (`events`, `logs`, `findings`, `envelopes`) MUST enforce:
   * Default `limit`: `20` items (maximum allowed `limit`: `100`; clamp or raise `ValueError` above `100`).
   * String/payload truncation: Cap individual payload fields at `2,000` characters and total response size at `~16 KB` (~4,000 tokens), appending `"truncated": true` metadata when clipped.

5. **`MCP-05` — Summary-First Projection:**
   Tools returning large histories or analyzer reports MUST return compact summary fields (`count`, `status`, `summary`, `latest_ts`) by default rather than dumping full raw JSONL lines or stack traces unless explicitly requested with bounded pagination.

### 3.3 Safety, Read-Only Boundaries & Secrets (`MCP-06`–`MCP-07`)

6. **`MCP-06` — Read-Only by Default & Bounded Execution:**
   Initial MCP toolsets MUST be read-only (`status`, `get_game_status`, `query_events`, `query_logs`, `get_report_summary`) or strictly bounded (`replay` with mandatory `max_events <= 500` and timeout). Destructive or unbounded lifecycle commands (`auth keygen`, `db vacuum`, `db prune`, unbounded `serve`) MUST NOT be exposed via MCP without explicit human-confirmation gating.

7. **`MCP-07` — Zero Secrets in Tool Schemas or Responses:**
   MCP tools MUST never accept or return raw API keys, bearer tokens, credentials file paths, or `.env` secrets. Authentication to `ed-telemetry` MUST be resolved server-side via environment variables (`ED_TELEMETRY_API_KEY`) or local credentials stores and redacted in any error output.

### 3.4 Testing, CI & Fleet Governance (`MCP-08`–`MCP-11`)

8. **`MCP-08` — Offline In-Memory `pytest` Suite (`tests/unit/test_mcp_server.py`):**
   Every package exposing an MCP server MUST ship offline `pytest` tests verifying:
   * **Tool Discovery:** `list_tools()` exposes expected tool names, docstrings, and valid JSON schemas.
   * **Contract Execution:** Every tool runs against fake/in-memory driving ports (`_FakeTelemetryPort`) with zero network calls or running daemons.
   * **Token & Safety Guards:** Oversized `limit` values are clamped/rejected (`MCP-04`), secrets are redacted (`MCP-07`), and `capsys.readouterr().out` is empty during tool execution (`MCP-03`).

9. **`MCP-09` — CI & Pre-Commit Integration:**
   Package CI workflows MUST install `.[dev,mcp]` (or `uv sync --extra dev --extra mcp`), run `pytest` on `tests/unit/test_mcp_server.py`, and enforce `.importlinter` boundaries ensuring `core/` never imports `mcp`.

10. **`MCP-10` — Centralized Fleet Audit & Dossier (`audit_mcp.py` + `inspect_mcp.py`):**
    `ed-integration-smoke` MUST provide:
    * `scripts/inspect_mcp.py`: Scans `ed-telemetry`, `ed-harness`, and `ed-integration-smoke` for `[mcp]` extras, `ed-*-mcp` entrypoints, registered tools/schemas, limit caps, and `test_mcp_*.py` coverage into `.local/mcp_dossier_<pkg>.json`.
    * `scripts/audit_mcp.py`: Validates `MCP-01`–`MCP-09` and `MCP-11` across those 3 packages, prints a Rich summary table (`PASS`/`WARN`), and supports `--strict` (exit `1`) for CI gating.

11. **`MCP-11` — Deterministic Capability Coverage (`[MCP-COV]`):**
    To prevent silent omissions, `scripts/inspect_mcp.py` MUST aggregate all discovered driving ports (`src/<pkg>/core/ports/driving/` + `.local/facade_dossier_<pkg>.json`), CLI subcommands (`.local/cli_audit_dossier.json`), and skills (`.local/skills_dossier_<pkg>.json`). Every capability MUST be explicitly classified in `.local/mcp_dossier_<pkg>.json` (and the adapter manifest) as either `exposed` (mapped to an `@mcp.tool()`) or `excluded` with an explicit reason (`mutating_lifecycle`, `secret_handling`, `destructive`, `unbounded_stream`). `scripts/audit_mcp.py` MUST fail `--strict` with `[MCP-COV]` if any discovered capability is unclassified.

---

## 4. Planned Tool Contracts (Initial Read-Only Surface)

| Package | Entrypoint | Initial Tools | Backing Port / Surface |
| :--- | :--- | :--- | :--- |
| **`ed-telemetry`** | `ed-telemetry-mcp` | `get_watcher_status`, `get_game_status`, `query_events`, `query_logs` | `GetWatcherStatusPort`, `GetLatestGameStatusPort`, `FindTelemetryEventsPort`, `GetDiagnosticLogsPort` |
| **`ed-harness`** | `ed-harness-mcp` | `inspect_capture_summary`, `list_bundle_calculators`, `run_bounded_replay` | `iter_envelopes`, `export_corpus_bundle`, `open_replay` |
| **`ed-integration-smoke`** | `.venv/bin/python scripts/mcp_server.py` | `get_session_status`, `get_latest_reports`, `run_fleet_health_checks` | `scripts/session.py` (`status`), `.local/reports/`, `audit_*` scripts |

---

## 5. Next Steps

1. Merge `RFC 0033` and implement `scripts/inspect_mcp.py` + `scripts/audit_mcp.py` in `ed-integration-smoke` (warning mode baseline).
2. Implement `ed-telemetry` MCP adapter (`v1.4.0`), `ed-harness` MCP adapter (`v0.10.0`), and `ed-integration-smoke` workbench MCP server with offline `pytest` suites.
3. Enable `scripts/audit_mcp.py --strict` in CI.
