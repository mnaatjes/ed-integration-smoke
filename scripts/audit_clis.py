"""Fleet CLI compliance gate evaluating CLI-01 through CLI-10 (RFC 0031).

Audits the ed-* packages that expose a runtime or workbench CLI
(ed-telemetry, ed-harness, ed-integration-smoke), prints a Rich summary table,
and writes detailed investigation data to JSON (.local/cli_audit_dossier.json).
"""

from __future__ import annotations

import argparse
import importlib
import importlib.metadata
import os
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.table import Table

DEFAULT_DOSSIER_PATH = Path(".local/cli_audit_dossier.json")
GLOBAL_FLAGS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("-V/--version", ("-V", "--version")),
    ("--json", ("--json",)),
    ("--plain", ("--plain",)),
    ("-q/--quiet", ("-q", "--quiet")),
    ("-v/--verbose", ("-v", "--verbose")),
    ("--no-color", ("--no-color",)),
)
EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")


@dataclass(frozen=True, slots=True)
class CliTargetSpec:
    """Definition of an ed-* package CLI to audit."""

    package: str
    entrypoint_label: str
    bin_name: str | None
    script_relpath: str | None
    module_hints: tuple[str, ...]


CLI_TARGETS: tuple[CliTargetSpec, ...] = (
    CliTargetSpec(
        package="ed-telemetry",
        entrypoint_label="ed-telemetry",
        bin_name="ed-telemetry",
        script_relpath=None,
        module_hints=(
            "ed_telemetry.bootstrap.container",
            "ed_telemetry.adapters.driving.cli.main",
            "ed_telemetry.adapters.driving.cli.ui",
        ),
    ),
    CliTargetSpec(
        package="ed-harness",
        entrypoint_label="ed-harness",
        bin_name="ed-harness",
        script_relpath=None,
        module_hints=("ed_harness.bootstrap.cli", "ed_harness.bootstrap.cli_ui"),
    ),
    CliTargetSpec(
        package="ed-integration-smoke",
        entrypoint_label="scripts/session.py",
        bin_name=None,
        script_relpath="scripts/session.py",
        module_hints=(
            "scripts.session",
            "scripts.lib.ui.console",
            "scripts.lib.ui.components",
            "scripts.lib.ui.theme",
        ),
    ),
)


@dataclass(frozen=True, slots=True)
class CliFinding:
    """Single CLI-01..CLI-10 compliance finding."""

    rule: str
    severity: str  # WARN | PASS
    message: str


@dataclass(frozen=True, slots=True)
class ProbeResult:
    """Captured subprocess probe result."""

    args: list[str]
    returncode: int | None
    timed_out: bool
    stdout: str
    stderr: str


@dataclass(frozen=True, slots=True)
class DocsAudit:
    """CLI-to-Diataxis documentation drift report for one package."""

    docs_dir_exists: bool
    doc_files_scanned: list[str]
    subcommands: list[str]
    cli_flags: list[str]
    undocumented_flags: list[str]
    stale_doc_flags: list[str]


@dataclass(frozen=True, slots=True)
class PackageCliAudit:
    """Aggregated CLI audit result and investigation dossier for one package."""

    package: str
    entrypoint: str
    passed: bool
    findings: list[CliFinding]
    probes: dict[str, ProbeResult]
    missing_flags: list[str]
    source_signals: dict[str, bool]
    docs_audit: DocsAudit


def _resolve_command(spec: CliTargetSpec, repo_root: Path) -> list[str] | None:
    """Resolve executable command list for a CLI target."""
    if spec.script_relpath is not None:
        script_path = repo_root / spec.script_relpath
        if script_path.is_file():
            return [sys.executable, str(script_path)]
        return None
    if spec.bin_name is not None:
        venv_bin = Path(sys.executable).parent / spec.bin_name
        if venv_bin.is_file():
            return [str(venv_bin)]
    return None


