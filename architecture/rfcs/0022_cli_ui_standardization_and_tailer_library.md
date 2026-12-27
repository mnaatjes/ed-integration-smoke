---
title: "RFC 0022: CLI UI Standardization and Shared Tailer Library"
tags: ["rfc", "ed-integration-smoke", "cli", "rich", "ui", "scripts"]
created_at: "2026-12-27"
last_updated_at: "2026-12-27"
status: "draft"
---

# RFC 0022: CLI UI Standardization and Shared Tailer Library

* **Status:** Draft
* **Date:** 2026-12-27
* **Author:** `@mnaatjes`
* **References:**
  * `architecture/rfcs/0021_workbench_session_launcher_and_regime_orchestration.md`
  * `architecture/adr/0036_workbench_directory_topology_and_legacy_cleanup.md`

---

## 1. Context and Problem Statement

`ed-integration-smoke` includes multiple terminal utilities (`scripts/analytics/tail_events.py`, `scripts/analytics/tail_otel.py`, `scripts/analytics/watch_state.py`, `dashboards/replay_explorer.py`, and the proposed `scripts/session.py` launcher). Currently, each script defines its own Rich console setup, color choices, table styles, and HTTP/SSE connection flags independently.

This RFC proposes extracting a lightweight, reusable CLI presentation and tailer library under `scripts/lib/` so all workbench CLIs share consistent formatting, semantic color conventions, and non-interactive/SSH compatibility without introducing a heavy `src/` framework.

---

## 2. Proposed Structure (`scripts/lib/`)

```text
scripts/
├── lib/
│   ├── __init__.py
│   ├── ui/
│   │   ├── __init__.py
│   │   ├── theme.py          # Semantic Rich Theme tokens & NO_COLOR support
│   │   ├── components.py     # Borderless key-value tables, Rule dividers, status badges
│   │   └── console.py        # Shared Console factory (TTY / SSH / --json detection)
│   └── tailers.py            # Shared CLI flags (--url, --endpoint, --json), SSE/HTTP helpers
├── analytics/
│   ├── tail_events.py
│   ├── tail_otel.py
│   └── watch_state.py
└── session.py                # Proposed in RFC 0021 (consumes SessionPresenter -> scripts/lib/ui/)
```

---

## 3. CLI UI Conventions & Semantic Language

1. **Semantic Color Tokens (`theme.py`):**
   * `ok` / `pass` (`bold green`), `warn` (`yellow`), `err` (`bold red`), `info` / `accent` (`cyan`), `muted` / `ts` (`dim`), `label` (`bold white`).
2. **Borderless Tables & `Rule` Dividers (`components.py`):**
   * Default to `box=None` with `pad_edge=False` and `padding=(0, 2, 0, 0)` for clean copy-pasteable output over SSH terminals.
   * Use padded `rich.rule.Rule` headers for section breaks.
3. **Machine-Readable & `NO_COLOR` Support (`console.py`):**
   * **Standard `NO_COLOR` contract (`https://no-color.org/`):** When `NO_COLOR` is present in the environment and not an empty string (regardless of value, including `"0"` or `"1"`), disable ANSI color escape codes. When `NO_COLOR` is unset or `""`, apply normal TTY color rules.
   * **Native `rich` implementation (`rich >= 11.2.0`):** `scripts/lib/ui/console.py` relies on `rich.console.Console` (which implements `self._environ.get("NO_COLOR", "") != ""` natively) and passes `no_color=True if cli_no_color else None` so `--no-color` overrides `NO_COLOR` without breaking env-var auto-detection.
   * **Non-TTY & `--json`:** Disable ANSI color automatically on non-TTY streams and `TERM=dumb`, and support `--json` output mode across tailers and status tools for piping to `jq` or scripts.

### 3.1 Event Line Formatting Convention (Anatomy)

Live tailers (such as `scripts/analytics/tail_events.py`) follow a compact, greppable single-line format modeled after Unix/observability logging idioms, e.g. `22:25:32 [CTRL] StreamConnectedEvent timestamp=''`:

| Segment | Origin / Convention | Purpose |
| :--- | :--- | :--- |
| **`22:25:32`** | **ISO 8601 time-of-day** (`HH:MM:SS`) | Shortened timestamp that fits narrow terminals without wrapping. |
| **`[CTRL]`** | **Bracketed tag** (syslog / `logging` style) | Visually separates event categories (`[CTRL]`, `[EVENT]`, `[ERR]`) at a glance. |
| **`StreamConnectedEvent`** | **Type / event identifier** | Names the domain object or event class immediately after the tag. |
| **`timestamp=''`** | **`logfmt` (`key=value`)** | Human-scannable and `grep`-friendly structured key-value fields. |

#### Adopted `logfmt` Core Rules & Conventions (`https://brandur.org/logfmt`)

`scripts/lib/ui/` and `scripts/lib/tailers.py` adopt the following `logfmt` conventions for event and log lines:

