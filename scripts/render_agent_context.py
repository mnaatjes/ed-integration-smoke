"""Stage 2 (Render): Generate RFC 0032 Agent & LLM Context files from Stage 1 dossiers.

Reads .local/agent_context_<pkg>.json and renders concise GEMINI.md, AGENTS.md,
and .agents/skills/verify-all/SKILL.md drafts (supports --dry-run or --write).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def render_gemini_md(dossier: dict[str, Any]) -> str:
    """Render concise GEMINI.md (<= 120 lines) per CTX-01..CTX-04."""
    pkg = dossier["package"]
    desc = dossier.get("description") or f"{pkg} package"
    cmds = dossier["verification_commands"]
    exports = dossier.get("facade_exports", [])
    cli_scripts = dossier.get("cli_scripts", {})
    mcp = dossier.get("mcp", {})
    docs = dossier.get("docs_index", [])[:5]
    arch = dossier.get("architecture_index", [])[:5]

    lines = [
        f"# Context & Developer Guide: `{pkg}`",
        "",
        desc,
        "",
        "## Tooling & Verification Commands",
        "",
        "```bash",
        cmds["ruff"],
        cmds["mypy"],
    ]
    if cmds.get("lint_imports"):
        lines.append(cmds["lint_imports"])
    lines.extend(
        [
            cmds["pytest"],
            "```",
            "",
            "## Public Surfaces & Availability",
            "",
            f"* **Python Interpreter:** `.venv/bin/python` "
            f"(`Python {dossier.get('requires_python', '>=3.13')}`)",
            (
                f"* **Facade (`__all__`):** {len(exports)} exports (`{', '.join(exports[:6])}`"
                + (", ...)" if len(exports) > 6 else ")")
                if exports
                else "* **Facade:** None"
            ),
            (f"* **CLI:** `{', '.join(cli_scripts.keys())}`" if cli_scripts else "* **CLI:** None"),
            (
                f"* **MCP:** Available (`{', '.join(mcp.get('modules', []))}`)"
                if mcp.get("available")
                else "* **MCP:** None"
            ),
        ]
    )

    if docs or arch:
        lines.extend(["", "## Key Documentation Paths", ""])
        for p in docs:
            lines.append(f"* `{p}`")
        for p in arch:
            lines.append(f"* `{p}`")

    lines.append("")
    return "\n".join(lines)


def render_agents_md(pkg: str) -> str:
    """Render concise AGENTS.md pointer per CTX-02."""
    return (
        f"# AGENTS.md — `{pkg}`\n\n"
        "@GEMINI.md\n\n"
        "See `GEMINI.md` for `.venv` verification commands, public surfaces, and doc paths.\n"
        "See `.agents/skills/verify-all/SKILL.md` for the standard verification workflow.\n"
    )


def render_verify_all_skill(dossier: dict[str, Any]) -> str:
    """Render .agents/skills/verify-all/SKILL.md per CTX-05 & CTX-06."""
    pkg = dossier["package"]
    cmds = dossier["verification_commands"]
    cmd_lines = [cmds["ruff"], cmds["mypy"]]
    if cmds.get("lint_imports"):
        cmd_lines.append(cmds["lint_imports"])
    cmd_lines.append(cmds["pytest"])

    return (
        "---\n"
        "name: verify-all\n"
        f"description: Run the full local verification pipeline for {pkg} "
        "before finishing any change.\n"
        "---\n\n"
        f"# Verify All (`{pkg}`)\n\n"
        "Run these commands from the repository root and report exact results:\n\n"
        "```bash\n" + "\n".join(cmd_lines) + "\n```\n"
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Stage 2: Render RFC 0032 Agent & LLM Context files from Stage 1 dossiers."
    )
    parser.add_argument("--package", required=True, help="Target ed-* package name.")
    parser.add_argument(
        "--dossier-dir",
        type=Path,
        default=Path(".local"),
        help="Directory containing agent_context_<pkg>.json (default: .local).",
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="Write rendered files into the target repository (default: dry-run to stdout).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Render Agent & LLM Context files for one package."""
    args = parse_args(argv)
    dossier_path = args.dossier_dir / f"agent_context_{args.package}.json"
    if not dossier_path.is_file():
        print(
            f"[ERR] Dossier not found: {dossier_path}. Run inspect_agent_context.py first.",
            file=sys.stderr,
        )
        return 1

    dossier = json.loads(dossier_path.read_text(encoding="utf-8"))
    smoke_repo = Path(__file__).resolve().parents[1]
    target_repo = (
        smoke_repo if args.package == smoke_repo.name else smoke_repo.parent / args.package
    )

    rendered = {
        "GEMINI.md": render_gemini_md(dossier),
        "AGENTS.md": render_agents_md(args.package),
        ".agents/skills/verify-all/SKILL.md": render_verify_all_skill(dossier),
    }

    if not args.write:
        for rel, content in rendered.items():
            print(f"=== {args.package}/{rel} ({len(content.splitlines())} lines) ===")
            print(content)
        return 0

    for rel, content in rendered.items():
        dest = target_repo / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
        print(f"[OK] Wrote {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
