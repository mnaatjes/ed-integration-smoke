"""Fleet uv & uv-workspace compliance gate evaluating UV-01..UV-11 (RFC 0035).

Audits all 12 ed-* repositories (or a single --package) for root/nested uv.lock
hygiene, uv lock --check freshness, CI --locked usage, [tool.uv.workspace]
isolation, wheel build scoping, local path overrides, and per-repo uv_invariants
gates. Writes .local/uv_audit.json.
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

DEFAULT_OUT_PATH = Path(".local/uv_audit.json")
DEFAULT_DOSSIER_DIR = Path(".local")


@dataclass(frozen=True, slots=True)
class UvFinding:
    """Single UV-* compliance finding."""

    rule: str
    severity: str
    message: str


@dataclass(frozen=True, slots=True)
class PackageUvAudit:
    """Aggregated uv audit result for one package."""

    package: str
    passed: bool
    has_workspace: bool
    tools_count: int
    lock_check_ok: bool
    ci_all_locked: bool
    has_uv_invariants_yml: bool
    findings: list[UvFinding]


def audit_from_dossier(dossier: dict[str, Any]) -> PackageUvAudit:
    """Evaluate UV-01..UV-11 against a Stage 1 uv dossier."""
    pkg = str(dossier["package"])
    findings: list[UvFinding] = []
    tools_members = list(dossier.get("tools_members", []))
    workspace_members = list(dossier.get("workspace_members", []))
    has_workspace = bool(workspace_members)
    workflows = dict(dossier.get("workflows", {}))
    local_gates = dict(dossier.get("local_gates", {}))

    # UV-01: Root uv.lock exists, tracked in git, no nested tools/**/uv.lock
    if not dossier.get("root_uv_lock_exists"):
        findings.append(UvFinding("UV-01", "ERROR", "Missing root uv.lock"))
    elif not dossier.get("root_uv_lock_tracked"):
        findings.append(UvFinding("UV-01", "ERROR", "Root uv.lock is not tracked in git"))
    nested = list(dossier.get("nested_uv_locks", []))
    if nested:
        findings.append(
            UvFinding("UV-01", "ERROR", f"Nested uv.lock found in tools: {', '.join(nested)}")
        )

    # UV-02: uv lock --check passes
    lock_ok = bool(dossier.get("lock_check_ok"))
    if not lock_ok:
        err = [
            ln.strip() for ln in str(dossier.get("lock_check_error", "")).splitlines() if ln.strip()
        ]
        detail = err[-1] if err else "uv lock --check failed"
        findings.append(UvFinding("UV-02", "ERROR", detail))

    # UV-03: ci.yml uses --locked / --frozen (and --all-packages for workspaces)
    ci_all_locked = bool(workflows.get("ci_all_locked"))
    if not workflows.get("has_ci_yml"):
        findings.append(UvFinding("UV-03", "ERROR", "Missing .github/workflows/ci.yml"))
    elif not workflows.get("uv_sync_lines"):
        findings.append(UvFinding("UV-03", "ERROR", "No `uv sync` command found in ci.yml"))
    elif not ci_all_locked:
        findings.append(
            UvFinding("UV-03", "ERROR", "ci.yml `uv sync` missing --locked or --frozen")
        )
    elif has_workspace and not workflows.get("ci_has_all_packages"):
        findings.append(
            UvFinding("UV-03", "ERROR", "Workspace ci.yml `uv sync` missing --all-packages")
        )

    # UV-04: Workspace declaration & no root dependency on tools/*
    if tools_members and not has_workspace:
        findings.append(
            UvFinding(
                "UV-04",
                "ERROR",
                f"tools/ has {len(tools_members)} subpackages but [tool.uv.workspace] is missing",
            )
        )
    root_tool_deps = list(dossier.get("root_depends_on_tools", []))
    if root_tool_deps:
        findings.append(
            UvFinding(
                "UV-04",
                "ERROR",
                f"Root dependencies reference workspace tools: {', '.join(root_tool_deps)}",
            )
        )

    # UV-05: Wheel build isolation (hatchling packages=['src/...'] or setuptools where=['src'])
    wheel_packages = list(dossier.get("wheel_packages", []))
    setuptools_where = list(dossier.get("setuptools_where", []))
    if pkg != "ed-integration-smoke":
        has_src_wheel_scope = bool(wheel_packages) or setuptools_where == ["src"]
        if not has_src_wheel_scope:
            findings.append(
                UvFinding(
                    "UV-05",
                    "ERROR",
                    "Missing src/ wheel scoping (hatch wheel.packages or setuptools where=['src'])",
                )
            )
        elif any(p.startswith("tools") for p in wheel_packages):
            findings.append(
                UvFinding("UV-05", "ERROR", f"Wheel packages include tools/: {wheel_packages}")
            )

    # UV-06: requires-python consistency
    root_req_py = dossier.get("requires_python")
    if not root_req_py:
        findings.append(UvFinding("UV-06", "WARN", "Missing project.requires-python in root"))
    else:
        for member in tools_members:
            m_py = member.get("requires_python")
            if not m_py:
                findings.append(
                    UvFinding(
                        "UV-06",
                        "WARN",
                        f"tools/{member['dir_name']} missing requires-python",
                    )
                )

    # UV-07: No local path = ... overrides in [tool.uv.sources]
    local_overrides = list(dossier.get("local_path_overrides", []))
    if local_overrides:
        findings.append(
            UvFinding(
                "UV-07",
                "ERROR",
                f"Local path overrides in [tool.uv.sources]: {', '.join(local_overrides)}",
            )
        )

    # UV-08: Workspace QA coverage in ci.yml
    if has_workspace and workflows.get("has_ci_yml") and not workflows.get("ci_covers_tools_qa"):
        findings.append(
            UvFinding("UV-08", "WARN", "ci.yml does not reference tools/ for ruff/mypy/pytest")
        )

    # UV-09: tools/* member completeness (pyproject.toml, src/, tests/)
    for member in tools_members:
        missing_parts = [
            part
            for part, flag in (
                ("pyproject.toml", member.get("has_pyproject")),
                ("src/", member.get("has_src")),
                ("tests/", member.get("has_tests")),
            )
            if not flag
        ]
        if missing_parts:
            findings.append(
                UvFinding(
                    "UV-09",
                    "WARN",
                    f"tools/{member['dir_name']} missing: {', '.join(missing_parts)}",
                )
            )

    # UV-10: Codegen pipelines in scripts/ instead of tools/
    codegen_scripts = list(dossier.get("codegen_in_scripts", []))
    if codegen_scripts:
        joined_scripts = ", ".join(codegen_scripts)
        findings.append(
            UvFinding(
                "UV-10",
                "WARN",
                f"Codegen/pipeline found in scripts/ instead of tools/: {joined_scripts}",
            )
        )

    # UV-11: Uniform uv_invariants.yml & pre-commit uv lock --check hook
    has_uv_invariants = bool(workflows.get("has_uv_invariants_yml"))
    if not has_uv_invariants:
        findings.append(UvFinding("UV-11", "WARN", "Missing .github/workflows/uv_invariants.yml"))
    elif pkg != "ed-integration-smoke" and not workflows.get("has_uv_invariants_wheel_check"):
        findings.append(
            UvFinding(
                "UV-11",
                "WARN",
                "uv_invariants.yml missing `uv build --wheel` archive check (UV-12/UV-13)",
            )
        )
    if not local_gates.get("has_pre_commit_uv_check"):
        findings.append(
            UvFinding("UV-11", "WARN", "Missing `uv lock --check` hook in .pre-commit-config.yaml")
        )

    # UV-12 & UV-13: Built .whl archive isolation
    built_wheel = dict(dossier.get("built_wheel", {}))
    if pkg != "ed-integration-smoke" and built_wheel.get("checked"):
        if not built_wheel.get("build_ok"):
            err = str(built_wheel.get("build_error", "")).splitlines()[-1:]
            detail = err[0] if err else "uv build --wheel failed"
            findings.append(UvFinding("UV-12", "ERROR", detail))
        else:
            unexpected = list(built_wheel.get("unexpected_entries", []))
            if unexpected:
                sample = ", ".join(unexpected[:5])
                findings.append(
                    UvFinding(
                        "UV-12",
                        "ERROR",
                        f"Unexpected entries in built .whl ({len(unexpected)}): {sample}",
                    )
                )
            forbidden = list(built_wheel.get("forbidden_entries", []))
            if forbidden:
                sample = ", ".join(forbidden[:5])
                findings.append(
                    UvFinding(
                        "UV-13",
                        "ERROR",
                        f"Forbidden paths leaked into built .whl ({len(forbidden)}): {sample}",
                    )
                )

    return PackageUvAudit(
        package=pkg,
        passed=len(findings) == 0,
        has_workspace=has_workspace,
        tools_count=len(tools_members),
        lock_check_ok=lock_ok,
        ci_all_locked=ci_all_locked,
        has_uv_invariants_yml=has_uv_invariants,
        findings=findings,
    )


def _discover_package_names(workspace_root: Path, target_package: str | None) -> list[str]:
    names: list[str] = []
    for entry in sorted(workspace_root.iterdir()):
        if not entry.is_dir() or not entry.name.startswith("ed-"):
            continue
        if not (entry / "pyproject.toml").is_file():
            continue
        if target_package and entry.name != target_package:
            continue
        names.append(entry.name)
    return names


def _ensure_dossiers(
    smoke_repo: Path,
    dossier_dir: Path,
    packages: list[str],
    *,
    target_package: str | None,
) -> None:
    missing = [pkg for pkg in packages if not (dossier_dir / f"uv_dossier_{pkg}.json").is_file()]
    if not missing:
        return
    inspect_script = smoke_repo / "scripts" / "inspect_uv.py"
    cmd = [sys.executable, str(inspect_script)]
    if target_package:
        cmd.extend(["--package", target_package])
    else:
        cmd.append("--all")
    proc = subprocess.run(cmd, cwd=smoke_repo, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"inspect_uv.py failed: {proc.stderr.strip()}")


def _render_table(results: list[PackageUvAudit], *, strict: bool, out_path: Path) -> None:
    console = Console()
    table = Table(title="Fleet uv Workspace & Lockfile Audit (RFC 0035 / UV-01..UV-11)")
    table.add_column("Package", style="cyan", no_wrap=True)
    table.add_column("Workspace", justify="center")
    table.add_column("Tools", justify="right")
    table.add_column("Lock", justify="center")
    table.add_column("CI Locked", justify="center")
    table.add_column("UV Gate", justify="center")
    table.add_column("Status", style="bold")
    table.add_column("Findings")

    for res in results:
        status = (
            "[green]PASS[/green]"
            if res.passed
            else ("[red]FAIL[/red]" if strict else f"[yellow]WARN ({len(res.findings)})[/yellow]")
        )
        msg = (
            "All checks passed"
            if res.passed
            else "\n".join(f"[{f.rule}] {f.message}" for f in res.findings)
        )
        table.add_row(
            res.package,
            "yes" if res.has_workspace else "no",
            str(res.tools_count),
            "OK" if res.lock_check_ok else "FAIL",
            "OK" if res.ci_all_locked else "NO",
            "OK" if res.has_uv_invariants_yml else "NO",
            status,
            msg,
        )

    console.print(table)
    total_findings = sum(len(r.findings) for r in results)
    mode = "strict" if strict else "warning"
    console.print(
        f"Summary: {len(results)} packages audited, {total_findings} findings (mode={mode})."
    )
    console.print(f"Report saved to: {out_path}")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Audit all ed-* repositories against RFC 0035 (UV-01..UV-11)."
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON report to stdout.")
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT_PATH,
        help="Path to write JSON audit report (default: .local/uv_audit.json).",
    )
    parser.add_argument(
        "--dossier-dir",
        type=Path,
        default=DEFAULT_DOSSIER_DIR,
        help="Directory containing uv_dossier_<pkg>.json files (default: .local).",
    )
    parser.add_argument(
        "--package",
        default=None,
        help="Audit a single ed-* repository.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 if any UV-* finding is reported.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run UV-01..UV-11 compliance audit."""
    args = parse_args(argv)
    smoke_repo = Path(__file__).resolve().parents[1]
    workspace_root = smoke_repo.parent
    dossier_dir = (
        args.dossier_dir if args.dossier_dir.is_absolute() else smoke_repo / args.dossier_dir
    )
    out_path = args.out if args.out.is_absolute() else smoke_repo / args.out

    packages = _discover_package_names(workspace_root, args.package)
    if not packages:
        print(f"[ERR] No matching ed-* repositories found in {workspace_root}", file=sys.stderr)
        return 1

    _ensure_dossiers(smoke_repo, dossier_dir, packages, target_package=args.package)

    results: list[PackageUvAudit] = []
    for pkg in packages:
        dossier_path = dossier_dir / f"uv_dossier_{pkg}.json"
        dossier = json.loads(dossier_path.read_text(encoding="utf-8"))
        results.append(audit_from_dossier(dossier))

    report = {
        "total_packages": len(results),
        "total_findings": sum(len(r.findings) for r in results),
        "passed": all(r.passed for r in results),
        "packages": [asdict(r) for r in results],
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        _render_table(results, strict=args.strict, out_path=args.out)

    if args.strict and not report["passed"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
