"""Offline unit tests for Stage 1 & Stage 2 uv workspace/lockfile audit scripts."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from scripts.audit_uv import audit_from_dossier
from scripts.inspect_uv import inspect_repo


def _compliant_dossier(pkg: str = "ed-sample") -> dict[str, Any]:
    return {
        "package": pkg,
        "repo_path": f"/tmp/{pkg}",
        "requires_python": ">=3.13",
        "root_uv_lock_exists": True,
        "root_uv_lock_tracked": True,
        "nested_uv_locks": [],
        "lock_check_ok": True,
        "lock_check_error": "",
        "workspace_members": [],
        "tools_members": [],
        "root_depends_on_tools": [],
        "local_path_overrides": [],
        "wheel_packages": [f"src/{pkg.replace('-', '_')}"],
        "built_wheel": {
            "checked": True,
            "build_ok": True,
            "build_error": "",
            "unexpected_entries": [],
            "forbidden_entries": [],
        },
        "workflows": {
            "has_ci_yml": True,
            "has_uv_invariants_yml": True,
            "has_uv_invariants_wheel_check": True,
            "uv_sync_lines": ["uv sync --all-extras --locked"],
            "ci_all_locked": True,
            "ci_has_all_packages": False,
            "ci_covers_tools_qa": False,
        },
        "local_gates": {
            "has_pre_commit": True,
            "has_pre_commit_uv_check": True,
            "has_verify_uv_check": True,
        },
        "codegen_in_scripts": [],
    }


def test_compliant_dossier_passes_all_uv_rules() -> None:
    """Fully compliant dossier emits zero UV-* findings."""
    result = audit_from_dossier(_compliant_dossier())
    assert result.passed is True
    assert result.findings == []


def test_detects_nested_lock_drift_unlocked_ci_and_local_path_override() -> None:
    """Audit detects UV-01, UV-02, UV-03, UV-04, UV-05, UV-07, UV-08, UV-09, UV-10, UV-11."""
    dossier = _compliant_dossier("ed-broken")
    dossier["nested_uv_locks"] = ["tools/subtool/uv.lock"]
    dossier["lock_check_ok"] = False
    dossier["lock_check_error"] = "The lockfile needs to be updated"
    dossier["local_path_overrides"] = ["ed-models=../ed-models"]
    dossier["wheel_packages"] = []
    dossier["root_depends_on_tools"] = ["ed-subtool"]
    dossier["tools_members"] = [
        {
            "dir_name": "subtool",
            "package_name": "ed-subtool",
            "has_pyproject": True,
            "has_src": True,
            "has_tests": False,
            "requires_python": None,
        }
    ]
    dossier["workflows"] = {
        "has_ci_yml": True,
        "has_uv_invariants_yml": False,
        "has_uv_invariants_wheel_check": False,
        "uv_sync_lines": ["uv sync --all-extras"],
        "ci_all_locked": False,
        "ci_has_all_packages": False,
        "ci_covers_tools_qa": False,
    }
    dossier["local_gates"]["has_pre_commit_uv_check"] = False
    dossier["codegen_in_scripts"] = ["scripts/extract_models.py"]

    result = audit_from_dossier(dossier)
    assert result.passed is False
    rules = {f.rule for f in result.findings}
    assert {
        "UV-01",
        "UV-02",
        "UV-03",
        "UV-04",
        "UV-05",
        "UV-06",
        "UV-07",
        "UV-09",
        "UV-10",
        "UV-11",
    } <= rules


def test_detects_built_wheel_unexpected_and_forbidden_entries() -> None:
    """Audit detects UV-12 unexpected entries and UV-13 forbidden LLM/build paths in .whl."""
    dossier = _compliant_dossier("ed-leaker")
    dossier["built_wheel"] = {
        "checked": True,
        "build_ok": True,
        "build_error": "",
        "unexpected_entries": ["tools/helper.py", ".agents/skills/verify-all/SKILL.md"],
        "forbidden_entries": ["tools/helper.py", ".agents/skills/verify-all/SKILL.md", "GEMINI.md"],
    }
    result = audit_from_dossier(dossier)
    assert result.passed is False
    rules = {f.rule for f in result.findings}
    assert {"UV-12", "UV-13"} <= rules


def test_inspect_repo_parses_workspace_and_overrides(tmp_path: Path) -> None:
    """inspect_repo extracts workspace members, local path overrides, and nested uv.lock."""
    repo = tmp_path / "ed-demo"
    (repo / "tools" / "my-tool" / "src" / "my_tool").mkdir(parents=True)
    (repo / "tools" / "my-tool" / "tests").mkdir(parents=True)
    (repo / "tools" / "my-tool" / "tests" / "test_ok.py").write_text("def test_ok(): pass\n")
    (repo / "tools" / "my-tool" / "uv.lock").write_text("version = 1\n")
    (repo / "tools" / "my-tool" / "pyproject.toml").write_text(
        '[project]\nname = "my-tool"\nversion = "0.1.0"\nrequires-python = ">=3.13"\n',
        encoding="utf-8",
    )
    (repo / "uv.lock").write_text("version = 1\n")
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "ed-demo"\nversion = "0.1.0"\nrequires-python = ">=3.13"\n'
        "dependencies = []\n"
        '[tool.uv.workspace]\nmembers = ["tools/*"]\n'
        '[tool.uv.sources]\ned-models = { path = "../ed-models" }\n'
        '[tool.hatch.build.targets.wheel]\npackages = ["src/ed_demo"]\n',
        encoding="utf-8",
    )
    (repo / ".github" / "workflows").mkdir(parents=True)
    (repo / ".github" / "workflows" / "ci.yml").write_text(
        "run: uv sync --all-extras --all-packages --locked\n",
        encoding="utf-8",
    )

    dossier = inspect_repo(repo, skip_lock_check=True, skip_wheel_check=True)
    assert dossier["package"] == "ed-demo"
    assert dossier["workspace_members"] == ["tools/*"]
    assert dossier["nested_uv_locks"] == ["tools/my-tool/uv.lock"]
    assert dossier["local_path_overrides"] == ["ed-models=../ed-models"]
    assert dossier["workflows"]["ci_all_locked"] is True
    assert dossier["workflows"]["ci_has_all_packages"] is True
    assert len(dossier["tools_members"]) == 1
    assert dossier["tools_members"][0]["has_tests"] is True
