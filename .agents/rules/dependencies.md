---
description: Dependency pinning and tooling config
trigger: glob
globs: pyproject.toml,uv.lock
---

# Dependencies

- Fleet libs are pinned via `[tool.uv.sources]` (git tag/rev). Bumping `ed-telemetry` changes the preflight expected version; re-run `.venv/bin/ed-smoke-session check`.
- Lockfile: `uv.lock`; update with `uv lock` / `uv sync` only on request.
- Dev group: pytest, pytest-asyncio, ruff, mypy.
- Mypy `ignore_missing_imports` overrides exist for `ed_*` fleet modules; do not widen.
- After any change run skill `verify-all`.