def _run_probe(cmd: list[str], extra_args: list[str], cwd: Path) -> ProbeResult:
    """Run a non-interactive CLI probe with a short timeout."""
    env = dict(os.environ)
    env["NO_COLOR"] = "1"
    env["TERM"] = "dumb"
    try:
        proc = subprocess.run(
            [*cmd, *extra_args],
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=4,
            check=False,
        )
        return ProbeResult(
            args=extra_args,
            returncode=proc.returncode,
            timed_out=False,
            stdout=proc.stdout,
            stderr=proc.stderr,
        )
    except subprocess.TimeoutExpired as exc:
        out = (
            exc.stdout.decode("utf-8", errors="replace")
            if isinstance(exc.stdout, bytes)
            else (exc.stdout or "")
        )
        err = (
            exc.stderr.decode("utf-8", errors="replace")
            if isinstance(exc.stderr, bytes)
            else (exc.stderr or "")
        )
        return ProbeResult(
            args=extra_args,
            returncode=None,
            timed_out=True,
            stdout=out,
            stderr=err,
        )


def _load_source_corpus(spec: CliTargetSpec, repo_root: Path) -> str:
    """Collect Python source text from the target's CLI and UI helper modules."""
    chunks: list[str] = []
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))
    for mod_name in spec.module_hints:
        try:
            mod = importlib.import_module(mod_name)
            mod_file = getattr(mod, "__file__", None)
            if mod_file and Path(mod_file).is_file():
                chunks.append(Path(mod_file).read_text(encoding="utf-8", errors="replace"))
        except Exception:
            continue
    return "\n".join(chunks)


_SUBCMD_CHOICE_RE = re.compile(r"\{([a-z0-9_,-]+)\}")
_LONG_FLAG_RE = re.compile(r"(?<![A-Za-z0-9_-])--([a-z][a-z0-9-]+)")


def _extract_subcommands(help_text: str) -> list[str]:
    """Extract subcommand names from argparse choice blocks like {live,replay,down}."""
    subcommands: set[str] = set()
    for match in _SUBCMD_CHOICE_RE.finditer(help_text):
        for token in match.group(1).split(","):
            name = token.strip()
            if name and name != "help":
                subcommands.add(name)
    return sorted(subcommands)


def _extract_long_flags(text: str) -> set[str]:
    """Extract unique --long-flag tokens from help or documentation text."""
    return {f"--{m.group(1)}" for m in _LONG_FLAG_RE.finditer(text) if m.group(1) != "help"}


def _audit_docs(
    spec: CliTargetSpec,
    repo_root: Path,
    cmd: list[str] | None,
    help_text: str,
) -> DocsAudit:
    """Compare live CLI flags/subcommands against package Diataxis docs/."""
    subcommands = _extract_subcommands(help_text)
    cli_flags = _extract_long_flags(help_text)

    if cmd is not None:
        for sub in subcommands:
            sub_probe = _run_probe(cmd, [sub, "--help"], repo_root)
            if sub_probe.returncode == 0:
                cli_flags.update(_extract_long_flags(sub_probe.stdout + "\n" + sub_probe.stderr))

    pkg_root = repo_root if spec.package == repo_root.name else repo_root.parent / spec.package
    docs_dir = pkg_root / "docs"
    if not docs_dir.is_dir():
        return DocsAudit(
            docs_dir_exists=False,
            doc_files_scanned=[],
            subcommands=subcommands,
            cli_flags=sorted(cli_flags),
            undocumented_flags=sorted(cli_flags),
            stale_doc_flags=[],
        )

    markers = {spec.entrypoint_label, spec.package}
    if spec.script_relpath:
        markers.add(Path(spec.script_relpath).name)

    scanned_files: list[str] = []
    doc_flags: set[str] = set()
    for md_path in sorted(docs_dir.rglob("*.md")):
        content = md_path.read_text(encoding="utf-8", errors="replace")
        if not any(marker in content for marker in markers):
            continue
        scanned_files.append(str(md_path.relative_to(pkg_root)))
        doc_flags.update(_extract_long_flags(content))

    return DocsAudit(
        docs_dir_exists=True,
        doc_files_scanned=scanned_files,
        subcommands=subcommands,
        cli_flags=sorted(cli_flags),
        undocumented_flags=sorted(cli_flags - doc_flags),
        stale_doc_flags=sorted(doc_flags - cli_flags),
    )


