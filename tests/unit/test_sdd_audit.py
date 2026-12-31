"""Offline unit tests for Stage 1 & Stage 2 SDD and Multi-Stage Derivation audit scripts."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from scripts.audit_sdd import audit_from_dossier
from scripts.inspect_sdd import inspect_repo


def _compliant_sdd_dossier(pkg: str = "ed-sdd-ok") -> dict[str, Any]:
    return {
        "package": pkg,
        "is_sdd_repo": True,
        "has_workspace": True,
        "has_rules": True,
        "has_schemas": False,
        "has_core_codegen": False,
        "spec_files_in_src": [],
        "src_imports_tools": [],
        "generated": {
            "exists": True,
            "file_count": 2,
            "missing_banner": [],
            "forbidden_imports": [],
            "nondeterministic_calls": [],
        },
        "derived_data": {
            "exists": True,
            "json_count": 1,
            "missing_fingerprints": [],
        },
        "tools": [
            {
                "dir_name": "ed-demo-compiler",
                "scripts": ["ed-demo-compile"],
                "has_pyproject": True,
                "has_src": True,
                "has_tests": True,
                "has_check_cmd": True,
                "has_rfc0031_cli": True,
                "has_gate": True,
                "reads_derived_md": False,
                "cyclic_generated_read": False,
            }
        ],
        "codegen_in_scripts": [],
        "scratch_files": [],
        "has_ci_drift_gate": True,
        "has_ci_tools_qa": True,
    }


def test_compliant_sdd_dossier_passes() -> None:
    """Compliant SDD dossier emits zero findings."""
    res = audit_from_dossier(_compliant_sdd_dossier())
    assert res.passed is True
    assert res.findings == []


def test_non_sdd_repo_passes() -> None:
    """Repositories without SDD/codegen surfaces pass cleanly."""
    dossier = _compliant_sdd_dossier("ed-plain")
    dossier["is_sdd_repo"] = False
    res = audit_from_dossier(dossier)
    assert res.passed is True
    assert res.is_sdd_repo is False


def test_detects_all_enf_sdd_and_gap_violations() -> None:
    """Audit detects ENF-SDD-01..11 and GAP findings."""
    dossier = _compliant_sdd_dossier("ed-broken")
    dossier["has_workspace"] = False
    dossier["has_core_codegen"] = True
    dossier["codegen_in_scripts"] = ["scripts/extract_models.py"]
    dossier["spec_files_in_src"] = ["src/ed_broken/rules.yaml"]
    dossier["src_imports_tools"] = ["src/ed_broken/core/use.py -> tools.helper"]
    dossier["generated"] = {
        "exists": True,
        "file_count": 1,
        "missing_banner": ["src/ed_broken/_generated/models.py"],
        "forbidden_imports": ["src/ed_broken/_generated/models.py -> ed_broken.core.x"],
        "nondeterministic_calls": ["src/ed_broken/_generated/models.py:uuid4"],
    }
    dossier["derived_data"] = {
        "exists": True,
        "json_count": 1,
        "missing_fingerprints": ["data/derived/out.json"],
    }
    dossier["tools"] = [
        {
            "dir_name": "ed-demo-compiler",
            "scripts": ["ed-demo-compile"],
            "has_pyproject": True,
            "has_src": True,
            "has_tests": False,
            "has_check_cmd": False,
            "has_rfc0031_cli": False,
            "has_gate": False,
            "reads_derived_md": True,
            "cyclic_generated_read": True,
        }
    ]
    dossier["scratch_files"] = ["scratch/probe.py"]
    dossier["has_ci_drift_gate"] = False
    dossier["has_ci_tools_qa"] = False

    res = audit_from_dossier(dossier)
    assert res.passed is False
    rules = {f.rule for f in res.findings}
    expected = {
        "ENF-SDD-01",
        "ENF-SDD-02",
        "ENF-SDD-03",
        "ENF-SDD-04",
        "ENF-SDD-05",
        "ENF-SDD-06",
        "ENF-SDD-07",
        "ENF-SDD-08",
        "ENF-SDD-09",
        "ENF-SDD-10",
        "ENF-SDD-11",
        "GAP",
    }
    assert expected <= rules


def test_detects_playbook_checklist_gaps() -> None:
    """Audit detects RFC 0040 Playbook structural and rule-syntax gaps."""
    dossier = _compliant_sdd_dossier("ed-playbook-gap")
    dossier["playbook"] = {
        "local_gitignored": False,
        "invalid_rule_files": ["rules/bad.yaml"],
        "has_derived_docs": False,
        "core_uses_generated": False,
        "has_wheel_isolation_test": False,
        "has_sdd_invariants_test": False,
    }
    res = audit_from_dossier(dossier)
    assert res.passed is False
    playbook_msgs = [f.message for f in res.findings if f.rule == "PLAYBOOK"]
    assert len(playbook_msgs) == 6


def test_inspect_repo_scans_generated_and_derived(tmp_path: Path) -> None:
    """inspect_repo detects missing _generated banner, forbidden imports, and fingerprints."""
    repo = tmp_path / "ed-demo"
    gen = repo / "src" / "ed_demo" / "_generated"
    gen.mkdir(parents=True)
    (gen / "models.py").write_text(
        "from ed_demo.core import something\nX = 1\n",
        encoding="utf-8",
    )
    derived = repo / "data" / "derived" / "stage_a"
    derived.mkdir(parents=True)
    (derived / "ir.json").write_text('{"items": []}\n', encoding="utf-8")
    (repo / "rules").mkdir()
    (repo / "rules" / "bad.yaml").write_text("a: [unclosed\n", encoding="utf-8")
    (repo / ".gitignore").write_text(".local/\n", encoding="utf-8")
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "ed-demo"\nversion = "0.1.0"\n',
        encoding="utf-8",
    )

    dossier = inspect_repo(repo)
    assert dossier["is_sdd_repo"] is True
    assert dossier["generated"]["missing_banner"] == ["src/ed_demo/_generated/models.py"]
    assert dossier["generated"]["forbidden_imports"] == [
        "src/ed_demo/_generated/models.py -> ed_demo.core"
    ]
    assert dossier["derived_data"]["missing_fingerprints"] == ["data/derived/stage_a/ir.json"]
    assert dossier["playbook"]["local_gitignored"] is True
    assert dossier["playbook"]["invalid_rule_files"] == ["rules/bad.yaml"]
