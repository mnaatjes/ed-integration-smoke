"""Stage 3 (Verify): Fleet Agent & LLM Context audit gate (RFC 0032 / CTX-01..CTX-10).

Evaluates all 12 ed-* repositories for standardized GEMINI.md, AGENTS.md,
.agents/skills/verify-all/SKILL.md, path validity, Markdown hygiene, git tracking,
and wheel exclusion. Prints a Rich summary table and writes .local/agent_context_audit.json.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tomllib
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.table import Table

DEFAULT_OUT_PATH = Path(".local/agent_context_audit.json")
SKILL_NAME_RE = re.compile(r"^[a-z0-9-]+$")
REF_PATH_RE = re.compile(r"`((?:docs|architecture|scripts|src)/[A-Za-z0-9_./-]+\.[a-z]+)`")


@dataclass(frozen=True, slots=True)
class ContextFinding:
    """Single CTX-01..CTX-10 finding."""

    rule: str
    severity: str
    message: str


@dataclass(frozen=True, slots=True)
class RepoContextAudit:
    """Audit result for one ed-* repository."""

    package: str
    passed: bool
    gemini_lines: int
    skills_count: int
    rules_count: int
    findings: list[ContextFinding]


def _discover_repos(workspace_root: Path) -> list[Path]:
    return [
        entry
        for entry in sorted(workspace_root.iterdir())
        if entry.is_dir() and entry.name.startswith("ed-") and (entry / "pyproject.toml").is_file()
    ]


def _is_gitignored(repo: Path, rel_path: str) -> bool:
    res = subprocess.run(
        ["git", "-C", str(repo), "check-ignore", "-q", rel_path],
        capture_output=True,
        check=False,
    )
    return res.returncode == 0


def _has_unadorned_fence(text: str) -> bool:
    in_fence = False
    for raw in text.splitlines():
        stripped = raw.strip()
        if stripped.startswith("```"):
            if not in_fence:
                lang = stripped[3:].strip()
                if not lang:
                    return True
                in_fence = True
            else:
                in_fence = False
    return False


def _parse_skill_frontmatter(text: str) -> tuple[str | None, str | None]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, None
    name_val: str | None = None
    desc_val: str | None = None
    for line in lines[1:]:
        if line.strip() == "---":
            break
        if line.startswith("name:"):
            name_val = line.split(":", 1)[1].strip().strip("\"'")
        elif line.startswith("description:"):
            desc_val = line.split(":", 1)[1].strip().strip("\"'")
    return name_val, desc_val


def _audit_repo(repo: Path) -> RepoContextAudit:
    findings: list[ContextFinding] = []
    gemini_path = repo / "GEMINI.md"
    agents_path = repo / "AGENTS.md"
    skills_dir = repo / ".agents" / "skills"
    rules_dir = repo / ".agents" / "rules"

    gemini_lines = 0
    context_files: list[Path] = []

    # CTX-01 & CTX-03 & CTX-04: GEMINI.md
    if not gemini_path.is_file():
        findings.append(ContextFinding("CTX-01", "WARN", "Missing root GEMINI.md"))
    else:
        context_files.append(gemini_path)
        g_text = gemini_path.read_text(encoding="utf-8", errors="replace")
        gemini_lines = len(g_text.splitlines())
        if gemini_lines > 120:
            findings.append(
                ContextFinding("CTX-01", "WARN", f"GEMINI.md exceeds 120 lines ({gemini_lines})")
            )
        if ".venv/bin/" not in g_text or "pytest" not in g_text or "ruff" not in g_text:
            findings.append(
                ContextFinding(
                    "CTX-03", "WARN", "GEMINI.md missing .venv/bin/ ruff/pytest commands"
                )
            )
        if "MCP" not in g_text and "Facade" not in g_text and "CLI" not in g_text:
            findings.append(
                ContextFinding("CTX-04", "WARN", "GEMINI.md missing surface/MCP summary pointers")
            )

    # CTX-02: AGENTS.md
    if not agents_path.is_file():
        findings.append(ContextFinding("CTX-02", "WARN", "Missing root AGENTS.md"))
    else:
        context_files.append(agents_path)
        a_lines = len(agents_path.read_text(encoding="utf-8", errors="replace").splitlines())
        if a_lines > 100:
            findings.append(
                ContextFinding("CTX-02", "WARN", f"AGENTS.md exceeds 100 lines ({a_lines})")
            )

    # CTX-05 & CTX-06: .agents/skills/
    skills_count = 0
    verify_all = skills_dir / "verify-all" / "SKILL.md"
    if not verify_all.is_file():
        findings.append(
            ContextFinding("CTX-05", "WARN", "Missing .agents/skills/verify-all/SKILL.md")
        )
    if skills_dir.is_dir():
        for skill_subdir in sorted(
            p for p in skills_dir.iterdir() if p.is_dir() and not p.is_symlink()
        ):
            skills_count += 1
            skill_md = skill_subdir / "SKILL.md"
            if not skill_md.is_file():
                findings.append(
                    ContextFinding("CTX-06", "WARN", f"Missing SKILL.md in {skill_subdir.name}/")
                )
                continue
            context_files.append(skill_md)
            s_text = skill_md.read_text(encoding="utf-8", errors="replace")
            s_lines = len(s_text.splitlines())
            if s_lines > 200:
                findings.append(
                    ContextFinding(
                        "CTX-06",
                        "WARN",
                        f"{skill_subdir.name}/SKILL.md exceeds 200 lines ({s_lines})",
                    )
                )
            s_name, s_desc = _parse_skill_frontmatter(s_text)
            if not s_name or not s_desc or not SKILL_NAME_RE.match(s_name):
                findings.append(
                    ContextFinding(
                        "CTX-06",
                        "WARN",
                        f"{skill_subdir.name}/SKILL.md invalid YAML frontmatter (name/description)",
                    )
                )

    rules_count = len(list(rules_dir.glob("*.md"))) if rules_dir.is_dir() else 0
    if rules_dir.is_dir():
        context_files.extend(sorted(rules_dir.glob("*.md")))

    # CTX-08 & CTX-09: Path validity and Markdown hygiene
    for cf in context_files:
        text = cf.read_text(encoding="utf-8", errors="replace")
        rel_cf = str(cf.relative_to(repo))
        if _has_unadorned_fence(text):
            findings.append(ContextFinding("CTX-09", "WARN", f"Unadorned code fence in {rel_cf}"))
        for match in REF_PATH_RE.finditer(text):
            ref_path = match.group(1)
            if "*" in ref_path:
                continue
            if not (repo / ref_path).exists():
                findings.append(
                    ContextFinding("CTX-08", "WARN", f"Stale path '{ref_path}' in {rel_cf}")
                )

    # CTX-10: Git-tracked (not gitignored) & excluded from wheels
    for tracked_rel in ("GEMINI.md", "AGENTS.md", ".agents/"):
        if _is_gitignored(repo, tracked_rel):
            findings.append(
                ContextFinding("CTX-10", "WARN", f"{tracked_rel} is gitignored (must be tracked)")
            )
    py_data = tomllib.loads((repo / "pyproject.toml").read_text(encoding="utf-8"))
    pkg_find = py_data.get("tool", {}).get("setuptools", {}).get("packages", {}).get("find", {})
    hatch_pkgs = py_data.get("tool", {}).get("hatch", {}).get("build", {}).get("targets", {})
    if pkg_find and pkg_find.get("where") != ["src"]:
        findings.append(
            ContextFinding("CTX-10", "WARN", "setuptools packages.find.where is not ['src']")
        )
    _ = hatch_pkgs

    return RepoContextAudit(
        package=repo.name,
        passed=len(findings) == 0,
        gemini_lines=gemini_lines,
        skills_count=skills_count,
        rules_count=rules_count,
        findings=findings,
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Stage 3: Audit ed-* repos for RFC 0032 Agent & LLM Context compliance."
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON report to stdout.")
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT_PATH,
        help="Path to write JSON audit report (default: .local/agent_context_audit.json).",
    )
    parser.add_argument(
        "--package",
        default=None,
        help="Audit a single ed-* repository by name (e.g. ed-integration-smoke).",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 if any CTX-* finding is reported.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run Stage 3 Agent & LLM Context audit across all ed-* repositories."""
    args = parse_args(argv)
    smoke_repo = Path(__file__).resolve().parents[1]
    if args.package:
        target = smoke_repo if args.package == smoke_repo.name else smoke_repo.parent / args.package
        if not target.is_dir():
            print(f"[ERR] Repository directory not found: {target}", file=sys.stderr)
            return 1
        repos = [target]
    else:
        repos = _discover_repos(smoke_repo.parent)
    results = [_audit_repo(repo) for repo in repos]
    total_warnings = sum(len(r.findings) for r in results)

    payload: dict[str, Any] = {
        "standard": "RFC 0032 (CTX-01..CTX-10)",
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
        table = Table(title="Fleet Agent & LLM Context Audit (RFC 0032 / CTX-01..CTX-10)")
        table.add_column("Package", style="bold cyan")
        table.add_column("GEMINI Lines", justify="right")
        table.add_column("Skills", justify="right")
        table.add_column("Rules", justify="right")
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
                str(r.gemini_lines),
                str(r.skills_count),
                str(r.rules_count),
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
