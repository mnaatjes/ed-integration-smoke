"""High-fidelity deterministic scanner for discrete package skill candidates.

Inspects pyproject.toml, tools/*/, scripts/, docs/how-to/, docs/tutorials/,
and .github/workflows/ across ed-* repositories using stdlib ast, tomllib, and
regex extraction, emitting .local/skills_dossier_<pkg>.json.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

DEFAULT_OUT_DIR = Path(".local")
FENCED_BASH_RE = re.compile(r"```(?:bash|sh)\n(.*?)```", re.DOTALL)
FLAG_RE = re.compile(r"--[a-z][a-z0-9-]+")
STEP_HEADING_RE = re.compile(r"^#{1,3}\s+(.+)$", re.MULTILINE)


@dataclass(frozen=True, slots=True)
class ScriptArtifact:
    """Extracted metadata for a script or internal tool CLI."""

    path: str
    docstring: str
    flags: list[str]
    entrypoint_command: str | None


@dataclass(frozen=True, slots=True)
class DocWorkflow:
    """Extracted multi-step workflow from a Diataxis how-to or tutorial."""

    doc_path: str
    title: str
    headings: list[str]
    commands: list[str]


@dataclass(frozen=True, slots=True)
class SkillCandidate:
    """Recommended discrete skill derived from observed workflows."""

    name: str
    description: str
    source_paths: list[str]
    commands: list[str]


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


def _inspect_python_cli(py_path: Path, repo: Path, entrypoint: str | None = None) -> ScriptArtifact:
    text = py_path.read_text(encoding="utf-8", errors="replace")
    doc = ""
    try:
        tree = ast.parse(text, filename=str(py_path))
        doc = (
            (ast.get_docstring(tree) or "").splitlines()[0].strip()
            if ast.get_docstring(tree)
            else ""
        )
    except Exception:
        doc = ""
    flags = sorted(set(FLAG_RE.findall(text)))
    return ScriptArtifact(
        path=str(py_path.relative_to(repo)),
        docstring=doc,
        flags=flags[:25],
        entrypoint_command=entrypoint,
    )


def _scan_tools(repo: Path) -> list[ScriptArtifact]:
    tools_dir = repo / "tools"
    if not tools_dir.is_dir():
        return []
    artifacts: list[ScriptArtifact] = []
    for tool_dir in sorted(p for p in tools_dir.iterdir() if p.is_dir()):
        entry_cmd: str | None = None
        tool_toml = tool_dir / "pyproject.toml"
        if tool_toml.is_file():
            data = tomllib.loads(tool_toml.read_text(encoding="utf-8"))
            scripts = data.get("project", {}).get("scripts", {})
            if scripts:
                entry_cmd = next(iter(scripts.keys()))
        cli_files = sorted(tool_dir.rglob("cli.py"))
        for cli_file in cli_files:
            artifacts.append(_inspect_python_cli(cli_file, repo, entrypoint=entry_cmd))
    return artifacts


def _scan_scripts(repo: Path) -> list[ScriptArtifact]:
    scripts_dir = repo / "scripts"
    if not scripts_dir.is_dir():
        return []
    artifacts: list[ScriptArtifact] = []
    for py_file in sorted(scripts_dir.glob("*.py")):
        if py_file.name == "__init__.py":
            continue
        artifacts.append(
            _inspect_python_cli(
                py_file, repo, entrypoint=f".venv/bin/python {py_file.relative_to(repo)}"
            )
        )
    return artifacts


def _scan_doc_workflows(repo: Path) -> list[DocWorkflow]:
    workflows: list[DocWorkflow] = []
    for sub in ("docs/how-to", "docs/tutorials"):
        base = repo / sub
        if not base.is_dir():
            continue
        for md_path in sorted(base.glob("*.md")):
            if md_path.name == "README.md":
                continue
            text = md_path.read_text(encoding="utf-8", errors="replace")
            headings = [m.group(1).strip() for m in STEP_HEADING_RE.finditer(text)]
            title = headings[0] if headings else md_path.stem
            commands: list[str] = []
            for block in FENCED_BASH_RE.findall(text):
                for line in block.splitlines():
                    stripped = line.strip()
                    if stripped and not stripped.startswith("#"):
                        commands.append(stripped)
            if commands:
                workflows.append(
                    DocWorkflow(
                        doc_path=str(md_path.relative_to(repo)),
                        title=title,
                        headings=headings[1:8],
                        commands=commands[:12],
                    )
                )
    return workflows


def _derive_candidates(
    repo: Path,
    tools: list[ScriptArtifact],
    scripts: list[ScriptArtifact],
    workflows: list[DocWorkflow],
) -> list[SkillCandidate]:
    candidates: list[SkillCandidate] = []
    if tools:
        tool_cmds = [t.entrypoint_command or t.path for t in tools]
        candidates.append(
            SkillCandidate(
                name=f"run-{repo.name.removeprefix('ed-')}-tools",
                description=f"Run internal {repo.name} generator/compiler tools under tools/.",
                source_paths=[t.path for t in tools],
                commands=tool_cmds,
            )
        )
    non_verify_scripts = [s for s in scripts if not s.path.endswith("verify.py")]
    if non_verify_scripts and repo.name != "ed-integration-smoke":
        candidates.append(
            SkillCandidate(
                name=f"run-{repo.name.removeprefix('ed-')}-scripts",
                description=f"Execute operational/diagnostic scripts in {repo.name}/scripts/.",
                source_paths=[s.path for s in non_verify_scripts],
                commands=[s.entrypoint_command or s.path for s in non_verify_scripts],
            )
        )
    for wf in workflows:
        slug = re.sub(r"[^a-z0-9-]+", "-", Path(wf.doc_path).stem.lower().replace("_", "-")).strip(
            "-"
        )
        candidates.append(
            SkillCandidate(
                name=slug,
                description=f"Guided workflow from {wf.doc_path}: {wf.title}",
                source_paths=[wf.doc_path],
                commands=wf.commands[:6],
            )
        )
    return candidates


def _scan_repo(repo: Path) -> dict[str, Any]:
    data = tomllib.loads((repo / "pyproject.toml").read_text(encoding="utf-8"))
    proj_scripts = {str(k): str(v) for k, v in data.get("project", {}).get("scripts", {}).items()}
    tools = _scan_tools(repo)
    scripts = _scan_scripts(repo)
    workflows = _scan_doc_workflows(repo)
    candidates = _derive_candidates(repo, tools, scripts, workflows)
    existing_skills = (
        sorted(d.name for d in (repo / ".agents" / "skills").iterdir() if d.is_dir())
        if (repo / ".agents" / "skills").is_dir()
        else []
    )
    return {
        "package": repo.name,
        "existing_skills": existing_skills,
        "project_scripts": proj_scripts,
        "tools": [asdict(t) for t in tools],
        "scripts": [asdict(s) for s in scripts],
        "doc_workflows": [asdict(w) for w in workflows],
        "skill_candidates": [asdict(c) for c in candidates],
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Scan ed-* repos for discrete package skill candidates."
    )
    parser.add_argument("--package", default=None, help="Scan a single ed-* repository.")
    parser.add_argument("--all", action="store_true", help="Scan all ed-* repositories.")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="Output directory for skills_dossier_<pkg>.json (default: .local).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run deterministic package skills scan."""
    args = parse_args(argv)
    smoke_repo = Path(__file__).resolve().parents[1]
    target = None if args.all else (args.package or smoke_repo.name)
    repos = _discover_repos(smoke_repo.parent, package=target)
    if not repos:
        print(f"[ERR] No matching ed-* repositories found for {target!r}.", file=sys.stderr)
        return 1

    args.out_dir.mkdir(parents=True, exist_ok=True)
    for repo in repos:
        dossier = _scan_repo(repo)
        out_path = args.out_dir / f"skills_dossier_{repo.name}.json"
        out_path.write_text(json.dumps(dossier, indent=2) + "\n", encoding="utf-8")
        cand_count = len(dossier["skill_candidates"])
        size = out_path.stat().st_size
        print(f"[OK] {repo.name} -> {out_path} ({cand_count} candidates, {size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
