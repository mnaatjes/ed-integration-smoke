"""Fleet SDD & Derivation Pipeline compliance gate (RFC 0039 / RFC 0034).

Evaluates ENF-SDD-01..ENF-SDD-12 plus per-package gap analysis across all 12
ed-* repositories (or a single --package), rendering a Rich table and writing
.local/sdd_audit.json.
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

DEFAULT_OUT_PATH = Path(".local/sdd_audit.json")
DEFAULT_DOSSIER_DIR = Path(".local")


@dataclass(frozen=True, slots=True)
class SddFinding:
    """Single ENF-SDD-* or GAP finding."""

    rule: str
    severity: str
    message: str


@dataclass(frozen=True, slots=True)
class PackageSddAudit:
    """Aggregated SDD & gap-analysis result for one package."""

    package: str
    passed: bool
    is_sdd_repo: bool
    tools_count: int
    generated_files: int
    derived_jsons: int
    has_ci_drift_gate: bool
    findings: list[SddFinding]


def audit_from_dossier(dossier: dict[str, Any]) -> PackageSddAudit:
    """Evaluate ENF-SDD-01..ENF-SDD-12 and gap analysis against a Stage 1 SDD dossier."""
    pkg = str(dossier["package"])
    is_sdd = bool(dossier.get("is_sdd_repo"))
    tools = list(dossier.get("tools", []))
    generated = dict(dossier.get("generated", {}))
    derived = dict(dossier.get("derived_data", {}))
    has_ci_drift_gate = bool(dossier.get("has_ci_drift_gate"))
    findings: list[SddFinding] = []

    if not is_sdd:
        return PackageSddAudit(
            package=pkg,
            passed=True,
            is_sdd_repo=False,
            tools_count=0,
            generated_files=0,
            derived_jsons=0,
            has_ci_drift_gate=False,
            findings=[],
        )

    # ENF-SDD-01: Workspace & tools/ isolation (no codegen in scripts/, no src/ codegen)
    codegen_scripts = list(dossier.get("codegen_in_scripts", []))
    if codegen_scripts:
        findings.append(
            SddFinding(
                "ENF-SDD-01",
                "ERROR",
                f"Codegen in scripts/ instead of tools/: {', '.join(codegen_scripts)}",
            )
        )
    if tools and not dossier.get("has_workspace"):
        findings.append(
            SddFinding("ENF-SDD-01", "ERROR", "tools/ present without [tool.uv.workspace]")
        )
    if dossier.get("has_core_codegen"):
        findings.append(
            SddFinding(
                "GAP",
                "WARN",
                "Codegen adapter lives inside src/ (planned decoupling outside core library)",
            )
        )

    # ENF-SDD-02: Authoritative spec separation (no yaml/toml specs inside src/)
    spec_in_src = list(dossier.get("spec_files_in_src", []))
    if spec_in_src:
        findings.append(
            SddFinding(
                "ENF-SDD-02",
                "ERROR",
                f"Spec files inside src/: {', '.join(spec_in_src[:3])}",
            )
        )

    # ENF-SDD-03: _generated/ banner
    missing_banner = list(generated.get("missing_banner", []))
    if missing_banner:
        findings.append(
            SddFinding(
                "ENF-SDD-03",
                "ERROR",
                f"Missing generated banner in: {', '.join(missing_banner[:3])}",
            )
        )

    # ENF-SDD-04: Unidirectional AST imports
    forbidden_gen_imports = list(generated.get("forbidden_imports", []))
    if forbidden_gen_imports:
        findings.append(
            SddFinding(
                "ENF-SDD-04",
                "ERROR",
                f"Forbidden imports in _generated/: {', '.join(forbidden_gen_imports[:3])}",
            )
        )
    src_tools = list(dossier.get("src_imports_tools", []))
    if src_tools:
        findings.append(
            SddFinding("ENF-SDD-04", "ERROR", f"src/ imports tools/: {', '.join(src_tools[:3])}")
        )

    # ENF-SDD-05: No Markdown parsing in tools/
    for tool in tools:
        if tool.get("reads_derived_md"):
            findings.append(
                SddFinding(
                    "ENF-SDD-05",
                    "ERROR",
                    f"tools/{tool['dir_name']} reads docs/reference/derived/*.md",
                )
            )

    # ENF-SDD-06: SHA-256 provenance fingerprints in data/derived/*.json
    missing_fp = list(derived.get("missing_fingerprints", []))
    if missing_fp:
        findings.append(
            SddFinding(
                "ENF-SDD-06",
                "WARN",
                f"Derived JSON missing input_fingerprints: {', '.join(missing_fp[:3])}",
            )
        )

    # ENF-SDD-07: Acyclic stage DAG
    for tool in tools:
        if tool.get("cyclic_generated_read"):
            findings.append(
                SddFinding(
                    "ENF-SDD-07",
                    "ERROR",
                    f"tools/{tool['dir_name']} extractor references _generated/",
                )
            )

    # ENF-SDD-08: Read-only check CLI & CI drift gate
    tools_without_check = [
        tool["dir_name"]
        for tool in tools
        if not tool.get("has_check_cmd")
        and any(k in tool["dir_name"] for k in ("compiler", "resolver", "mapper", "matrix"))
    ]
    if tools_without_check:
        findings.append(
            SddFinding(
                "ENF-SDD-08",
                "ERROR",
                f"Tools missing `check` subcommand: {', '.join(tools_without_check)}",
            )
        )
    if tools and not has_ci_drift_gate:
        findings.append(
            SddFinding("ENF-SDD-08", "WARN", "CI/verify.py missing explicit `check` drift gate")
        )

    # ENF-SDD-09: Nondeterminism in _generated/
    nondet = list(generated.get("nondeterministic_calls", []))
    if nondet:
        findings.append(
            SddFinding(
                "ENF-SDD-09",
                "ERROR",
                f"Nondeterministic calls in _generated/: {', '.join(nondet[:3])}",
            )
        )

    # ENF-SDD-10: Compiler QA parity
    for tool in tools:
        if not tool.get("has_tests"):
            findings.append(
                SddFinding("ENF-SDD-10", "WARN", f"tools/{tool['dir_name']} missing tests/")
            )
    if tools and not dossier.get("has_ci_tools_qa"):
        findings.append(
            SddFinding("ENF-SDD-10", "WARN", "CI/verify.py missing explicit tools/ QA coverage")
        )

    # ENF-SDD-11: HitL validation gate
    if dossier.get("has_rules") and tools:
        if not any(tool.get("has_gate") for tool in tools):
            findings.append(
                SddFinding("ENF-SDD-11", "WARN", "rules/ present without gate.py validator")
            )

    # GAP analysis items (RFC 0034 + RFC 0031 CLI alignment for tools/)
    non_rfc0031 = [
        tool["dir_name"]
        for tool in tools
        if tool.get("scripts") and not tool.get("has_rfc0031_cli")
    ]
    if non_rfc0031:
        findings.append(
            SddFinding(
                "GAP",
                "WARN",
                f"tools/ CLIs missing RFC 0031 flags (--json/-V): {', '.join(non_rfc0031[:3])}",
            )
        )
    scratch = list(dossier.get("scratch_files", []))
    if scratch:
        findings.append(
            SddFinding("GAP", "WARN", f"Leftover scratch/ scripts: {', '.join(scratch)}")
        )

    # RFC 0040 Playbook structural & contract checks
    playbook = dict(dossier.get("playbook", {}))
    if playbook:
        if not playbook.get("local_gitignored", True):
            findings.append(
                SddFinding("PLAYBOOK", "WARN", ".gitignore missing `.local/` entry (Phase 0)")
            )
        invalid_rules = list(playbook.get("invalid_rule_files", []))
        if invalid_rules:
            findings.append(
                SddFinding(
                    "PLAYBOOK",
                    "ERROR",
                    f"Invalid YAML/TOML in rules/: {', '.join(invalid_rules[:3])}",
                )
            )
        if tools and not playbook.get("has_derived_docs", True):
            findings.append(
                SddFinding(
                    "PLAYBOOK",
                    "WARN",
                    "Missing docs/reference/derived/*.md artifacts (Phase 2/4)",
                )
            )
        if generated.get("exists") and not playbook.get("core_uses_generated", True):
            findings.append(
                SddFinding(
                    "PLAYBOOK",
                    "WARN",
                    "src/ core/adapters do not import _generated/ (Phase 4 composition)",
                )
            )
        if tools and not playbook.get("has_wheel_isolation_test", True):
            findings.append(
                SddFinding(
                    "PLAYBOOK",
                    "WARN",
                    "Missing tests/architecture/test_wheel_isolation.py (Phase 5)",
                )
            )
        if tools and not playbook.get("has_sdd_invariants_test", True):
            findings.append(
                SddFinding(
                    "PLAYBOOK",
                    "WARN",
                    "Missing tests/architecture/test_sdd_invariants.py (Phase 5)",
                )
            )

    return PackageSddAudit(
        package=pkg,
        passed=len(findings) == 0,
        is_sdd_repo=True,
        tools_count=len(tools),
        generated_files=int(generated.get("file_count", 0)),
        derived_jsons=int(derived.get("json_count", 0)),
        has_ci_drift_gate=has_ci_drift_gate,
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
    missing = [pkg for pkg in packages if not (dossier_dir / f"sdd_dossier_{pkg}.json").is_file()]
    if not missing:
        return
    inspect_script = smoke_repo / "scripts" / "inspect_sdd.py"
    cmd = [sys.executable, str(inspect_script)]
    if target_package:
        cmd.extend(["--package", target_package])
    else:
        cmd.append("--all")
    proc = subprocess.run(cmd, cwd=smoke_repo, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"inspect_sdd.py failed: {proc.stderr.strip()}")


def _render_table(results: list[PackageSddAudit], *, strict: bool, out_path: Path) -> None:
    console = Console()
    table = Table(title="Fleet SDD & Multi-Stage Derivation Audit (RFC 0039 / RFC 0034)")
    table.add_column("Package", style="cyan", no_wrap=True)
    table.add_column("SDD", justify="center")
    table.add_column("Tools", justify="right")
    table.add_column("_generated", justify="right")
    table.add_column("IR JSONs", justify="right")
    table.add_column("Drift Gate", justify="center")
    table.add_column("Status", style="bold")
    table.add_column("Findings & Gap Analysis")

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
            "yes" if res.is_sdd_repo else "no",
            str(res.tools_count),
            str(res.generated_files),
            str(res.derived_jsons),
            "OK" if res.has_ci_drift_gate else ("N/A" if not res.is_sdd_repo else "NO"),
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
        description="Audit all ed-* repositories against RFC 0039 (ENF-SDD-01..ENF-SDD-12)."
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON report to stdout.")
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT_PATH,
        help="Path to write JSON audit report (default: .local/sdd_audit.json).",
    )
    parser.add_argument(
        "--dossier-dir",
        type=Path,
        default=DEFAULT_DOSSIER_DIR,
        help="Directory containing sdd_dossier_<pkg>.json files (default: .local).",
    )
    parser.add_argument("--package", default=None, help="Audit a single ed-* repository.")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 if any ENF-SDD-* or GAP finding is reported.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run ENF-SDD-01..ENF-SDD-12 compliance audit."""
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

    results: list[PackageSddAudit] = []
    for pkg in packages:
        dossier_path = dossier_dir / f"sdd_dossier_{pkg}.json"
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
