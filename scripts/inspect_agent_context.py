"""Stage 1 (Scan): Extract lightweight Agent & LLM Context dossiers for ed-* repos.

Inspects pyproject.toml, .venv tooling, src/ AST symbols & facade exports,
CLI entrypoints, docs/ & architecture/ path indexes, MCP availability, and
existing GEMINI.md / AGENTS.md / .agents/ files into .local/agent_context_<pkg>.json.
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

DEFAULT_OUT_DIR = Path(".local")


@dataclass(frozen=True, slots=True)
class ModuleSummary:
    """Lightweight AST symbol summary for a Python source module."""

    path: str
    classes: list[str]
    functions: list[str]


def _discover_repos(workspace_root: Path, *, package: str | None) -> list[Path]:
    repos: list[Path] = []
    for entry in sorted(workspace_root.iterdir()):
        if not entry.is_dir() or not entry.name.startswith("ed-"):
            continue
        if not (entry / "pyproject.toml").is_file():
            continue
        if package and entry.name != package:
            continue
        repos.append(entry)
    return repos


def _parse_module_symbols(py_path: Path, repo_root: Path) -> ModuleSummary | None:
    try:
        tree = ast.parse(py_path.read_text(encoding="utf-8"), filename=str(py_path))
    except Exception:
        return None
    classes: list[str] = []
    functions: list[str] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            classes.append(node.name)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith(
            "_"
        ):
            functions.append(node.name)
    return ModuleSummary(
        path=str(py_path.relative_to(repo_root)),
        classes=classes[:8],
        functions=functions[:10],
    )


def _extract_facade_exports(repo: Path) -> list[str]:
    src_dir = repo / "src"
    if not src_dir.is_dir():
        return []
    for init_py in sorted(src_dir.glob("*/__init__.py")):
        try:
            tree = ast.parse(init_py.read_text(encoding="utf-8"), filename=str(init_py))
        except Exception:
            continue
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name) and target.id == "__all__":
                        if isinstance(node.value, (ast.List, ast.Tuple)):
                            return [
                                elt.value
                                for elt in node.value.elts
                                if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
                            ]
    return []


def _extract_importlinter_contracts(repo: Path) -> list[str]:
    cfg = repo / ".importlinter"
    if not cfg.is_file():
        return []
    contracts: list[str] = []
    for line in cfg.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if line.startswith("[importlinter:contract:"):
            contracts.append(line.removeprefix("[importlinter:contract:").removesuffix("]"))
    return contracts


def _scan_repo(repo: Path) -> dict[str, Any]:
    data = tomllib.loads((repo / "pyproject.toml").read_text(encoding="utf-8"))
    proj = data.get("project", {})
    deps = [str(d) for d in proj.get("dependencies", [])]
    opt_deps = {
        str(k): [str(x) for x in v] for k, v in proj.get("optional-dependencies", {}).items()
    }
    scripts = {str(k): str(v) for k, v in proj.get("scripts", {}).items()}
    mcp_deps = [d for d in deps if "mcp" in d.lower()]
    mcp_modules = [
        str(p.relative_to(repo))
        for p in sorted((repo / "src").rglob("*mcp*.py"))
        if (repo / "src").is_dir()
    ]

    src_modules: list[dict[str, Any]] = []
    src_dir = repo / "src"
    if src_dir.is_dir():
        for py_file in sorted(src_dir.rglob("*.py")):
            if "__pycache__" in py_file.parts:
                continue
            summary = _parse_module_symbols(py_file, repo)
            if summary and (summary.classes or summary.functions):
                src_modules.append(asdict(summary))

    docs_index = (
        [str(p.relative_to(repo)) for p in sorted((repo / "docs").rglob("*.md"))]
        if (repo / "docs").is_dir()
        else []
    )
    arch_index = (
        [str(p.relative_to(repo)) for p in sorted((repo / "architecture").rglob("*.md"))]
        if (repo / "architecture").is_dir()
        else []
    )
    test_dirs = (
        sorted(p.name for p in (repo / "tests").iterdir() if p.is_dir() and p.name != "__pycache__")
        if (repo / "tests").is_dir()
        else []
    )

    rules = (
        sorted(f.name for f in (repo / ".agents" / "rules").glob("*.md"))
        if (repo / ".agents" / "rules").is_dir()
        else []
    )
    skills = (
        sorted(d.name for d in (repo / ".agents" / "skills").iterdir() if d.is_dir())
        if (repo / ".agents" / "skills").is_dir()
        else []
    )

    has_importlinter = (repo / ".importlinter").is_file()
    mypy_target = "src/ scripts/ tests/" if (repo / "scripts").is_dir() else "src/"
    pytest_cmd = '.venv/bin/pytest -m "not smoke"' if "smoke" in test_dirs else ".venv/bin/pytest"

    return {
        "package": repo.name,
        "version": str(proj.get("version", "0.0.0")),
        "description": str(proj.get("description", "")),
        "requires_python": str(proj.get("requires-python", ">=3.13")),
        "dependencies": deps,
        "optional_dependencies": opt_deps,
        "cli_scripts": scripts,
        "mcp": {
            "available": bool(mcp_deps or mcp_modules),
            "dependencies": mcp_deps,
            "modules": mcp_modules,
        },
        "facade_exports": _extract_facade_exports(repo),
        "importlinter_contracts": _extract_importlinter_contracts(repo),
        "verification_commands": {
            "ruff": ".venv/bin/ruff check .",
            "mypy": f".venv/bin/mypy {mypy_target}",
            "lint_imports": ".venv/bin/lint-imports" if has_importlinter else None,
            "pytest": pytest_cmd,
        },
        "src_modules": src_modules[:40],
        "docs_index": docs_index[:30],
        "architecture_index": arch_index[:30],
        "test_dirs": test_dirs,
        "existing_context": {
            "gemini_md": (repo / "GEMINI.md").is_file(),
            "gemini_lines": (
                len((repo / "GEMINI.md").read_text(encoding="utf-8").splitlines())
                if (repo / "GEMINI.md").is_file()
                else 0
            ),
            "agents_md": (repo / "AGENTS.md").is_file(),
            "rules": rules,
            "skills": skills,
        },
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Stage 1: Scan ed-* repos into Agent & LLM Context JSON dossiers."
    )
    parser.add_argument("--package", default=None, help="Scan a single ed-* repository.")
    parser.add_argument("--all", action="store_true", help="Scan all ed-* repositories.")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="Output directory for agent_context_<pkg>.json dossiers (default: .local).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run Stage 1 Agent & LLM Context scan."""
    args = parse_args(argv)
    smoke_repo = Path(__file__).resolve().parents[1]
    workspace_root = smoke_repo.parent

    target = None if args.all else (args.package or smoke_repo.name)
    repos = _discover_repos(workspace_root, package=target)
    if not repos:
        print(f"[ERR] No matching ed-* repositories found for {target!r}.", file=sys.stderr)
        return 1

    args.out_dir.mkdir(parents=True, exist_ok=True)
    for repo in repos:
        dossier = _scan_repo(repo)
        out_path = args.out_dir / f"agent_context_{repo.name}.json"
        out_path.write_text(json.dumps(dossier, indent=2) + "\n", encoding="utf-8")
        print(f"[OK] {repo.name} -> {out_path} ({out_path.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
