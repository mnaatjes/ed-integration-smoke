---
name: regenerate-reference-data
description: Regenerate generated files in architecture/reference/data/ using the scripts/ analysis engines. Use when domain schema, triggers, or invariants change.
---

# regenerate-reference-data

Run from repo root. All accept `--output-dir` (default `architecture/reference/data`).

1. `.venv/bin/python scripts/map_domain_schema.py` -> `domain_entity_graph.{json,mmd}` (offline; introspects `ed_models`).
2. `.venv/bin/python scripts/map_trigger_matrix.py` -> `status_trigger_matrix.json`, `trigger_matrix_table.md`.
3. `.venv/bin/python scripts/map_snapshot_triggers.py` -> `snapshot_trigger_matrix.{json,md}`.
4. `.venv/bin/python scripts/mine_event_sequences.py --endpoint <URL> --limit 500` -> `event_transitions.json`, `lifecycle_workflows.mmd` (needs live telemetry endpoint).
5. `.venv/bin/python scripts/verify_mutex_invariants.py` -> `mutex_invariants.json`, `mutex_matrix_heat.md`.
6. `git diff --stat architecture/reference/data/` and review.
7. `.venv/bin/pytest tests/test_scripts.py`

Never hand-edit the outputs. Steps 2-5 may need live telemetry or journal data; check each script's docstring.
