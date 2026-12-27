---
title: "SDD-016: CLI UI Standardization, Session Tail Unification, and clig.dev Compliance"
tags: ["sdd", "ed-integration-smoke", "cli", "rich", "session", "tail", "clig"]
created_at: "2026-12-27"
last_updated_at: "2026-12-27"
status: "draft"
---

# SDD-016: CLI UI Standardization, Session Tail Unification, and `clig.dev` Compliance

* **Status:** Draft
* **Date:** 2026-12-27
* **Author:** `@mnaatjes`
* **Implements:** `architecture/adr/0039_cli_ui_standardization_session_tail_and_clig_compliance.md`
* **Related:**
  * `architecture/designs/SDD-015_workbench_session_launcher_and_regime_orchestration.md`
  * `architecture/rfcs/0022_cli_ui_standardization_and_tailer_library.md`
  * `architecture/rfcs/0023_session_tail_unification_and_observer_architecture.md`
  * `architecture/rfcs/0024_session_cli_help_and_clig_compliance.md`
  * `architecture/rfcs/0025_session_cli_output_and_error_handling.md`

---

## 1. Purpose & Scope

This Software Design Document specifies the exact module interfaces, data structures, CLI grammar, output/error contracts, and test plan to implement **ADR 0039** inside `ed-integration-smoke`:

1. Shared presentation library (`scripts/lib/ui/`).
2. Shared observer/tailer library (`scripts/lib/tailers.py`).
3. `scripts/session.py` upgrades (`tail` subcommand, `clig.dev/#help` `argparse` refactor, `clig.dev/#output` modes + progress UX, and `clig.dev/#errors` boundary).
4. Migration of `scripts/analytics/` wrappers and documentation updates (`docs/how-to/`, `docs/reference/`).

`ed-harness` is strictly out of scope and remains unmodified.

---

## 2. Module Topology

```text
scripts/
├── lib/
│   ├── __init__.py
│   ├── ui/
│   │   ├── __init__.py
│   │   ├── theme.py          # WORKBENCH_THEME + ASCII status tokens
│   │   ├── console.py        # OutputMode, create_console(), NO_COLOR / TTY / TERM=dumb
│   │   ├── formatters.py     # format_logfmt(), format_event_line()
│   │   └── components.py     # kv_table(), section_rule(), status_badge(), create_progress()
│   └── tailers.py            # TailConfig, TailFrame, stream/file/otel tailers
├── analytics/                # Thin deprecation shims delegating to scripts/lib/tailers.py
│   ├── tail_events.py
│   ├── watch_state.py
│   └── tail_otel.py
└── session.py                # Control plane + observer `tail` router + clig.dev compliance
```

### 2.1 Dependency Invariants

* `scripts/lib/` must **never** import `scripts/session.py`, `prototypes/`, or `dashboards/`.
* `scripts/session.py`, `scripts/analytics/*.py`, `dashboards/`, and `prototypes/` may import `scripts/lib/`.
* Enforced via `.importlinter` and `tests/architecture/test_workbench_invariants.py`.

---

## 3. Detailed Component Design

### 3.1 `scripts/lib/ui/theme.py`

Defines semantic Rich styles and ASCII-only status tokens (no emojis):

```python
from rich.theme import Theme

WORKBENCH_THEME = Theme(
    {
        "ok": "bold green",
        "pass": "bold green",
        "warn": "yellow",
        "err": "bold red",
        "info": "cyan",
        "accent": "cyan",
        "muted": "dim",
        "ts": "dim",
        "label": "bold white",
    }
)

STATUS_TOKENS: dict[str, str] = {
    "ok": "[OK]",
    "warn": "[WARN]",
    "err": "[ERR]",
    "info": "[INFO]",
}
```

### 3.2 `scripts/lib/ui/console.py`

