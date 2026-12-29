"""Architectural boundary tests enforcing ADR 0046 in ed-integration-smoke."""

from __future__ import annotations

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def test_adr0046_single_canonical_incubator_dir() -> None:
    """ADR 0046: duplicate incubators/ directory must not exist alongside incubator/."""
    assert (REPO_ROOT / "incubator").is_dir()
    assert not (REPO_ROOT / "incubators").exists()


def test_adr0046_scripts_never_import_prototypes() -> None:
    """ADR 0046 / INV-PROTO-ONEWAY-01: scripts/ must not import prototypes/."""
    scripts_dir = REPO_ROOT / "scripts"
    for py_file in scripts_dir.rglob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("prototypes"), (
                        f"{py_file} imports forbidden module {alias.name}"
                    )
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith("prototypes"), (
                    f"{py_file} imports forbidden module {node.module}"
                )


def test_adr0046_tests_do_not_hardcode_live_local_paths() -> None:
    """ADR 0046: unit tests must not hardcode live .local/logs/harness_events.jsonl writes."""
    tests_dir = REPO_ROOT / "tests"
    forbidden_literal = ".local/logs/harness_events.jsonl"
    for py_file in tests_dir.rglob("*.py"):
        if py_file.resolve() == Path(__file__).resolve():
            continue
        content = py_file.read_text(encoding="utf-8")
        assert forbidden_literal not in content, (
            f"{py_file} references live runtime path {forbidden_literal!r}; use tmp_path instead"
        )
