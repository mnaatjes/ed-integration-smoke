---
name: verify-all
description: Run the full local verification pipeline (ruff, mypy, pytest) for this repo. Use before finishing any code change.
---

# verify-all

Run from repo root, in order; stop at first failure and fix it.

1. `.venv/bin/ruff check .`
2. `.venv/bin/mypy scripts/ tests/`
3. `.venv/bin/lint-imports`
4. `.venv/bin/pytest`

Notes:
- Worker changes: also run `.venv/bin/pytest tests/test_worker_compliance.py`.
- Lint autofix: `.venv/bin/ruff check . --fix`, then re-run step 1.
- When `src/` contains Python packages, run `.venv/bin/mypy src/ scripts/ tests/`.
- Success = all four exit 0.
