---
title: "RFC 0031: Fleet CLI Standards, Interface Patterns, and Display Conventions"
tags: ["rfc", "cli", "clig", "ux", "standards", "fleet"]
created_at: "2026-12-30"
last_updated_at: "2026-12-30"
---

# RFC 0031: Fleet CLI Standards, Interface Patterns, and Display Conventions

* **Status:** Draft
* **Date:** 2026-12-30
* **Author:** `@mnaatjes`
* **References:**
  * `architecture/rfcs/0022_cli_ui_standardization_and_tailer_library.md`
  * `architecture/rfcs/0024_session_cli_help_and_clig_compliance.md`
  * `architecture/rfcs/0025_session_cli_output_and_error_handling.md`
  * `architecture/rfcs/0030_fleet_facade_standards_and_invariants.md`
  * `https://clig.dev/`

---

## 1. Context and Goal

With Python facades standardized across the `ed-*` fleet (`RFC 0030` / `FAC-01`–`FAC-10`), the next alignment target is the command-line interface (CLI) layer. In `ed-integration-smoke`, `RFC 0024` (`clig.dev/#help`) and `RFC 0025` (`clig.dev/#output`, `clig.dev/#errors`) established concrete patterns implemented in `scripts/session.py` and `scripts/lib/ui/` (`console.py`, `components.py`, `formatters.py`, `theme.py`).

This RFC extracts those proven practices into **10 binding fleet-wide CLI standards (`CLI-01`–`CLI-10`)** governing invocation, help, output modes, display primitives, progress indicators, and error handling across all `ed-*` packages that expose a CLI.

---

## 2. Reference Implementation Summary (`ed-integration-smoke`)

| Area | Source | Implemented Pattern |
| :--- | :--- | :--- |
| **Help & Orientation** | `RFC 0024`, `scripts/session.py` | `RawDescriptionHelpFormatter`, `Examples:` + `Docs & Support:` epilogs, `help [subcommand]` routing, exit `0` on bare invocation |
| **Output Modes & Precedence** | `RFC 0025`, `scripts/lib/ui/console.py` | `OutputMode` (`rich`, `plain`, `json`, `quiet`) with deterministic precedence (`--json` > `--plain` > `--quiet` > `rich`) |
| **Color & TTY Gating** | `RFC 0025`, `scripts/lib/ui/console.py` | `create_console()` honors `NO_COLOR`, `TERM=dumb`, `--no-color`, and independent `stdout`/`stderr` TTY detection |
| **Display Primitives** | `scripts/lib/ui/components.py` | Borderless `kv_table(box=None)` for SSH copy-paste, `section_rule()`, `status_badge()` with ASCII tokens (`[OK]`, `[WARN]`, `[ERR]`, `[INFO]`), no emojis |
| **Progress & Live Loops** | `RFC 0025`, `scripts/lib/ui/components.py` | `create_progress(..., enabled=...)` disabled on non-TTY/`--plain`/`--json`/`--quiet`; single `X / Y` bar for bounded work, `Live` only on TTYs for streams |
| **Error Boundary** | `RFC 0025`, `scripts/session.py` | `main()` catches expected operational errors (concise `stderr` + remediation, exit `1`) and logs unexpected exceptions to `.local/logs/` with issue URL |

---

## 3. Enumerated Fleet CLI Standards (`CLI-01`–`CLI-10`)

### 3.1 Help, Invocation, and Discoverability (`CLI-01`–`CLI-03`)

1. **`CLI-01` — Safe No-Arg Orientation (Exit `0`):**
   Invoking a multi-command CLI with no arguments MUST NOT emit a harsh parser error (`exit 2`). Print a concise 1-line summary, 2–3 copy-pasteable examples, and a `--help` hint, then exit `0`.

2. **`CLI-02` — `clig.dev/#help` Formatting & `help` Subcommand:**
   Root and subcommand help MUST preserve multi-line formatting (e.g., `RawDescriptionHelpFormatter` in `argparse` or equivalent in `typer`), include copy-pasteable `Examples:` and `Docs & Support:` blocks (local docs + GitHub issues URL), list most common commands first, and support `<cli> help [subcommand]` alongside `-h` / `--help`.

