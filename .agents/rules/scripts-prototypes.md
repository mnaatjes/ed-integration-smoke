---
description: Rules for analysis scripts and prototype packages
trigger: glob
globs: scripts/**
---

# Scripts and prototypes

- Analysis scripts (write to `--output-dir`, default `architecture/reference/data`): `map_domain_schema.py`, `map_trigger_matrix.py`, `map_snapshot_triggers.py`, `mine_event_sequences.py` (`--endpoint`, `--limit`), `verify_mutex_invariants.py`. Pipeline: skill `regenerate-reference-data`.
- Live viewers: `tail_events.py`, `watch_state.py`. Previews: `preview_*.py` (`ed_ui_cli` demos).
- Scripts run directly (`.venv/bin/python scripts/<name>.py`); they insert the repo root into `sys.path`.
- Prototype packages `scripts/prototypes/frontier_scout` and `exobio_scout` are editable installs declared in `pyproject.toml`; ADR 0026 and 0028.
- Mypy covers `scripts/`; keep them strictly typed.