```python
from enum import StrEnum
import os
from typing import TextIO
from rich.console import Console

class OutputMode(StrEnum):
    RICH = "rich"
    PLAIN = "plain"
    JSON = "json"
    QUIET = "quiet"

def resolve_output_mode(
    *,
    json_flag: bool = False,
    plain_flag: bool = False,
    quiet_flag: bool = False,
) -> OutputMode: ...

def create_console(
    *,
    no_color: bool = False,
    stderr: bool = False,
    file: TextIO | None = None,
) -> Console:
    # Passes no_color=True if no_color else None so rich>=11.2.0 handles
    # NO_COLOR (non-empty string disables ANSI color; "" or unset preserves TTY color)
    # and respects TERM=dumb and non-TTY streams automatically.
    ...
```

### 3.3 `scripts/lib/ui/formatters.py`

Implements `brandur.org/logfmt` Core Rules & Conventions with zero external dependencies:

* `format_logfmt(fields: Mapping[str, Any]) -> str`:
  * Serializes `key=value` pairs in deterministic order (`level`, `msg`, `tag`, then remaining keys).
  * Double-quotes values containing whitespace, `=`, or `"` (escaping `"` as `\"`); renders `None` as `""`.
* `format_event_line(ts: str, tag: str, event_name: str, fields: Mapping[str, Any], *, mode: OutputMode) -> str`:
  * `OutputMode.JSON`: returns single-line JSON string.
  * `OutputMode.PLAIN`: returns unstyled `logfmt` (`ts=... tag=... event=... ...`).
  * `OutputMode.RICH`: returns compact `HH:MM:SS [TAG] EventName key=value` with dimmed `key=value` pairs.

### 3.4 `scripts/lib/ui/components.py`

* `kv_table(rows: Sequence[tuple[str, str]], *, title: str | None = None) -> Table`: Borderless (`box=None`, `pad_edge=False`, `padding=(0, 2, 0, 0)`).
* `section_rule(title: str) -> Rule`: Returns `rich.rule.Rule` using `accent` style.
* `status_badge(level: Literal["ok", "warn", "err", "info"], text: str) -> str`: Combines `STATUS_TOKENS[level]` with semantic style.
* `create_progress(console: Console, *, enabled: bool) -> Progress`: Single overall `rich.progress.Progress` bar disabled cleanly (`disable=not enabled`) for non-TTY, `--plain`, `--json`, or `--quiet`.

### 3.5 `scripts/lib/tailers.py`

```python
class TailView(StrEnum):
    EVENTS = "events"
    STATE = "state"
    MODELS = "models"
    SINK = "sink"
    OTEL = "otel"

@dataclass(frozen=True)
class TailConfig:
    view: TailView
    base_url: str
    api_key: str | None = None
    topic: str | None = None
    event_filter: str | None = None
    file_path: Path | None = None
    container_name: str = "ed-harness-otel-lgtm"
    include_historical: bool = False
    limit: int | None = None
    mode: OutputMode = OutputMode.RICH
    verbose: bool = False
```

Key functions:

* `find_latest_capture(out_dir: Path) -> Path`: Returns the most recently modified `session_*.jsonl` file in `out_dir`; raises `FileNotFoundError` with remediation guidance if none exist.
* `run_tail(cfg: TailConfig, console: Console) -> int`: Dispatches to `_tail_events`, `_tail_state`, `_tail_models`, `_tail_sink`, or `_tail_otel`, handling `KeyboardInterrupt` cleanly (exit `0`) and respecting `cfg.limit` and `cfg.mode`.

---

## 4. `scripts/session.py` Upgrades

### 4.1 Global Flags & `clig.dev/#help` (`argparse`)

* Root parser uses `formatter_class=argparse.RawDescriptionHelpFormatter` and `sub = parser.add_subparsers(dest="command", required=False)`.
* Global flags on root parser (and shared parent parser for subcommands):
  * `--config <path>`
  * `--json`, `--plain`, `-q` / `--quiet`, `-v` / `--verbose`, `--no-color`
