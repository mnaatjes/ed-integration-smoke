"""Deterministic AST, lifecycle, and Diataxis docs inspector for ed-* repositories."""

from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

RESOURCE_HINTS = (
    "Queue",
    "Task",
    "Client",
    "Session",
    "Connection",
    "Popen",
    "Event",
    "Lock",
    "Thread",
)


def _git_info(repo: Path) -> dict[str, Any]:
    branch = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "--abbrev-ref", "HEAD"],
        capture_output=True,
        text=True,
    ).stdout.strip()
    dirty = [
        line.strip()
        for line in subprocess.run(
            ["git", "-C", str(repo), "status", "--short"],
            capture_output=True,
            text=True,
        ).stdout.splitlines()
        if line.strip()
    ]
    latest_tag = subprocess.run(
        ["git", "-C", str(repo), "tag", "--sort=-v:refname"],
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    return {
        "branch": branch,
        "dirty_files": dirty,
        "latest_tag": latest_tag[0].strip() if latest_tag else None,
    }


def _inspect_init(init_path: Path) -> dict[str, Any]:
    if not init_path.exists():
        return {"exists": False}
    text = init_path.read_text(encoding="utf-8")
    tree = ast.parse(text, filename=str(init_path))
    all_list: list[str] | None = None
    has_version = "__version__" in text
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id == "__all__" and isinstance(
                    node.value, ast.List | ast.Tuple
                ):
                    all_list = [
                        e.value
                        for e in node.value.elts
                        if isinstance(e, ast.Constant) and isinstance(e.value, str)
                    ]
    return {
        "exists": True,
        "file": str(init_path),
        "has_version_def": has_version,
        "has_version_in_all": "__version__" in (all_list or []),
        "all_sorted": all_list == sorted(all_list) if all_list is not None else False,
        "all": all_list,
    }


def _inspect_driving_files(pkg_src: Path, all_exports: set[str]) -> list[dict[str, Any]]:
    driving_dir = pkg_src / "adapters" / "driving"
    if not driving_dir.exists():
        return []
    results: list[dict[str, Any]] = []
    for py_file in sorted(driving_dir.rglob("*.py")):
        if py_file.name == "__init__.py":
            continue
        text = py_file.read_text(encoding="utf-8")
        tree = ast.parse(text, filename=str(py_file))
        classes: list[dict[str, Any]] = []
        for node in tree.body:
            if not isinstance(node, ast.ClassDef):
                continue
            methods: list[dict[str, Any]] = []
            for item in node.body:
                if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
                    if item.name.startswith("_") and item.name not in {
                        "__enter__",
                        "__exit__",
                        "__aenter__",
                        "__aexit__",
                    }:
                        continue
                    ret = ast.unparse(item.returns) if item.returns else None
                    is_prop = any(
                        isinstance(d, ast.Name) and d.id == "property"
                        for d in item.decorator_list
                    )
                    methods.append(
                        {
                            "name": item.name,
                            "line": item.lineno,
                            "async": isinstance(item, ast.AsyncFunctionDef),
                            "property": is_prop,
                            "returns": ret,
                        }
                    )
            resource_hits = sorted(
                h for h in RESOURCE_HINTS if re.search(rf"\b{h}\b", text)
            )
            classes.append(
                {
                    "name": node.name,
                    "line": node.lineno,
                    "exported_in_all": node.name in all_exports,
                    "resource_hints": resource_hits,
                    "methods": methods,
                }
            )
        results.append({"file": str(py_file), "classes": classes})
    return results


def _inspect_stubs_and_tests(repo: Path, pkg_src: Path) -> dict[str, Any]:
    cli_health = pkg_src / "adapters" / "driving" / "cli_health.py"
    cli_health_refs: list[str] = []
    if cli_health.exists():
        for py in sorted(repo.rglob("*.py")):
            if any(p in {".git", ".venv", "__pycache__"} for p in py.parts):
                continue
            if py == cli_health:
                continue
            if "cli_health" in py.read_text(encoding="utf-8", errors="ignore"):
                cli_health_refs.append(str(py.relative_to(repo)))

    arch_tests = (
        sorted(str(p.relative_to(repo)) for p in (repo / "tests" / "architecture").glob("*.py"))
        if (repo / "tests" / "architecture").exists()
        else []
    )
    facade_tests = (
        sorted(
            str(p.relative_to(repo))
            for p in (repo / "tests").rglob("*facade*.py")
        )
        if (repo / "tests").exists()
        else []
    )
    return {
        "cli_health_stub": str(cli_health.relative_to(repo)) if cli_health.exists() else None,
        "cli_health_importers": cli_health_refs,
        "has_importlinter": (repo / ".importlinter").exists(),
        "architecture_tests": arch_tests,
        "facade_tests": facade_tests,
    }


def _inspect_docs(repo: Path, targets: set[str]) -> list[dict[str, Any]]:
    docs_dir = repo / "docs"
    if not docs_dir.exists():
        return []
    hits: list[dict[str, Any]] = []
    clean_targets = sorted(t for t in targets if len(t) > 3 and not t.startswith("_"))
    pat = (
        re.compile(r"\b(" + "|".join(re.escape(t) for t in clean_targets) + r")\b")
        if clean_targets
        else None
    )
    for md in sorted(docs_dir.rglob("*.md")):
        text = md.read_text(encoding="utf-8", errors="ignore")
        matched_lines: list[dict[str, Any]] = []
        if pat:
            for i, line in enumerate(text.splitlines(), 1):
                found = sorted(set(pat.findall(line)))
                if found:
                    matched_lines.append({"line": i, "symbols": found})
        hits.append(
            {
                "file": str(md.relative_to(repo)),
                "lines": len(text.splitlines()),
                "symbol_hits": matched_lines[:20],
            }
        )
    return hits


def inspect_repo(repo: Path) -> dict[str, Any]:
    """Build a complete facade, invariant, and docs dossier for one ed-* repo."""
    pp = repo / "pyproject.toml"
    proj = tomllib.loads(pp.read_text(encoding="utf-8")).get("project", {}) if pp.exists() else {}
    pkg_name = repo.name.replace("-", "_")
    pkg_src = repo / "src" / pkg_name
    init_info = _inspect_init(pkg_src / "__init__.py")
    all_exports = set(init_info.get("all") or [])
    driving = _inspect_driving_files(pkg_src, all_exports)
    symbol_targets = set(all_exports) | {
        c["name"] for d in driving for c in d["classes"]
    } | {"cli_health"}
    return {
        "repo": repo.name,
        "path": str(repo),
        "pyproject_version": proj.get("version"),
        "dependencies": proj.get("dependencies", []),
        "git": _git_info(repo),
        "init": init_info,
        "driving_adapters": driving,
        "enforcement_and_stubs": _inspect_stubs_and_tests(repo, pkg_src),
        "diataxis_docs": _inspect_docs(repo, symbol_targets),
    }


def main(argv: list[str] | None = None) -> int:
    """Inspect one or all sibling ed-* repositories and write .local/facade_dossier_*.json."""
    parser = argparse.ArgumentParser(description="Inspect ed-* package facades and Diataxis docs.")
    parser.add_argument("package", nargs="?", help="Package repo name (e.g. ed-models).")
    parser.add_argument("--all", action="store_true", help="Inspect all sibling ed-* repos.")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path(".local"),
        help="Output directory for JSON dossiers (default: .local).",
    )
    args = parser.parse_args(argv)

    workspace_root = Path(__file__).resolve().parents[1]
    parent = workspace_root.parent
    if args.all:
        targets = sorted(
            p for p in parent.iterdir() if p.is_dir() and p.name.startswith("ed-")
        )
    elif args.package:
        target = parent / args.package
        if not target.exists():
            print(f"Repository not found: {target}", file=sys.stderr)
            return 1
        targets = [target]
    else:
        parser.error("Provide a package name or --all.")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    for repo in targets:
        dossier = inspect_repo(repo)
        out_file = args.out_dir / f"facade_dossier_{repo.name}.json"
        out_file.write_text(json.dumps(dossier, indent=2) + "\n", encoding="utf-8")
        print(f"[OK] {repo.name} -> {out_file} ({out_file.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
