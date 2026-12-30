"""Stage 1 MCP Scanner: Inspect MCP readiness and capability coverage (RFC 0033).

Scans ed-telemetry, ed-harness, and ed-integration-smoke for [mcp] extras,
ed-*-mcp entrypoints, driving/mcp/ adapters, @mcp.tool() handlers,
CAPABILITY_MANIFEST coverage (exposed vs. excluded), and test_mcp*.py suites,
writing .local/mcp_dossier_<pkg>.json.
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
import tomllib
from pathlib import Path
from typing import Any

DEFAULT_OUT_DIR = Path(".local")
MCP_TARGET_PACKAGES: tuple[str, ...] = ("ed-telemetry", "ed-harness", "ed-integration-smoke")


def _extract_driving_ports(repo: Path) -> list[str]:
    ports_dir = repo / "src" / repo.name.replace("-", "_") / "core" / "ports" / "driving"
    if not ports_dir.is_dir():
        return []
    ports: list[str] = []
    for py_file in sorted(ports_dir.glob("*.py")):
        try:
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        except Exception:
            continue
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name.endswith("Port"):
                ports.append(node.name)
    return sorted(set(ports))


def _load_cli_subcommands(pkg: str, smoke_repo: Path) -> list[str]:
    cli_dossier = smoke_repo / ".local" / "cli_audit_dossier.json"
    if not cli_dossier.is_file():
        return []
    try:
        data = json.loads(cli_dossier.read_text(encoding="utf-8"))
        for entry in data.get("packages", []):
            if entry.get("package") == pkg:
                return list(entry.get("docs_audit", {}).get("subcommands", []))
    except Exception:
        return []
    return []


def _extract_skills(repo: Path) -> list[str]:
    skills_dir = repo / ".agents" / "skills"
    if not skills_dir.is_dir():
        return []
    return sorted(d.name for d in skills_dir.iterdir() if d.is_dir() and d.name != "verify-all")


def _find_mcp_files(repo: Path) -> list[Path]:
    pkg_mod = repo.name.replace("-", "_")
    candidates: list[Path] = []
    mcp_dir = repo / "src" / pkg_mod / "adapters" / "driving" / "mcp"
    if mcp_dir.is_dir():
        candidates.extend(sorted(mcp_dir.rglob("*.py")))
    mcp_flat = repo / "src" / pkg_mod / "adapters" / "driving" / "mcp_server.py"
    if mcp_flat.is_file():
        candidates.append(mcp_flat)
    wb_server = repo / "scripts" / "mcp_server.py"
    if wb_server.is_file():
        candidates.append(wb_server)
    return [p for p in candidates if "__pycache__" not in p.parts]


def _inspect_mcp_sources(files: list[Path]) -> dict[str, Any]:
    tools: list[str] = []
    has_print = False
    has_limit_guard = False
    manifest_entries: dict[str, str] = {}

    for py_path in files:
        text = py_path.read_text(encoding="utf-8", errors="replace")
        if "MAX_LIMIT" in text or "limit" in text and ("min(" in text or "<=" in text):
            has_limit_guard = True
        try:
            tree = ast.parse(text, filename=str(py_path))
        except Exception:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                if node.func.id == "print":
                    # Allow print(..., file=sys.stderr) only
                    stderr_kw = any(
                        kw.arg == "file"
                        and isinstance(kw.value, ast.Attribute)
                        and kw.value.attr == "stderr"
                        for kw in node.keywords
                    )
                    if not stderr_kw:
                        has_print = True
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for dec in node.decorator_list:
                    if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute):
                        if dec.func.attr == "tool":
                            tools.append(node.name)
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "CAPABILITY_MANIFEST":
                        if isinstance(node.value, ast.Dict):
                            for k, v in zip(node.value.keys, node.value.values, strict=False):
                                if (
                                    isinstance(k, ast.Constant)
                                    and isinstance(k.value, str)
                                    and isinstance(v, ast.Constant)
                                    and isinstance(v.value, str)
                                ):
                                    manifest_entries[k.value] = v.value

    return {
        "tools": sorted(set(tools)),
        "has_stdout_print": has_print,
        "has_limit_guard": has_limit_guard,
        "manifest": manifest_entries,
    }


def _scan_package(repo: Path, smoke_repo: Path) -> dict[str, Any]:
    data = tomllib.loads((repo / "pyproject.toml").read_text(encoding="utf-8"))
    proj = data.get("project", {})
    opt_deps = proj.get("optional-dependencies", {})
    scripts = proj.get("scripts", {})

    mcp_extra = [str(d) for d in opt_deps.get("mcp", [])]
    mcp_scripts = {str(k): str(v) for k, v in scripts.items() if "mcp" in k.lower()}
    mcp_files = _find_mcp_files(repo)
    mcp_code = _inspect_mcp_sources(mcp_files)

    tests_dir = repo / "tests"
    mcp_tests = (
        [str(p.relative_to(repo)) for p in sorted(tests_dir.rglob("test_mcp*.py"))]
        if tests_dir.is_dir()
        else []
    )

    ports = _extract_driving_ports(repo)
    cli_cmds = _load_cli_subcommands(repo.name, smoke_repo)
    skills = _extract_skills(repo)
    all_caps = sorted(set(ports + [f"cli:{c}" for c in cli_cmds] + [f"skill:{s}" for s in skills]))
    manifest = mcp_code["manifest"]
    unclassified = [c for c in all_caps if c not in manifest]

    return {
        "package": repo.name,
        "mcp_extra": mcp_extra,
        "mcp_scripts": mcp_scripts,
        "mcp_files": [str(p.relative_to(repo)) for p in mcp_files],
        "tools": mcp_code["tools"],
        "has_stdout_print": mcp_code["has_stdout_print"],
        "has_limit_guard": mcp_code["has_limit_guard"],
        "mcp_tests": mcp_tests,
        "capabilities": {
            "driving_ports": ports,
            "cli_subcommands": cli_cmds,
            "skills": skills,
            "manifest": manifest,
            "unclassified": unclassified,
        },
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Inspect MCP server readiness and capability coverage (RFC 0033)."
    )
    parser.add_argument("--package", default=None, help="Inspect a single target package.")
    parser.add_argument("--all", action="store_true", help="Inspect all 3 MCP target packages.")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="Output directory for mcp_dossier_<pkg>.json (default: .local).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run MCP capability and readiness scan."""
    args = parse_args(argv)
    smoke_repo = Path(__file__).resolve().parents[1]
    targets = list(MCP_TARGET_PACKAGES) if args.all else [args.package or smoke_repo.name]

    args.out_dir.mkdir(parents=True, exist_ok=True)
    for pkg in targets:
        if pkg not in MCP_TARGET_PACKAGES:
            print(
                f"[ERR] {pkg} is not an MCP target package ({MCP_TARGET_PACKAGES}).",
                file=sys.stderr,
            )
            return 1
        repo = smoke_repo if pkg == smoke_repo.name else smoke_repo.parent / pkg
        dossier = _scan_package(repo, smoke_repo)
        out_path = args.out_dir / f"mcp_dossier_{pkg}.json"
        out_path.write_text(json.dumps(dossier, indent=2) + "\n", encoding="utf-8")
        print(
            f"[OK] {pkg} -> {out_path} "
            f"(tools={len(dossier['tools'])}, "
            f"unclassified={len(dossier['capabilities']['unclassified'])})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
