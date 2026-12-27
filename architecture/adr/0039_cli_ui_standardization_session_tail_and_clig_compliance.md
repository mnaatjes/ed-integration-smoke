---
title: "ADR 0039: CLI UI Standardization, Session Tail Unification, and clig.dev Compliance"
tags: ["adr", "ed-integration-smoke", "cli", "rich", "session", "tail", "clig"]
created_at: "2026-12-27"
last_updated_at: "2026-12-27"
status: "accepted"
---

# ADR 0039: CLI UI Standardization, Session Tail Unification, and `clig.dev` Compliance

* **Status:** Accepted
* **Date:** 2026-12-27
* **Deciders:** `@mnaatjes`
* **Supersedes / Implements:**
  * `architecture/rfcs/0022_cli_ui_standardization_and_tailer_library.md`
  * `architecture/rfcs/0023_session_tail_unification_and_observer_architecture.md`
  * `architecture/rfcs/0024_session_cli_help_and_clig_compliance.md`
  * `architecture/rfcs/0025_session_cli_output_and_error_handling.md`
* **Related:**
  * `architecture/adr/0036_workbench_directory_topology_and_legacy_cleanup.md`
  * `architecture/adr/0038_workbench_session_launcher_and_regime_orchestration.md`

---

## 1. Context and Problem Statement