* Empty invocation (`command is None`): prints concise summary + 3 primary examples + `Run 'session.py --help' for all options.` and returns `0`.
* `help` subcommand (`session.py help [topic]`): prints root or matching subparser help (`exit 0`), or prints error to `stderr` (`exit 2`) if `topic` is unknown.
* Root and subparsers include `Examples:` and `Docs & Support:` epilogs pointing to `docs/how-to/run_workbench_sessions.md`, `docs/reference/session_cli_and_config.md`, and `https://github.com/mnaatjes/ed-integration-smoke/issues`.

### 4.2 `tail` Subcommand

```text
.venv/bin/python scripts/session.py tail [--view events|state|models|sink|otel]
    [--url URL] [--topic TOPIC] [--event NAME] [--file PATH]
    [--include-historical] [--limit N]
```

Resolves defaults from `load_session_config(config_path=args.config)` (`telemetry_url`, `api_key`, `out_dir`, `compose_file` container name) and delegates to `run_tail()`.

### 4.3 Per-Command Progress & State-Transition Output

* **`live` & `tail`:** Keep `Live` status table on TTY only (no progress bar); activity indicator updates from actual bytes/frames received. On clean exit, print capture summary + next-step hint (`session.py export` or `session.py down`).
* **`replay`:** On TTY, render single `X / Y` + `Progress` bar (counting lines/events up to corpus size or `--max-events`), cleared on exit, then print `[OK] Replayed <N> events from <file>.`.
* **`export`:** Run `Console.status("Exporting bundle...")` on TTY, clearing to `[OK] Exported bundle to <out_dir>.` (or JSON payload when `--json` is active).
* **`down`:** Print `Stopping observability stack...` -> `[OK] Stopped observability stack (ed-harness-otel-lgtm).` unless `--quiet` is set.

### 4.4 Human-Readable Error Boundary (`main()`)

Wrap dispatch in `_dispatch(args, cfg, ...)`:

* Catch `FileNotFoundError`, `RuntimeError`, `yaml.YAMLError`, `OSError`, and `ValueError`: print concise red `[ERR] <remediation>` to `stderr` (with traceback only if `--verbose`) and return `1`.
* Catch unexpected `Exception`: write full traceback + `sys.argv` to `.local/logs/session_error_<YYYYMMDD_HHMMSS>.log`, print error summary + log path + GitHub issues URL to `stderr`, and return `1`.

---

## 5. Testing & Verification Plan

1. **`tests/unit/test_cli_ui.py`:**
   * `NO_COLOR=""`, `NO_COLOR="0"`, `NO_COLOR="1"`, `TERM=dumb`, and `--no-color` behavior on `create_console()`.
   * `format_logfmt()` quoting, `None` handling, deterministic ordering, and `format_event_line()` across `RICH`, `PLAIN`, and `JSON`.
   * `kv_table()` borderless defaults and ASCII-only `STATUS_TOKENS`.
2. **`tests/unit/test_tailers.py`:**
   * `find_latest_capture()` selection and empty-directory `FileNotFoundError`.
   * `run_tail()` dispatch for `sink` (with temporary `.jsonl` fixture, `--limit`, `--json`, `--plain`) and `otel` (mocked `docker logs`).
3. **`tests/unit/test_session_launcher.py`:**
   * Empty `main([])` returns `0` with concise help.
   * `main(["help"])` and `main(["help", "live"])` return `0`; unknown topic returns `2`.
   * `main(["tail", ...])` inherits `session.yaml` defaults.
   * `--json`, `--plain`, `--quiet`, `--no-color`, `down` confirmation message, expected error rewriting (no raw traceback), and unexpected exception `.local/logs/session_error_*.log` creation.
4. **Full Verification Pipeline:**
   * `.venv/bin/ruff check .`
   * `.venv/bin/mypy dashboards/ scripts/ tests/`
   * `.venv/bin/lint-imports`
   * `.venv/bin/pytest -m "not smoke"`
