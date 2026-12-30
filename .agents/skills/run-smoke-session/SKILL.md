---
name: run-smoke-session
description: Preflight-check and run the live smoke harness against the telemetry server, then inspect diagnostics. Use only when asked to run live smoke tests.
---

# run-smoke-session

Requires the telemetry server at `base_url` in `smoke_registry.toml` (default `http://michael-desktop:8080`).

1. `.venv/bin/ed-smoke-session list` (confirm workers/profiles).
2. `.venv/bin/ed-smoke-session check` (exit 0 = healthy and version parity; stop on 1; `--json` available).
3. `.venv/bin/ed-smoke-session start --profile default` (foreground; Ctrl-C to stop). Options: `--only <worker...>`, `--base-url URL`, `--skip-preflight`, `--no-mirror`.
4. `.venv/bin/ed-smoke-session db status`
5. `.venv/bin/ed-smoke-session db anomalies --limit 20` (`--category`, `--version`, `--json`).

Profiles: `default`, `harvest`, `state`, `verify` (`test_worker` is `enabled = false`).
Outputs: `.local/db/diagnostics.db`, `.local/db/corpus_cache.db`, `.local/logs/`.
Destructive: `db prune` (`--days`, `--version`, `--force`) deletes data; get confirmation first.