def _audit_target(spec: CliTargetSpec, repo_root: Path) -> PackageCliAudit:
    """Evaluate CLI-01..CLI-10 for a single package CLI."""
    findings: list[CliFinding] = []
    probes: dict[str, ProbeResult] = {}
    cmd = _resolve_command(spec, repo_root)

    if cmd is None:
        findings.append(
            CliFinding("SKIP", "WARN", f"Entrypoint '{spec.entrypoint_label}' not found")
        )
        return PackageCliAudit(
            package=spec.package,
            entrypoint=spec.entrypoint_label,
            passed=False,
            findings=findings,
            probes=probes,
            missing_flags=[label for label, _ in GLOBAL_FLAGS],
            source_signals={},
            docs_audit=_audit_docs(spec, repo_root, None, ""),
        )

    bare = _run_probe(cmd, [], repo_root)
    help_flag = _run_probe(cmd, ["--help"], repo_root)
    help_sub = _run_probe(cmd, ["help"], repo_root)
    probes["bare"] = bare
    probes["--help"] = help_flag
    probes["help"] = help_sub

    # CLI-01: Safe no-arg orientation (exit 0)
    if bare.timed_out:
        findings.append(
            CliFinding(
                "CLI-01",
                "WARN",
                "Bare invocation timed out (started work instead of orientation help)",
            )
        )
    elif bare.returncode != 0 or not (bare.stdout.strip() or bare.stderr.strip()):
        findings.append(
            CliFinding(
                "CLI-01",
                "WARN",
                f"Bare invocation exited {bare.returncode} instead of orientation help (0)",
            )
        )

    bare_v = _run_probe(cmd, ["-v"], repo_root)
    probes["-v"] = bare_v
    if bare_v.timed_out or bare_v.returncode != 0:
        findings.append(
            CliFinding(
                "CLI-01",
                "WARN",
                f"Bare -v invocation failed (exit={bare_v.returncode}, timeout={bare_v.timed_out})",
            )
        )

    # CLI-02: clig.dev/#help formatting, Examples:, Docs/Issues, help subcommand
    help_text = help_flag.stdout + "\n" + help_flag.stderr
    if help_flag.returncode != 0:
        findings.append(CliFinding("CLI-02", "WARN", f"--help exited {help_flag.returncode}"))
    else:
        if "examples:" not in help_text.lower():
            findings.append(CliFinding("CLI-02", "WARN", "--help missing 'Examples:' block"))
        if (
            "docs" not in help_text.lower()
            and "issues" not in help_text.lower()
            and "http" not in help_text.lower()
        ):
            findings.append(
                CliFinding("CLI-02", "WARN", "--help missing Docs & Support / issues reference")
            )

    if help_sub.timed_out or help_sub.returncode != 0:
        findings.append(
            CliFinding(
                "CLI-02",
                "WARN",
                f"'help' subcommand failed (exit={help_sub.returncode}, "
                f"timeout={help_sub.timed_out})",
            )
        )

    # CLI-03: Standard global flags
    missing_flags: list[str] = []
    for label, tokens in GLOBAL_FLAGS:
        if not any(tok in help_text for tok in tokens):
            missing_flags.append(label)
    if missing_flags:
        findings.append(
            CliFinding(
                "CLI-03", "WARN", f"Missing global flags in --help: {', '.join(missing_flags)}"
            )
        )

    if "-V/--version" not in missing_flags:
        if "-V" not in help_text or "--version" not in help_text:
            findings.append(
                CliFinding(
                    "CLI-03",
                    "WARN",
                    "Both -V and --version must be exposed (reserving -v for --verbose)",
                )
            )
        ver_probe = _run_probe(cmd, ["--version"], repo_root)
        short_ver_probe = _run_probe(cmd, ["-V"], repo_root)
        probes["--version"] = ver_probe
        probes["-V"] = short_ver_probe
        try:
            expected_ver = importlib.metadata.version(spec.package)
        except importlib.metadata.PackageNotFoundError:
            expected_ver = ""
        if ver_probe.returncode != 0 or not ver_probe.stdout.strip():
            findings.append(
                CliFinding("CLI-03", "WARN", f"--version exited {ver_probe.returncode}")
            )
        elif expected_ver and expected_ver not in ver_probe.stdout:
            findings.append(
                CliFinding(
                    "CLI-03",
                    "WARN",
                    f"--version output does not match SSoT version {expected_ver}",
                )
            )
        if short_ver_probe.returncode != 0:
            findings.append(
                CliFinding("CLI-03", "WARN", f"-V exited {short_ver_probe.returncode}")
            )

    corpus = _load_source_corpus(spec, repo_root)
    signals = {
        "output_mode_precedence": (
            "OutputMode" in corpus
            or ("--json" in corpus and "--plain" in corpus and "--quiet" in corpus)
        ),
        "color_tty_gating": ("NO_COLOR" in corpus and ("TERM" in corpus or "no_color" in corpus)),
        "semantic_palette": (
            "WORKBENCH_THEME" in corpus
            or ("bold green" in corpus and "bold red" in corpus and "dim" in corpus)
        ),
        "ascii_status_tokens": ("[OK]" in corpus or "STATUS_TOKENS" in corpus),
        "no_emojis": not bool(EMOJI_RE.search(help_text) or EMOJI_RE.search(corpus)),
        "borderless_tables": ("box=None" in corpus or "kv_table" in corpus),
        "section_rules": ("Rule(" in corpus or "section_rule" in corpus),
        "gated_progress": (
            ("Progress" in corpus or "create_progress" in corpus)
            and ("disable" in corpus or "transient" in corpus)
        ),
        "dim_progress_style": ("dim" in corpus or "muted" in corpus),
        "error_boundary": ("except Exception" in corpus and "stderr" in corpus),
        "error_log_and_issues": (".local/logs" in corpus or "_error_" in corpus)
        and ("issues" in corpus.lower()),
    }

    if not signals["output_mode_precedence"]:
        findings.append(
            CliFinding(
                "CLI-04",
                "WARN",
                "Missing OutputMode / deterministic --json > --plain > --quiet precedence",
            )
        )
    if not signals["color_tty_gating"] or not signals["semantic_palette"]:
        findings.append(
            CliFinding(
                "CLI-05",
                "WARN",
                "Missing semantic palette or NO_COLOR / TERM=dumb / --no-color TTY gating",
            )
        )
    if not signals["no_emojis"]:
        findings.append(
            CliFinding("CLI-06", "WARN", "Emoji characters detected in CLI help or source")
        )
    elif not signals["ascii_status_tokens"]:
        findings.append(
            CliFinding("CLI-06", "WARN", "Missing ASCII status tokens ([OK]/[WARN]/[ERR])")
        )
    if not signals["borderless_tables"] or not signals["section_rules"]:
        findings.append(
            CliFinding(
                "CLI-07",
                "WARN",
                "Missing borderless table helper (box=None / kv_table) or Rule dividers",
            )
        )
    if not signals["gated_progress"] or not signals["dim_progress_style"]:
        findings.append(
            CliFinding(
                "CLI-08",
                "WARN",
                "Missing TTY-gated Progress helper (disable= / transient=True) or dim styling",
            )
        )
    if not signals["error_boundary"]:
        findings.append(
            CliFinding(
                "CLI-09", "WARN", "Missing structured main() error boundary routing to stderr"
            )
        )
    if not signals["error_log_and_issues"]:
        findings.append(
            CliFinding(
                "CLI-10", "WARN", "Missing unexpected error log file (.local/logs/) and issues URL"
            )
        )

    docs_audit = _audit_docs(spec, repo_root, cmd, help_text)
    for subcmd in docs_audit.subcommands:
        sub_probe = _run_probe(cmd, [subcmd, "--help"], repo_root)
        if sub_probe.timed_out or sub_probe.returncode != 0:
            findings.append(
                CliFinding(
                    "CLI-02",
                    "WARN",
                    f"Subcommand '{subcmd} --help' failed (exit={sub_probe.returncode})",
                )
            )

    pkg_root = repo_root if spec.package == repo_root.name else repo_root.parent / spec.package
    if pkg_root.is_dir():
        cli_tests = list((pkg_root / "tests").rglob("test_cli*.py"))
        if not cli_tests:
            findings.append(
                CliFinding("CLI-09", "WARN", "Missing offline tests/**/test_cli*.py suite")
            )

    return PackageCliAudit(
        package=spec.package,
        entrypoint=spec.entrypoint_label,
        passed=len(findings) == 0,
        findings=findings,
        probes=probes,
        missing_flags=missing_flags,
        source_signals=signals,
        docs_audit=docs_audit,
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Audit ed-* package CLIs against RFC 0031 (CLI-01..CLI-10)."
    )
    parser.add_argument("--json", action="store_true", help="Emit JSON report to stdout.")
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_DOSSIER_PATH,
        help=(
            "Path to write detailed JSON investigation dossier "
            "(default: .local/cli_audit_dossier.json)."
        ),
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 if any CLI-* finding is reported.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run CLI-01..CLI-10 audit across fleet CLI packages."""
    args = parse_args(argv)
    repo_root = Path(__file__).resolve().parents[1]

    results = [_audit_target(spec, repo_root) for spec in CLI_TARGETS]
    total_warnings = sum(len(r.findings) for r in results)

    payload: dict[str, Any] = {
        "standard": "RFC 0031 (CLI-01..CLI-10)",
        "mode": "strict" if args.strict else "warning",
        "total_warnings": total_warnings,
        "packages": [asdict(r) for r in results],
    }

    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json_dumps(payload), encoding="utf-8")

    if args.json:
        print(json_dumps(payload))
    else:
        console = Console(highlight=False)
        table = Table(title="Fleet CLI Audit (RFC 0031 / CLI-01..CLI-10)")
        table.add_column("Package", style="bold cyan")
        table.add_column("Entrypoint")
        table.add_column("Status")
        table.add_column("Docs Drift")
        table.add_column("Findings")
        for r in results:
            status = (
                "[green]PASS[/green]" if r.passed else f"[yellow]WARN ({len(r.findings)})[/yellow]"
            )
            da = r.docs_audit
            if not da.docs_dir_exists:
                drift_text = "[yellow]No docs/[/yellow]"
            else:
                drift_text = (
                    f"undoc={len(da.undocumented_flags)}, stale={len(da.stale_doc_flags)}"
                )
            finding_text = (
                "All checks passed"
                if r.passed
                else "\n".join(f"[{f.rule}] {f.message}" for f in r.findings)
            )
            table.add_row(r.package, r.entrypoint, status, drift_text, finding_text)
        console.print(table)
        mode_label = "strict" if args.strict else "warning"
        console.print(
            f"Summary: {len(results)} CLIs audited, {total_warnings} warnings (mode={mode_label})."
        )
        if args.out is not None:
            console.print(f"Dossier saved to: {args.out}")

    if args.strict and total_warnings > 0:
        return 1
    return 0


def json_dumps(payload: dict[str, Any]) -> str:
    """Serialize payload to formatted JSON."""
    import json

    return json.dumps(payload, indent=2) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
