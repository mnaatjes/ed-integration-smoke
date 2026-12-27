---
title: "RFC 0025: Session CLI Output and Error Handling Upgrades"
tags: ["rfc", "ed-integration-smoke", "session", "cli", "clig", "output", "errors"]
created_at: "2026-12-27"
last_updated_at: "2026-12-27"
---

# RFC 0025: Session CLI Output and Error Handling Upgrades

* **Status:** Draft
* **Date:** 2026-12-27
* **Author:** `@mnaatjes`
* **References:**
  * `architecture/rfcs/0022_cli_ui_standardization_and_tailer_library.md`
  * `architecture/rfcs/0023_session_tail_unification_and_observer_architecture.md`
  * `architecture/rfcs/0024_session_cli_help_and_clig_compliance.md`
  * `https://clig.dev/#output`
  * `https://clig.dev/#errors`

---

## 1. Context and Problem Statement

`scripts/session.py` currently renders status with Rich `Live` unconditionally, prints no confirmation on `down`, lacks machine-readable output modes (`--json` / `--plain`), and lets unhandled exceptions (`FileNotFoundError`, `RuntimeError`, `yaml.YAMLError`) print raw Python tracebacks to the terminal.

This RFC adopts the recommendations from **`https://clig.dev/#output`** (explicitly **excluding emoji usage**) and **`https://clig.dev/#errors`** to upgrade `scripts/session.py` output behavior, scripting ergonomics, and error diagnostics, wired through the shared presentation primitives in `scripts/lib/ui/` (RFC 0022).

---

## 2. Output Behavior Upgrades (`clig.dev/#output`, No Emojis)

### 2.1 Global Output Flags

Add consistent global flags to `scripts/session.py`:

* `--json`: Emit structured JSON to `stdout` for piping to `jq` or automation scripts.
* `--plain`: Emit unstyled, line-oriented plain text (one record per line, pipe-safe for `grep` / `awk`).
* `-q` / `--quiet`: Suppress non-essential status output (errors still go to `stderr`).
* `-v` / `--verbose`: Enable developer diagnostic details (subcommand argv, timings, and inline tracebacks).
* `--no-color`: Explicitly disable ANSI color output.

### 2.2 TTY, Color, and Animation Rules

1. **Color gating:** Disable ANSI color when `stdout` (or `stderr`, checked independently) is not a TTY, `NO_COLOR` is set and non-empty, `TERM=dumb`, or `--no-color` is passed.
2. **Animation gating:** Disable `rich.live.Live` refresh loops whenever `stdout` is not a TTY, `--plain` is set, `--json` is set, or `--quiet` is set. Emit a single final summary instead of animated redraws.
3. **ASCII-only status markers:** Use plain ASCII markers (`[OK]`, `[WARN]`, `[ERR]`) rather than emojis.

### 2.3 Explicit State Transitions & Next-Step Hints

* **`down`:** Print `[OK] Stopped observability stack (ed-harness-otel-lgtm).` (currently silent) unless `--quiet` is set.
* **`live` / `replay`:** On clean exit, print capture/session summary (path, byte count, exit code) and suggest the next logical command (for example, `session.py export` or `session.py down`).
* **`export`:** Print the output bundle directory and file count, or structured JSON when `--json` is passed.

### 2.4 Per-Command Progress & Status Behavior

Following the progress conventions in RFC 0022 Section 3.2 (implemented with `rich.progress.Progress`, `Console.status()`, and `rich.live.Live` on TTYs):

| Command | Behavior | Rationale |
| :--- | :--- | :--- |
| **`live` & `tail`** | Keep `Live` status table; **no progress bar**; tie activity indicator to actual incoming bytes/frames. | Open-ended stream has no `Y` total; event-driven ticking reveals stalls. |
| **`replay`** | **Single `X / Y` + `Progress` bar** (TTY only, cleared on exit). | Corpus size / `--max-events` is known upfront. |
| **`export`** | **Spinner or `X / Y` step indicator**, clearing to `[OK] Exported bundle to ...` | Gives feedback during Stage 2 aggregation and leaves a clean past-tense log. |
| **`down`** | `Stopping observability stack...` → `[OK] Stopped observability stack.` | Replaces current silent exit with clear `-ing` → `-ed` state transition. |

---

## 3. Error Handling Upgrades (`clig.dev/#errors`)

### 3.1 Human-Readable Error Rewriting

Wrap `main()` dispatch in a structured error boundary that catches expected operational failures and prints concise, actionable remediation to `stderr` (with the core cause and fix at the end):

| Exception / Condition | Current Behavior | Upgraded Behavior (`stderr`) |
| :--- | :--- | :--- |
| `ed-telemetry` unreachable | Raw `RuntimeError` traceback | `Error: Cannot reach ed-telemetry at <url>. Start ed-telemetry or pass --url <url>.` |
| Docker / Compose failure | Raw `RuntimeError` traceback | `Error: Docker Compose stack failed. Verify Docker is running or pass --no-otel.` |
| Missing `--file` on `replay` | Raw `FileNotFoundError` traceback | `Error: Replay file not found: <path>. Pass a valid .jsonl or .jsonl.gz file.` |
| Invalid `session.yaml` / `bundles.yaml` | Raw `yaml.YAMLError` traceback | `Error: Invalid YAML in <path> (line <N>). Fix syntax or pass --config.` |

### 3.2 Unexpected Errors & Debug Log File

When an unexpected `Exception` occurs (not caught above):

1. Write the full Python traceback and command context to `.local/logs/session_error_<timestamp>.log`.
2. Print a brief, high-signal message to `stderr` (unless `--verbose` is active, which also prints the traceback inline):

```text
Error: Unexpected failure (<ExceptionType>: <message>).
Debug traceback saved to: .local/logs/session_error_20261227_221000.log
Report issues at: https://github.com/mnaatjes/ed-integration-smoke/issues
```

3. Exit with a non-zero exit code (`1`).

---

## 4. Integration with RFC 0022, RFC 0023, and RFC 0024

* **RFC 0022 (`scripts/lib/ui/`):** Provides the `Console` factory (`NO_COLOR`, `TERM=dumb`, `--no-color`, TTY detection) and ASCII status badges consumed by `SessionPresenter`.
* **RFC 0023 (`session.py tail`):** Inherits `--json`, `--plain`, `--quiet`, `--no-color`, and the `main()` error boundary automatically.
* **RFC 0024 (`clig.dev/#help`):** Complements this RFC by covering `--help`, no-argument orientation, and `help` subcommand routing.

---

## 5. Verification Criteria

1. Non-TTY execution (`session.py live ... | cat` or `--plain`) emits zero ANSI escape sequences and zero `Live` spinner redraws.
2. `session.py export --json` outputs valid JSON parseable by `json.loads()`.
3. Expected failures (`FileNotFoundError`, `RuntimeError`) exit non-zero with a human-readable `stderr` message and no Python traceback unless `--verbose` is passed.
4. Unexpected exceptions write `.local/logs/session_error_*.log` and print the issue URL.
5. Quality gates pass: `.venv/bin/ruff check .`, `.venv/bin/mypy scripts/ tests/`, `.venv/bin/pytest -m "not smoke"`.
