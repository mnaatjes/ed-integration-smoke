---
title: "ADR 0040: Read-Only Session Status Command"
tags: ["adr", "ed-integration-smoke", "session", "cli", "status"]
created_at: "2026-12-27"
last_updated_at: "2026-12-27"
status: "accepted"
---

# ADR 0040: Read-Only Session Status Command

* **Status:** Accepted
* **Date:** 2026-12-27
* **Deciders:** `@mnaatjes`
* **Related:**
  * `architecture/adr/0038_workbench_session_launcher_and_regime_orchestration.md`
  * `architecture/adr/0039_cli_ui_standardization_session_tail_and_clig_compliance.md`

---

## 1. Context and Problem Statement

Operators running `scripts/session.py live` in one terminal or SSH pane had no single-command way to check whether `ed-harness`, `ed-telemetry`, and `ed-harness-otel-lgtm` were active from another pane, requiring manual `ps` and `docker ps` commands.

---

## 2. Decision

Add a read-only `status` subcommand to `scripts/session.py`:

* **Observer Plane (read-only):** `session.py status` never starts, stops, or mutates processes, Docker containers, or `session.yaml`.
* **Checks reported:**
  1. `ed-harness` process liveness (`pgrep -f ed-harness` PIDs or `not running`).
  2. `ed-telemetry` `/api/v1/health` reachability (`<2s` timeout).
  3. `ed-harness-otel-lgtm` Docker container state (`running` / `stopped` / `unavailable`).
  4. Latest capture file in `capture.out_dir` (`.local/captures/session_*.jsonl` path + byte count).
* **Output & `clig.dev` compliance:** Uses `scripts/lib/ui/` (`kv_table()`, `format_logfmt()`, ASCII status tokens), supports `--json`, `--plain`, `--quiet`, `--no-color`, and integrates with `session.py help status`.
