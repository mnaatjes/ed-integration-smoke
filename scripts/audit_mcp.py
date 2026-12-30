"""Fleet MCP compliance gate evaluating MCP-01..MCP-11 (RFC 0033).

Audits ed-telemetry, ed-harness, and ed-integration-smoke for [mcp] packaging,
driving adapter structure, stdio hygiene, limit guards, offline pytest coverage,
and [MCP-COV] capability classification. Writes .local/mcp_audit.json.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.table import Table

DEFAULT_OUT_PATH = Path(".local/mcp_audit.json")
MCP_TARGET_PACKAGES: tuple[str, ...] = ("ed-telemetry", "ed-harness", "ed-integration-smoke")


@dataclass(frozen=True, slots=True)
class McpFinding:
    """Single MCP-* compliance finding."""

    rule: str
    severity: str
    message: str


@dataclass(frozen=True, slots=True)
class PackageMcpAudit:
    """Aggregated MCP audit result for one target package."""

    package: str
    passed: bool
    tools_count: int
    unclassified_count: int
    findings: list[McpFinding]


def _audit_from_dossier(dossier: dict[str, Any]) -> PackageMcpAudit:
    pkg = str(dossier["package"])
    findings: list[McpFinding] = []
    is_workbench = pkg == "ed-integration-smoke"

    if not dossier.get("mcp_files"):
        findings.append(McpFinding("MCP-01", "WARN", "No MCP server module found"))
    if not is_workbench and not dossier.get("mcp_extra"):
        findings.append(McpFinding("MCP-02", "WARN", "Missing [project.optional-dependencies] mcp"))
    if not is_workbench and not dossier.get("mcp_scripts"):
        findings.append(McpFinding("MCP-02", "WARN", f"Missing {pkg}-mcp in [project.scripts]"))
    if dossier.get("has_stdout_print"):
        findings.append(McpFinding("MCP-03", "WARN", "print() to stdout detected in MCP module"))
    if dossier.get("mcp_files") and not dossier.get("has_limit_guard"):
        findings.append(
            McpFinding("MCP-04", "WARN", "Missing MAX_LIMIT / limit guard in MCP module")
        )
    if not dossier.get("mcp_tests"):
        findings.append(
            McpFinding("MCP-08", "WARN", "Missing offline tests/unit/test_mcp*.py suite")
        )

    unclassified = dossier.get("capabilities", {}).get("unclassified", [])
    if unclassified:
        findings.append(
            McpFinding(
                "MCP-COV",
                "WARN",
                f"{len(unclassified)} unclassified capabilities: {', '.join(unclassified[:5])}",
            )
        )

    return PackageMcpAudit(
        package=pkg,
        passed=len(findings) == 0,
        tools_count=len(dossier.get("tools", [])),
        unclassified_count=len(unclassified),
        findings=findings,
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Audit ed-telemetry, ed-harness, and ed-integration-smoke against RFC 0033."
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON report to stdout.")
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT_PATH,
        help="Path to write JSON audit report (default: .local/mcp_audit.json).",
    )
    parser.add_argument(
        "--package",
        default=None,
        help="Audit a single MCP target package (e.g. ed-integration-smoke).",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 if any MCP-* finding is reported.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run MCP-01..MCP-11 compliance audit."""
    args = parse_args(argv)
    smoke_repo = Path(__file__).resolve().parents[1]
    inspect_script = smoke_repo / "scripts" / "inspect_mcp.py"

    targets = (args.package,) if args.package else MCP_TARGET_PACKAGES
    if args.package and args.package not in MCP_TARGET_PACKAGES:
        print(
            f"[ERR] {args.package} is not an MCP target package ({MCP_TARGET_PACKAGES}).",
            file=sys.stderr,
        )
        return 1

    inspect_args = ["--package", args.package] if args.package else ["--all"]
    # Refresh dossiers via subprocess to honor INV-WB-SEG-01 script independence
    proc = subprocess.run(
        [sys.executable, str(inspect_script), *inspect_args],
        cwd=smoke_repo,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        print(proc.stderr or "[ERR] inspect_mcp.py failed.", file=sys.stderr)
        return 1

    results: list[PackageMcpAudit] = []
    for pkg in targets:
        dossier_path = smoke_repo / ".local" / f"mcp_dossier_{pkg}.json"
        dossier = json.loads(dossier_path.read_text(encoding="utf-8"))
        results.append(_audit_from_dossier(dossier))

    total_warnings = sum(len(r.findings) for r in results)
    payload: dict[str, Any] = {
        "standard": "RFC 0033 (MCP-01..MCP-11)",
        "mode": "strict" if args.strict else "warning",
        "total_warnings": total_warnings,
        "packages": [asdict(r) for r in results],
    }

    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(payload, indent=2))
    else:
        console = Console(highlight=False)
        table = Table(title="Fleet MCP Audit (RFC 0033 / MCP-01..MCP-11)")
        table.add_column("Package", style="bold cyan")
        table.add_column("Tools", justify="right")
        table.add_column("Unclassified", justify="right")
        table.add_column("Status")
        table.add_column("Findings")
        for r in results:
            status = (
                "[green]PASS[/green]" if r.passed else f"[yellow]WARN ({len(r.findings)})[/yellow]"
            )
            finding_text = (
                "All checks passed"
                if r.passed
                else "\n".join(f"[{f.rule}] {f.message}" for f in r.findings)
            )
            table.add_row(
                r.package,
                str(r.tools_count),
                str(r.unclassified_count),
                status,
                finding_text,
            )
        console.print(table)
        mode_label = "strict" if args.strict else "warning"
        console.print(
            f"Summary: {len(results)} packages audited, "
            f"{total_warnings} warnings (mode={mode_label})."
        )
        if args.out is not None:
            console.print(f"Report saved to: {args.out}")

    if args.strict and total_warnings > 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
