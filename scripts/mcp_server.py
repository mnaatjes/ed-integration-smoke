"""Read-only MCP server for ed-integration-smoke workbench (RFC 0033 / MCP-01..MCP-11)."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Any

from mcp.server import MCPServer

DEFAULT_LIMIT = 20
MAX_LIMIT = 100
MAX_FIELD_CHARS = 2000

CAPABILITY_MANIFEST = {
    "cli:status": "exposed:get_smoke_status",
    "cli:down": "excluded:mutating_lifecycle",
    "cli:export": "excluded:mutating_lifecycle",
    "cli:live": "excluded:mutating_lifecycle",
    "cli:replay": "excluded:mutating_lifecycle",
    "cli:tail": "excluded:unbounded_stream",
    "skill:regenerate-reference-data": "excluded:mutating_lifecycle",
    "skill:run-smoke-session": "excluded:mutating_lifecycle",
    "skill:typer": "excluded:internal_reference",
}


def _configure_stderr_logging() -> None:
    """Route all MCP adapter logging strictly to stderr (MCP-03)."""
    handler = logging.StreamHandler(sys.stderr)
    logging.getLogger("ed_integration_smoke.mcp").handlers = [handler]


def _clamp_limit(limit: int) -> int:
    if limit < 1:
        return 1
    return min(limit, MAX_LIMIT)


def _truncate_value(val: Any) -> tuple[Any, bool]:
    if isinstance(val, str) and len(val) > MAX_FIELD_CHARS:
        return val[:MAX_FIELD_CHARS] + "...[truncated]", True
    if isinstance(val, dict):
        truncated = False
        out: dict[str, Any] = {}
        for k, v in val.items():
            tv, was_t = _truncate_value(v)
            out[str(k)] = tv
            truncated = truncated or was_t
        return out, truncated
    if isinstance(val, list | tuple):
        truncated = False
        items: list[Any] = []
        for item in val:
            tv, was_t = _truncate_value(item)
            items.append(tv)
            truncated = truncated or was_t
        return items, truncated
    return val, False


def create_mcp_server(*, workspace_root: Path | None = None) -> MCPServer:
    """Build the read-only MCPServer for ed-integration-smoke."""
    _configure_stderr_logging()
    root = (workspace_root or Path.cwd()).resolve()
    local_dir = (root / ".local").resolve()
    mcp = MCPServer("ed-integration-smoke")

    @mcp.tool()
    def get_smoke_status() -> dict[str, Any]:
        """Return read-only status of .local/ audit and smoke artifacts."""
        known_reports = (
            "mcp_audit.json",
            "cli_audit_dossier.json",
            "agent_context_audit.json",
            "fleet_versions.json",
        )
        available: dict[str, dict[str, Any]] = {}
        for name in known_reports:
            path = local_dir / name
            if path.is_file():
                stat = path.stat()
                available[name] = {
                    "size_bytes": stat.st_size,
                    "mtime": stat.st_mtime,
                }
        return {
            "package": "ed-integration-smoke",
            "local_dir_exists": local_dir.is_dir(),
            "reports": available,
        }

    @mcp.tool()
    def list_local_artifacts(limit: int = DEFAULT_LIMIT) -> dict[str, Any]:
        """List files in .local/ bounded by MAX_LIMIT."""
        clamped = _clamp_limit(limit)
        if not local_dir.is_dir():
            return {"count": 0, "limit": clamped, "files": []}

        files: list[dict[str, Any]] = []
        for path in sorted(local_dir.iterdir()):
            if not path.is_file():
                continue
            stat = path.stat()
            files.append(
                {
                    "name": path.name,
                    "size_bytes": stat.st_size,
                    "mtime": stat.st_mtime,
                }
            )
            if len(files) >= clamped:
                break

        return {"count": len(files), "limit": clamped, "files": files}

    @mcp.tool()
    def read_audit_report(report_name: str, limit: int = DEFAULT_LIMIT) -> dict[str, Any]:
        """Read a JSON audit report from .local/ with limit and field truncation."""
        clamped = _clamp_limit(limit)
        target = (local_dir / report_name).resolve()
        if target != local_dir and local_dir not in target.parents:
            raise ValueError("report_name must resolve inside .local/")
        if not target.is_file():
            raise ValueError(f"Report not found: {report_name}")

        raw_data = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(raw_data, list):
            raw_data = raw_data[:clamped]
        truncated_data, was_t = _truncate_value(raw_data)
        return {
            "report": report_name,
            "limit": clamped,
            "truncated": was_t,
            "data": truncated_data,
        }

    return mcp


def main() -> None:
    """Run the ed-integration-smoke read-only MCP server over stdio."""
    server = create_mcp_server()
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