| Rule | Pattern / Example | Purpose |
| :--- | :--- | :--- |
| **1. Flat `key=value` pairs** | `level=info tag=stopping_fetchers id=123` | Eliminates ad-hoc formatting guesswork; new attributes simply append `key=value`. |
| **2. Quote values with spaces** | `msg="Stopping all fetchers"` | Keeps whitespace as the delimiter so `grep`, `awk`, and parsers never split values. |
| **3. Include `msg` + `level` + `tag`** | `level=info msg="Stopping..." tag=stopping_fetchers` | `msg` supports quick human scanning; `tag` gives scripts and queries a stable identifier. |
| **4. Dev-friendly column layout** | `info \| Stopping all fetchers  tag=...` | Human TTY mode surfaces `level` and `msg` on the left and dims `key=value` pairs on the right; `--plain` emits unstyled `logfmt`. |
| **5. Carry context on one line** | `tag=request_error error_class=NoMethodError status=500` | Attaching session/event context lets a single line explain an outcome or failure. |

### 3.2 Progress, Spinners, and Status Conventions

Built on native `rich.progress.Progress`, `rich.console.Console.status()`, and `rich.live.Live` (no external Go/TUI ports):

1. **Avoid the silent treatment (with `--quiet`):** Always show meaningful progress during work and leave a concise summary when done; offer `--quiet` for scripts.
2. **Event-driven spinners (short / unknown-duration work):** Use spinners only for brief steps without a known total, and advance/tick on actual progress so a stalled process stops spinning instead of faking activity.
3. **`X / Y` counters (preferred when total is known):** Display `completed / total` (e.g., `120 / 500 events`) so users can gauge remaining time and spot hangs.
4. **Progress bars only for lengthy/parallel batch work:** Skip bars for quick sequential steps; use a single overall bar when tracking a multi-step batch job.
5. **Clean final log & tense shift (`-ing` → `-ed`):** Clear transient spinners/bars on completion, respect `NO_COLOR`/`--no-color`/`--plain`, and switch active verbs (`Exporting...`, `Stopping...`) to past tense (`Exported...`, `Stopped...`) once finished.

---

## 4. Shared Tailer Base (`scripts/lib/tailers.py`)

* **Standardized Connection Flags:** `--url` (default `http://michael-desktop:8080` or `ED_TELEMETRY_URL`), `--endpoint`, `--api-key`, `--json`, and `--limit`.
* **Graceful Shutdown & Error Reporting:** Unified `KeyboardInterrupt` handling, actionable HTTP connection error messages, and consistent exit codes.

---

## 5. Authoritative CLI UI & Output References

* **Command Line Interface Guidelines:** [https://clig.dev/](https://clig.dev/)
* **12 Factor CLI Apps:** [https://medium.com/@jdxcode/12-factor-cli-apps-dd3c227a0e46](https://medium.com/@jdxcode/12-factor-cli-apps-dd3c227a0e46)
* **POSIX Utility Conventions:** [https://pubs.opengroup.org/onlinepubs/9699919799/basedefs/V1_chap12.html](https://pubs.opengroup.org/onlinepubs/9699919799/basedefs/V1_chap12.html)
* **GNU Coding Standards (CLI):** [https://www.gnu.org/prep/standards/html_node/Command_002dLine-Interfaces.html](https://www.gnu.org/prep/standards/html_node/Command_002dLine-Interfaces.html)
* **`NO_COLOR` Standard:** [https://no-color.org/](https://no-color.org/)
* **`logfmt` Structured Logging:** [https://brandur.org/logfmt](https://brandur.org/logfmt)
* **Rich Documentation (Tables, Rules, Themes, Live):** [https://rich.readthedocs.io/en/stable/](https://rich.readthedocs.io/en/stable/)
* **Twelve-Factor App (Logs & Config):** [https://12factor.net/](https://12factor.net/)
* **Typer CLI Conventions:** [https://typer.tiangolo.com/](https://typer.tiangolo.com/)
* **Heroku CLI Style Guide (Human vs. Machine Output, `grep`-Parseable Tables, Color):** [https://devcenter.heroku.com/articles/cli-style-guide](https://devcenter.heroku.com/articles/cli-style-guide)
* **Microsoft Azure CLI — Output Formats (`table`, `json`, `yaml`, `tsv`, `none`):** [https://learn.microsoft.com/en-us/cli/azure/format-output-azure-cli](https://learn.microsoft.com/en-us/cli/azure/format-output-azure-cli)
* **Evil Martians — CLI UX Best Practices (Progress & Live Terminal Displays):** [https://evilmartians.com/chronicles/cli-ux-best-practices-3-patterns-for-improving-progress-displays](https://evilmartians.com/chronicles/cli-ux-best-practices-3-patterns-for-improving-progress-displays)

---

## 6. Next Steps

1. Review and refine RFC 0022.
2. Implement `scripts/lib/ui/` and `scripts/lib/tailers.py` with unit tests in `tests/unit/` (including `NO_COLOR=""`, `NO_COLOR="0"`, `NO_COLOR="1"`, and `--no-color` cases).
3. Migrate `scripts/analytics/` tailers and `scripts/session.py`'s `SessionPresenter` to `scripts/lib/ui/`.
