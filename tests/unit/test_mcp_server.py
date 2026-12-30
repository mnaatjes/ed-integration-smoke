"""Offline unit tests for ed-integration-smoke MCP server (RFC 0033)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any, cast

import pytest
from mcp.server import MCPServer
from mcp.types import CallToolResult

from scripts.mcp_server import CAPABILITY_MANIFEST, MAX_LIMIT, create_mcp_server


def _call_json(server: MCPServer, name: str, args: dict[str, Any]) -> dict[str, Any]:
    res = asyncio.run(server.call_tool(name, args))
    assert isinstance(res, CallToolResult)
    assert not res.is_error
    assert res.structured_content is not None
    return cast(dict[str, Any], res.structured_content)


def test_mcp_server_tools_and_guards(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify tool discovery, report reading, clamping, truncation, and zero stdout."""
    local_dir = tmp_path / ".local"
    local_dir.mkdir()
    (local_dir / "mcp_audit.json").write_text(
        json.dumps({"summary": "ok", "long_blob": "z" * 2500}),
        encoding="utf-8",
    )

    server = create_mcp_server(workspace_root=tmp_path)

    tools = asyncio.run(server.list_tools())
    tool_names = {t.name for t in tools}
    assert {"get_smoke_status", "list_local_artifacts", "read_audit_report"} <= tool_names

    status_res = _call_json(server, "get_smoke_status", {})
    assert status_res["package"] == "ed-integration-smoke"
    assert "mcp_audit.json" in status_res["reports"]

    list_res = _call_json(server, "list_local_artifacts", {"limit": 999})
    assert list_res["limit"] == MAX_LIMIT
    assert list_res["count"] == 1

    read_res = _call_json(
        server, "read_audit_report", {"report_name": "mcp_audit.json", "limit": 999}
    )
    assert read_res["limit"] == MAX_LIMIT
    assert read_res["truncated"] is True

    assert "cli:status" in CAPABILITY_MANIFEST

    # MCP-03: Zero stdout writes during tool execution
    assert capsys.readouterr().out == ""
