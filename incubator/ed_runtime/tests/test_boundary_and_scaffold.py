"""Boundary and scaffold verification tests for incubator/ed_runtime."""

from __future__ import annotations

import ast
import tomllib
from pathlib import Path

from ed_runtime import __version__
from ed_runtime.bootstrap import RuntimeContext, build_runtime_context
from ed_runtime.core.ports import RuntimeConfig, RuntimeLifecycleState

INCUBATOR_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = INCUBATOR_ROOT / "src" / "ed_runtime"


def test_package_metadata_excludes_ed_harness() -> None:
    """Incubated runtime dependencies must not include ed-harness."""
    data = tomllib.loads((INCUBATOR_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    deps: list[str] = data["project"]["dependencies"]
    assert all(not dep.startswith("ed-harness") for dep in deps)


def test_src_has_zero_ed_harness_imports() -> None:
    """Enforce ADR 0036 / RFC 0042: src/ must never import ed_harness."""
    violations: list[str] = []
    for py_file in sorted(SRC_ROOT.rglob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "ed_harness" or alias.name.startswith("ed_harness."):
                        violations.append(f"{py_file}: import {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if mod == "ed_harness" or mod.startswith("ed_harness."):
                    violations.append(f"{py_file}: from {mod}")
    assert not violations, f"Forbidden ed_harness imports in src/: {violations}"


def test_composition_root_builds_idle_context() -> None:
    """Composition root assembles an idle RuntimeContext without use-case adapters."""
    ctx = build_runtime_context(RuntimeConfig(sidecar_port=8080))
    assert isinstance(ctx, RuntimeContext)
    assert __version__ == "0.1.0"
    assert ctx.config.sidecar_port == 8080
    assert ctx.orchestrator.state is RuntimeLifecycleState.IDLE
