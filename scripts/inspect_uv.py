"""Stage 1 uv Inspector: Inspect uv workspace, lockfile, and CI hygiene (RFC 0035).

Scans all ed-* repositories in the workspace parent directory for root/nested
uv.lock files, uv lock --check status, [tool.uv.workspace] members, wheel build
isolation, [tool.uv.sources] local path overrides, CI --locked usage, and
pre-commit/verify.py guards, writing .local/uv_dossier_<pkg>.json.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from pathlib import Path
from typing import Any

DEFAULT_OUT_DIR = Path(".local")
_CODEGEN_SCRIPT_HINTS = ("extract_models.py", "compile_catalogs.py")
_FORBIDDEN_WHEEL_PREFIXES = (
    "tools/",
    "scripts/",
    "rules/",
    "schemas/",
    "tests/",
    "docs/",
    "architecture/",
    ".agents/",
)
_FORBIDDEN_WHEEL_FILES = ("GEMINI.md", "AGENTS.md")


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


def _run_git_ls_files(repo: Path, rel_path: str) -> bool:
    proc = subprocess.run(
        ["git", "-C", str(repo), "ls-files", "--error-unmatch", rel_path],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode == 0


def _run_uv_lock_check(repo: Path) -> tuple[bool, str]:
    """Run `uv lock --check` without modifying uv.lock."""
    offline_proc = subprocess.run(
        ["uv", "lock", "--check", "--offline"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    if offline_proc.returncode == 0:
        return True, ""
    stderr_lower = (offline_proc.stderr or "").lower()
    if "offline" in stderr_lower or "cache" in stderr_lower or "network" in stderr_lower:
        online_proc = subprocess.run(
            ["uv", "lock", "--check"],
            cwd=repo,
            capture_output=True,
            text=True,
            check=False,
        )
        msg = (online_proc.stderr or online_proc.stdout or "").strip()
        return online_proc.returncode == 0, msg
    msg = (offline_proc.stderr or offline_proc.stdout or "").strip()
    return False, msg


def _inspect_tools_dir(repo: Path) -> list[dict[str, Any]]:
    tools_dir = repo / "tools"
    if not tools_dir.is_dir():
        return []
    members: list[dict[str, Any]] = []
    for child in sorted(tools_dir.iterdir()):
        if not child.is_dir() or child.name.startswith(".") or child.name == "__pycache__":
            continue
        pyproject_path = child / "pyproject.toml"
        req_py: str | None = None
        pkg_name: str | None = None
        if pyproject_path.is_file():
            try:
                data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
                proj = data.get("project", {})
                pkg_name = proj.get("name")
                req_py = proj.get("requires-python")
            except Exception:
                pass
        members.append(
            {
                "dir_name": child.name,
                "package_name": pkg_name,
                "has_pyproject": pyproject_path.is_file(),
                "has_src": (child / "src").is_dir(),
                "has_tests": (child / "tests").is_dir()
                and any((child / "tests").rglob("test_*.py")),
                "requires_python": req_py,
            }
        )
    return members


def _inspect_workflows(repo: Path) -> dict[str, Any]:
    wf_dir = repo / ".github" / "workflows"
    uv_inv_path = wf_dir / "uv_invariants.yml"
    has_uv_invariants_yml = uv_inv_path.is_file()
    has_uv_invariants_wheel_check = False
    if has_uv_invariants_yml:
        uv_inv_text = uv_inv_path.read_text(encoding="utf-8")
        has_uv_invariants_wheel_check = "uv build --wheel" in uv_inv_text
    ci_path = wf_dir / "ci.yml"
    uv_sync_lines: list[str] = []
    ci_all_locked = False
    ci_has_all_packages = False
    ci_covers_tools_qa = False

    if ci_path.is_file():
        text = ci_path.read_text(encoding="utf-8")
        for line in text.splitlines():
            stripped = line.strip()
            if "uv sync" in stripped:
                uv_sync_lines.append(stripped)
        if uv_sync_lines:
            ci_all_locked = all(
                ("--locked" in line or "--frozen" in line) for line in uv_sync_lines
            )
            ci_has_all_packages = any("--all-packages" in line for line in uv_sync_lines)
        verify_py = repo / "scripts" / "verify.py"
        verify_covers_tools = (
            "scripts/verify.py" in text
            and verify_py.is_file()
            and "tools/" in verify_py.read_text(encoding="utf-8")
        )
        ci_covers_tools_qa = "tools/" in text or verify_covers_tools

    return {
        "has_ci_yml": ci_path.is_file(),
        "has_uv_invariants_yml": has_uv_invariants_yml,
        "has_uv_invariants_wheel_check": has_uv_invariants_wheel_check,
        "uv_sync_lines": uv_sync_lines,
        "ci_all_locked": ci_all_locked,
        "ci_has_all_packages": ci_has_all_packages,
        "ci_covers_tools_qa": ci_covers_tools_qa,
    }


def _inspect_built_wheel(repo: Path, pkg_mod: str) -> dict[str, Any]:
    """Build a wheel into a temp directory and inspect its zip entries."""
    with tempfile.TemporaryDirectory() as tmpdir:
        proc = subprocess.run(
            ["uv", "build", "--wheel", "--out-dir", tmpdir],
            cwd=repo,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "").strip()
            return {
                "checked": True,
                "build_ok": False,
                "build_error": err,
                "unexpected_entries": [],
                "forbidden_entries": [],
            }
        wheels = sorted(Path(tmpdir).glob("*.whl"))
        if not wheels:
            return {
                "checked": True,
                "build_ok": False,
                "build_error": "No .whl file produced by uv build --wheel",
                "unexpected_entries": [],
                "forbidden_entries": [],
            }
        with zipfile.ZipFile(wheels[0]) as zf:
            names = zf.namelist()

    unexpected: list[str] = []
    forbidden: list[str] = []
    for entry in names:
        top = entry.split("/", 1)[0]
        if not entry.startswith(f"{pkg_mod}/") and not top.endswith(".dist-info"):
            unexpected.append(entry)
        if entry.startswith(_FORBIDDEN_WHEEL_PREFIXES) or top in _FORBIDDEN_WHEEL_FILES:
            forbidden.append(entry)
        elif any(f"/{f}" in entry or entry.endswith(f"/{f}") for f in _FORBIDDEN_WHEEL_FILES):
            forbidden.append(entry)

    return {
        "checked": True,
        "build_ok": True,
        "build_error": "",
        "unexpected_entries": sorted(set(unexpected)),
        "forbidden_entries": sorted(set(forbidden)),
    }


def _inspect_local_gates(repo: Path) -> dict[str, bool]:
    pre_commit = repo / ".pre-commit-config.yaml"
    has_pre_commit_uv_check = False
    if pre_commit.is_file():
        pc_text = pre_commit.read_text(encoding="utf-8")
        has_pre_commit_uv_check = bool(
            re.search(r"uv\s+lock\s+--check", pc_text) or "uv-lock" in pc_text
        )

    verify_py = repo / "scripts" / "verify.py"
    has_verify_uv_check = False
    if verify_py.is_file():
        v_text = verify_py.read_text(encoding="utf-8")
        has_verify_uv_check = "uv" in v_text and "lock" in v_text and "--check" in v_text

    return {
        "has_pre_commit": pre_commit.is_file(),
        "has_pre_commit_uv_check": has_pre_commit_uv_check,
        "has_verify_uv_check": has_verify_uv_check,
    }


def _find_codegen_in_scripts(repo: Path) -> list[str]:
    scripts_dir = repo / "scripts"
    if not scripts_dir.is_dir():
        return []
    hits: list[str] = []
    if (scripts_dir / "pipeline").is_dir():
        hits.append("scripts/pipeline")
    for hint in _CODEGEN_SCRIPT_HINTS:
        if (scripts_dir / hint).is_file():
            hits.append(f"scripts/{hint}")
    return hits


def inspect_repo(
    repo: Path,
    *,
    skip_lock_check: bool = False,
    skip_wheel_check: bool = False,
) -> dict[str, Any]:
    """Inspect a single ed-* repository and return its uv dossier dict."""
    pyproject_data = tomllib.loads((repo / "pyproject.toml").read_text(encoding="utf-8"))
    project = pyproject_data.get("project", {})
    tool = pyproject_data.get("tool", {})
    uv_cfg = tool.get("uv", {})
    uv_sources = uv_cfg.get("sources", {})
    workspace_members = list(uv_cfg.get("workspace", {}).get("members", []))

    hatch_wheel = tool.get("hatch", {}).get("build", {}).get("targets", {}).get("wheel", {})
    wheel_packages = list(hatch_wheel.get("packages", []))
    setuptools_where = list(
        tool.get("setuptools", {}).get("packages", {}).get("find", {}).get("where", [])
    )
    build_backend = str(pyproject_data.get("build-system", {}).get("build-backend", ""))

    local_path_overrides: list[str] = []
    if isinstance(uv_sources, dict):
        for dep_name, spec in uv_sources.items():
            if isinstance(spec, dict) and "path" in spec:
                local_path_overrides.append(f"{dep_name}={spec['path']}")
            elif isinstance(spec, list):
                for item in spec:
                    if isinstance(item, dict) and "path" in item:
                        local_path_overrides.append(f"{dep_name}={item['path']}")

    root_deps = [str(d) for d in project.get("dependencies", [])]
    nested_uv_locks = (
        sorted(str(p.relative_to(repo)) for p in (repo / "tools").rglob("uv.lock"))
        if (repo / "tools").is_dir()
        else []
    )

    if skip_lock_check:
        lock_check_ok, lock_check_error = True, ""
    else:
        lock_check_ok, lock_check_error = _run_uv_lock_check(repo)

    pkg_mod = repo.name.replace("-", "_")
    if skip_wheel_check or repo.name == "ed-integration-smoke":
        built_wheel: dict[str, Any] = {
            "checked": False,
            "build_ok": True,
            "build_error": "",
            "unexpected_entries": [],
            "forbidden_entries": [],
        }
    else:
        built_wheel = _inspect_built_wheel(repo, pkg_mod)

    tools_members = _inspect_tools_dir(repo)
    tool_pkg_names = {
        str(m["package_name"]).lower() for m in tools_members if m.get("package_name")
    }
    root_depends_on_tools = [
        dep
        for dep in root_deps
        if re.split(r"[<>=!~;\s\[]", dep.strip())[0].lower() in tool_pkg_names
    ]

    return {
        "package": repo.name,
        "repo_path": str(repo),
        "requires_python": project.get("requires-python"),
        "build_backend": build_backend,
        "root_uv_lock_exists": (repo / "uv.lock").is_file(),
        "root_uv_lock_tracked": _run_git_ls_files(repo, "uv.lock"),
        "nested_uv_locks": nested_uv_locks,
        "lock_check_ok": lock_check_ok,
        "lock_check_error": lock_check_error,
        "workspace_members": workspace_members,
        "tools_members": tools_members,
        "root_depends_on_tools": root_depends_on_tools,
        "local_path_overrides": local_path_overrides,
        "wheel_packages": wheel_packages,
        "setuptools_where": setuptools_where,
        "built_wheel": built_wheel,
        "workflows": _inspect_workflows(repo),
        "local_gates": _inspect_local_gates(repo),
        "codegen_in_scripts": _find_codegen_in_scripts(repo),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    parser = argparse.ArgumentParser(
        description="Inspect uv workspace, lockfile, and CI hygiene across ed-* repos (RFC 0035)."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--all", action="store_true", help="Inspect all ed-* repositories.")
    group.add_argument("--package", default=None, help="Inspect a single ed-* repository.")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="Output directory for uv_dossier_<pkg>.json (default: .local).",
    )
    parser.add_argument(
        "--skip-lock-check",
        action="store_true",
        help="Skip executing `uv lock --check` (useful in offline unit tests).",
    )
    parser.add_argument(
        "--skip-wheel-check",
        action="store_true",
        help="Skip executing `uv build --wheel` inspection (useful in offline unit tests).",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run Stage 1 uv inspection."""
    args = parse_args(argv)
    smoke_repo = Path(__file__).resolve().parents[1]
    workspace_root = smoke_repo.parent
    out_dir = args.out_dir if args.out_dir.is_absolute() else smoke_repo / args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    repos = _discover_repos(workspace_root, package=None if args.all else args.package)
    if not repos:
        print(f"[ERR] No matching ed-* repositories found in {workspace_root}", file=sys.stderr)
        return 1

    for repo in repos:
        dossier = inspect_repo(
            repo,
            skip_lock_check=args.skip_lock_check,
            skip_wheel_check=args.skip_wheel_check,
        )
        out_path = out_dir / f"uv_dossier_{repo.name}.json"
        payload = json.dumps(dossier, indent=2) + "\n"
        out_path.write_text(payload, encoding="utf-8")
        is_ws = bool(dossier["workspace_members"])
        tools_cnt = len(dossier["tools_members"])
        print(
            f"[OK] {repo.name} -> {out_path.relative_to(smoke_repo)} "
            f"(workspace={is_ws}, tools={tools_cnt}, "
            f"lock_ok={dossier['lock_check_ok']})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