`scripts/session.py` ([ADR 0038](file:///home/michael/src/github.com/mnaatjes/ed-integration-smoke/architecture/adr/0038_workbench_session_launcher_and_regime_orchestration.md)) unified workbench process orchestration (`live`, `replay`, `export`, `down`), while live terminal tailing remained scattered across `scripts/analytics/` (`tail_events.py`, `watch_state.py`, `tail_otel.py`) with duplicated transport flags, inconsistent Rich UI formatting, silent command exits, raw Python tracebacks on expected errors, and missing `clig.dev` ergonomics.

Four approved RFCs (0022–0025) define a cohesive upgrade across shared presentation primitives, unified observer tailing, `--help` ergonomics, and output/error standards.

---

## 2. Decision

Adopt the unified CLI UI library, `session.py tail` observer architecture, and `clig.dev` compliance rules governed by the following decisions:

### 2.1 Shared CLI UI & Tailer Library (`scripts/lib/`, RFC 0022)

* **Package layout:** Extract reusable terminal primitives into `scripts/lib/ui/` (`theme.py`, `components.py`, `console.py`) and reusable stream/file/container tailer helpers into `scripts/lib/tailers.py`.
* **Visual & `logfmt` standards:** Use borderless Rich tables (`box=None`, `pad_edge=False`), `Rule` dividers, ASCII-only status tokens (`[OK]`, `[WARN]`, `[ERR]`, **no emojis**), and `logfmt` (`key=value`, quoted spaced values, `msg` + `level` + `tag`, single-line context) for `--plain` and dimmed right-column attributes in TTY mode.
* **`NO_COLOR` contract (`https://no-color.org/`):** Rely on `rich >= 11.2.0` (`rich.console.Console`) so any non-empty `NO_COLOR` value (including `"0"` or `"1"`) disables ANSI color, passing `no_color=True if cli_no_color else None` for `--no-color`.
* **Progress & status UX:** Use native `rich.progress.Progress`, `Console.status()`, and `rich.live.Live` (gated to interactive TTYs only):
  * Event-driven spinners (tick on actual work/progress, never blind timers) for brief unknown-total steps.
  * `X / Y` counters and single overall progress bars when totals are known.
  * Clear transient spinners/bars on exit and transition active verbs (`-ing`) to past tense (`-ed`).

### 2.2 Unified `session.py tail` Observer Plane (RFC 0023)

* **Control Plane vs. Observer Plane:** Keep `live | replay | export | down` decoupled from read-only inspection (`tail`), allowing operators to attach `tail` from separate SSH/`tmux` panes without restarting `ed-harness`.
* **Supported views (`--view`):** `events` (default, `ed_event_client`), `state` (`ed_state_client`), `models` (`ed_client_core` + `ed_models`), `sink` (newest `.local/captures/*.jsonl` or `--file`), and `otel` (`ed-harness-otel-lgtm` container logs).
* **Config inheritance & migration:** Inherit `telemetry.base_url`, `capture.out_dir`, and `observability.container_name` from `session.yaml`; retire or convert standalone `scripts/analytics/` wrappers into thin deprecation shims once `session.py tail` is implemented.

### 2.3 `clig.dev/#help` Compliance with `argparse` (RFC 0024)

* **Retain stdlib `argparse`:** Keep `argparse` in `scripts/session.py` (`RawDescriptionHelpFormatter`) rather than adding external parser dependencies.
* **Empty-invocation & `help` routing:** Running `scripts/session.py` with no arguments prints concise orientation help + top examples and exits `0`; `session.py help [command]` routes to `parser.print_help()` / subparser help; root and subcommand `--help` include `Examples:` and `Docs & Support:` epilogs.

### 2.4 `clig.dev/#output` and `#errors` Upgrades (RFC 0025)

* **Global output flags:** Support `--json`, `--plain`, `-q`/`--quiet`, `-v`/`--verbose`, and `--no-color` across `scripts/session.py`, disabling `Live` redraws in non-TTY, `--plain`, `--json`, and `--quiet` modes.
* **Per-command progress & state confirmations:**
  * `live` & `tail`: keep `Live` status table with no progress bar and byte/frame-driven activity indicator.
  * `replay`: single `X / Y` + `Progress` bar on TTY, cleared on exit.
  * `export`: spinner or `X / Y` step indicator clearing to `[OK] Exported bundle to ...`.
  * `down`: `Stopping observability stack...` → `[OK] Stopped observability stack.`
* **Human-friendly error boundary:** Catch expected operational failures (`FileNotFoundError`, `RuntimeError`, `yaml.YAMLError`, `OSError`) in `main()` and emit concise `stderr` remediation with no traceback unless `--verbose` is set; write unexpected exceptions to `.local/logs/session_error_<timestamp>.log` and print the log path plus the GitHub issues URL.

---

## 3. Rejected Alternatives

| Alternative | Reason Rejected |
| :--- | :--- |
| **`docopt-ng` replacing `argparse`** | Adds an external dependency and loses built-in `Path`/`int` coercion and strict `mypy` ergonomics for minimal gain over `argparse` with `RawDescriptionHelpFormatter`. |
| **`python-logfmter` (`logging.Formatter`)** | Built for `logging.LogRecord` streams rather than structured DTOs (`JournalEvent`, `SessionStatus`) requiring dual Rich TTY + `--plain` / `--json` rendering; a ~10-line pure-Python `format_logfmt()` helper suffices. |
| **Go CLI libraries (`huh`, `uilive`, `mpb`, `bubbletea`)** | Wrong ecosystem; `rich` (`15.0.0`, already in `.venv`) natively covers `Live`, `Progress`, `Status`, and `NO_COLOR`. |
| **Embedding tailers inside `session.py live`** | Locks inspection to a single terminal and forces restarting `ed-harness` to switch views. |

---

## 4. Architectural Invariants & Consequences

1. **`scripts/lib/` independence:** `scripts/lib/ui/` and `scripts/lib/tailers.py` must remain importable by `dashboards/`, `prototypes/`, and `tests/` without importing `scripts/session.py`.
2. **`ed-harness` boundary unchanged:** All upgrades live exclusively in `ed-integration-smoke` (`scripts/lib/` and `scripts/session.py`).
3. **Verification gates:** Subsequent SDD and implementation PRs must include unit tests for `NO_COLOR` (`""`, `"0"`, `"1"`), `--no-color`, `--plain`, `--json`, no-arg `main()`, `help` routing, and error-log capture, passing `ruff`, `mypy`, `lint-imports`, and `pytest -m "not smoke"`.
