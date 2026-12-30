---
description: Conventions for tests
trigger: glob
globs: tests/**
---

# Testing rules

- Config: `pyproject.toml` `[tool.pytest.ini_options]`: `testpaths=["tests"]`, `pythonpath=[".","src"]`, `addopts="-ra -q"`.
- Files are flat `tests/test_<area>.py`; no network or live-server access in tests.
- Stores (`store.py`, `corpus_store.py`): use `tmp_path` databases, never `.local/db`.
- `tests/test_worker_compliance.py` has 3 layers: AST isolation, registry legality/importability, `--help` exits 0. Do not weaken it.
- `tests/test_scripts.py` and `tests/test_tail_events.py` cover `scripts/`.
- Type-check tests too: `.venv/bin/mypy scripts/ tests/`.
- Async tests use `pytest-asyncio`.