3. **`CLI-03` — Standard Global Flags & SSoT Version:**
   Every fleet CLI MUST support the canonical global flag set with consistent names and semantics:
   * `-V` / `--version`: Print `<package> <version>` pulled from the package Single Source of Truth (`__version__` / `importlib.metadata.version()`, managed by `bump-my-version` and `pyproject.toml`) and exit `0`. Reserve `-v` strictly for `--verbose`.
   * `--json`: Emit valid machine-readable JSON to `stdout`.
   * `--plain`: Emit unstyled, line-oriented plain text to `stdout` (pipe-safe for `grep`/`awk`).
   * `-q` / `--quiet`: Suppress non-essential `stdout` status output (errors remain on `stderr`).
   * `-v` / `--verbose`: Enable developer diagnostics (subcommand args, timings, inline tracebacks).
   * `--no-color`: Explicitly disable ANSI escape sequences.

### 3.2 Output Modes, Color Palette, and Display (`CLI-04`–`CLI-07`)

4. **`CLI-04` — Deterministic Output Mode Precedence:**
   Output mode resolution MUST follow the strict precedence order: `--json` > `--plain` > `--quiet` > `rich` (default interactive mode). Data goes to `stdout`; diagnostics, progress, and errors go to `stderr`.

5. **`CLI-05` — Semantic Color Palette & TTY/Animation Gating:**
   Interactive Rich output MUST use the standard semantic palette (`ok`/`pass`: `bold green`, `warn`: `yellow`, `err`: `bold red`, `info`/`accent`: `cyan`, `muted`/`ts`: `dim`, `label`: `bold white`). ANSI color MUST be disabled automatically when the target stream (`stdout` or `stderr`, checked independently) is not a TTY, `NO_COLOR` is set and non-empty, `TERM=dumb`, or `--no-color` is passed. `rich.live.Live` refresh loops and progress bars MUST be disabled whenever `stdout` is not a TTY or `--json`, `--plain`, or `--quiet` is active.

6. **`CLI-06` — Strict No-Emojis Rule & ASCII-Only Tokens:**
   Emojis are strictly prohibited across all CLI help text, prompts, status lines, tables, and error output. Status badges MUST use plain ASCII tokens (`[OK]`, `[WARN]`, `[ERR]`, `[INFO]`) and multi-item checklists/trees MUST use ASCII checkboxes (`[x]`, `[ ]`), ensuring legibility across SSH terminals, logs, and plain-text captures.

7. **`CLI-07` — Borderless Tables, Section Rules, and `logfmt` Streams:**
   * Key-value and summary tables MUST use borderless formatting (`box=None`, `pad_edge=False`, `padding=(0, 2, 0, 0)`) with `Rule` section dividers (`style="accent"`) so operators can copy values cleanly over SSH.
   * Streaming/event lines MUST follow the `logfmt`-compatible anatomy: `HH:MM:SS [TAG] EventName key=value`.

### 3.3 Progress, State Transitions, and Errors (`CLI-08`–`CLI-10`)

8. **`CLI-08` — Honest Progress, Dimmed Trees, and State Transitions:**
   * Bounded operations with known total `Y` MUST use a single `X / Y` progress bar (`transient=True`, TTY only, cleared on exit).
   * Open-ended streams and brief unknown-duration steps MUST use an event-driven spinner or byte/frame activity indicator rather than a fake percentage bar.
   * Multi-step progress trees MUST render completed steps in `dim` (greyed out) with `[x]` / `[OK]`, active steps highlighted, and pending steps as `[ ]`.
   * State-changing commands (start/stop/export) MUST print explicit past-tense completion confirmation (`-ing` → `-ed`, e.g., `[OK] Stopped ...`) and a concise next-step hint unless `--quiet` or `--json` is set.

9. **`CLI-09` — Structured Error Rewriting (`stderr` + Exit Codes):**
   `main()` MUST wrap command dispatch in an error boundary that catches expected operational failures (`FileNotFoundError`, `RuntimeError`, config/YAML parse errors, connection errors) and prints a concise `stderr` message stating cause + concrete remediation, without raw Python tracebacks unless `--verbose` is passed. Use exit `0` for success, `1` for operational/runtime failures, and `2` for CLI usage/argument errors.

10. **`CLI-10` — Unexpected Error Log File & Issue Routing:**
    Uncaught exceptions MUST write the full traceback and invocation context to a local log file (e.g., `.local/logs/<cli>_error_<timestamp>.log`), print the exception summary + log path + repository `issues` URL to `stderr`, and exit `1`.

---

## 4. Next Steps

1. Inventory all existing and planned `ed-*` package CLIs (`ed-telemetry`, `ed-connector`, `ed-harness`, `ed-translator`, etc.) against `CLI-01`–`CLI-10`.
2. Align CLI framework conventions (`argparse` vs `typer` for package CLIs) and build a fleet CLI compliance check analogous to `scripts/audit_facades.py`.
