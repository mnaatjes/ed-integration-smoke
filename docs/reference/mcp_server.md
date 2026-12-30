---
title: "ed-integration-smoke MCP Server Reference"
tags: ["mcp", "reference", "ed-integration-smoke", "rfc-0033"]
created_at: "2026-12-30"
last_updated_at: "2026-12-30"
---

# ed-integration-smoke MCP Server Reference

Read-only Model Context Protocol (MCP) server for the `ed-integration-smoke` integration workbench, compliant with `RFC 0033` (`MCP-01`–`MCP-11`).

## Entrypoint

```bash
.venv/bin/python scripts/mcp_server.py
```

Runs over `stdio` transport. All diagnostic logging is routed strictly to `stderr` (`stdout` carries JSON-RPC frames only).

## Exposed Read-Only Tools

| Tool | Parameters | Description |
| :--- | :--- | :--- |
| `get_smoke_status` | None | Returns availability and metadata for known `.local/` audit reports. |
| `list_local_artifacts` | `limit: int = 20` | Lists files under `.local/` bounded by `MAX_LIMIT = 100`. |
| `read_audit_report` | `report_name: str`, `limit: int = 20` | Reads a JSON audit report from `.local/` with limit clamping and field truncation. |

## Safety & Token-Budget Guards

- **Path Traversal Guard:** `report_name` must resolve inside `.local/`.
- **Limit Clamping:** `limit` is clamped to `[1, 100]` (`DEFAULT_LIMIT = 20`, `MAX_LIMIT = 100`).
- **Field Truncation:** String fields exceeding `2000` characters are truncated with `...[truncated]` and `truncated: true`.
- **Excluded Capabilities:** Mutating lifecycle commands (`cli:down`, `cli:export`, `cli:live`, `cli:replay`), unbounded streams (`cli:tail`), and skills are excluded in `CAPABILITY_MANIFEST`.
