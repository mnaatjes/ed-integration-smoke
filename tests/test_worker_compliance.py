"""3-layer automated compliance gate for src/ed_smoke_harness/workers/ and smoke_registry.toml."""

from __future__ import annotations

import ast
import importlib.util
import subprocess
import sys
from pathlib import Path

from ed_smoke_harness.registry import WORKER_MODULE_PREFIX, load_registry

WORKERS_DIR = Path("src/ed_smoke_harness/workers")
REGISTRY_PATH = Path("smoke_registry.toml")
FORBIDDEN_IMPORTS: frozenset[str] = frozenset({"sqlite3", "textual", "curses"})


def _iter_worker_files() -> list[Path]:
    return sorted(p for p in WORKERS_DIR.glob("*.py") if p.name != "__init__.py")


def test_layer1_ast_isolation_for_all_workers() -> None:
    """Layer 1: Ban sqlite3, input(), print(), TTY libs; require DiagnosticsStore & Reporter."""
    worker_files = _iter_worker_files()
    assert worker_files, f"Expected at least one worker under {WORKERS_DIR}"

    for path in worker_files:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))

        imports_diagnostics_store = False
        imports_corpus_store = False
        imports_worker_reporter = False

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    assert top not in FORBIDDEN_IMPORTS, (
                        f"{path}: forbidden direct import {alias.name!r}"
                    )
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                top = mod.split(".")[0]
                assert top not in FORBIDDEN_IMPORTS, (
                    f"{path}: forbidden direct import from {mod!r}"
                )
                assert not mod.startswith("rich.live"), (
                    f"{path}: forbidden interactive TTY import {mod!r}"
                )
                if mod == "ed_smoke_harness.store" and any(
                    a.name == "DiagnosticsStore" for a in node.names
                ):
                    imports_diagnostics_store = True
                if mod == "ed_smoke_harness.corpus_store" and any(
                    a.name == "CorpusStore" for a in node.names
                ):
                    imports_corpus_store = True
                if mod == "ed_smoke_harness.reporter" and any(
                    a.name == "WorkerReporter" for a in node.names
                ):
                    imports_worker_reporter = True
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id == "input":
                    raise AssertionError(f"{path}: forbidden interactive input() call in worker")
                if isinstance(node.func, ast.Name) and node.func.id == "print":
                    raise AssertionError(
                        f"{path}: forbidden bare print() call; use WorkerReporter instead"
                    )

        assert imports_worker_reporter, (
            f"{path}: must import WorkerReporter from ed_smoke_harness.reporter"
        )
        if "--db-path" in source:
            assert imports_diagnostics_store, (
                f"{path}: declares --db-path but does not import DiagnosticsStore "
                "from ed_smoke_harness.store"
            )
        if "--corpus-db-path" in source:
            assert imports_corpus_store, (
                f"{path}: declares --corpus-db-path but does not import CorpusStore "
                "from ed_smoke_harness.corpus_store"
            )


def test_layer2_registry_legality_and_importability() -> None:
    """Layer 2: Every worker in smoke_registry.toml is legal, under workers/, and importable."""
    registry = load_registry(REGISTRY_PATH)
    assert registry.workers, "smoke_registry.toml must define at least one worker"

    for spec in registry.workers:
        assert spec.module.startswith(WORKER_MODULE_PREFIX)
        mod_spec = importlib.util.find_spec(spec.module)
        assert mod_spec is not None, f"Registered worker module {spec.module!r} is not importable"


def test_layer3_registered_workers_help_contract() -> None:
    """Layer 3: Every registered worker exits 0 on `python -m <mod> --help` (stdin=DEVNULL)."""
    registry = load_registry(REGISTRY_PATH)
    for spec in registry.workers:
        proc = subprocess.run(
            [sys.executable, "-m", spec.module, "--help"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=10.0,
            check=False,
        )
        assert proc.returncode == 0, (
            f"Worker {spec.module} failed --help (rc={proc.returncode}): {proc.stderr}"
        )
