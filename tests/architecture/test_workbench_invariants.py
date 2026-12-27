"""AST and filesystem architectural invariant tests for ADR 0036."""

from __future__ import annotations

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ACTIVE_ROOTS = ("prototypes", "incubators", "dashboards", "scripts")
LEGACY_FORBIDDEN_PATHS = (
    "src/ed_smoke_harness",
    "smoke_registry.toml",
    "apps",
    "logs",
)


def _iter_py_files(subdir: str) -> list[Path]:
    root = REPO_ROOT / subdir
    if not root.exists():
        return []
    return sorted(p for p in root.rglob("*.py") if ".venv" not in p.parts)


def _top_level_imports(py_file: Path) -> set[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    imported: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    return imported


def _all_imports(py_file: Path) -> set[str]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    return imported


def test_inv_wb_no_legacy_01_deleted_paths_absent() -> None:
    """INV-WB-NO-LEGACY-01: Legacy harness directories and files must remain absent."""
    for rel in LEGACY_FORBIDDEN_PATHS:
        assert not (REPO_ROOT / rel).exists(), f"Legacy path still exists: {rel}"


def test_inv_wb_no_legacy_01_no_ed_smoke_harness_imports() -> None:
    """INV-WB-NO-LEGACY-01: Active Python files must not import ed_smoke_harness."""
    offenders: list[str] = []
    for root in ACTIVE_ROOTS:
        for py_file in _iter_py_files(root):
            if "ed_smoke_harness" in _all_imports(py_file):
                offenders.append(str(py_file.relative_to(REPO_ROOT)))
    assert not offenders, f"Forbidden ed_smoke_harness imports in: {offenders}"


def test_inv_wb_seg_01_cross_layer_imports_forbidden() -> None:
    """INV-WB-SEG-01: prototypes, incubators, and dashboards must not import each other."""
    layers = {"prototypes", "incubators", "dashboards"}
    offenders: list[str] = []
    for layer in layers:
        forbidden = layers - {layer}
        for py_file in _iter_py_files(layer):
            overlap = _all_imports(py_file) & forbidden
            if overlap:
                offenders.append(f"{py_file.relative_to(REPO_ROOT)} -> {sorted(overlap)}")
    assert not offenders, f"Cross-layer workbench imports detected: {offenders}"


def test_inv_wb_proto_01_bayesian_regimes_consumes_ingress_port() -> None:
    """INV-WB-PROTO-01: exobio_scout bayesian_regimes must use ed_harness at top level."""
    target = (
        REPO_ROOT
        / "prototypes"
        / "exobio_scout"
        / "src"
        / "exobio_scout"
        / "bayesian_regimes.py"
    )
    top_imports = _top_level_imports(target)
    assert "ed_harness" in top_imports
    assert "ed_event_client" not in top_imports


def test_inv_wb_inc_01_incubators_isolated_from_legacy_and_dashboards() -> None:
    """INV-WB-INC-01: incubators/ must remain isolated from prototypes and dashboards."""
    for py_file in _iter_py_files("incubators"):
        imports = _all_imports(py_file)
        assert "prototypes" not in imports
        assert "dashboards" not in imports
        assert "ed_smoke_harness" not in imports
