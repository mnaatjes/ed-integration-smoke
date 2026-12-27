---
title: "RFC 0024: Session CLI Help and clig.dev Compliance"
tags: ["rfc", "ed-integration-smoke", "session", "cli", "clig", "help"]
created_at: "2026-12-27"
last_updated_at: "2026-12-27"
---

# RFC 0024: Session CLI Help and `clig.dev` Compliance

* **Status:** Draft
* **Date:** 2026-12-27
* **Author:** `@mnaatjes`
* **References:**
  * `architecture/rfcs/0022_cli_ui_standardization_and_tailer_library.md`
  * `architecture/rfcs/0023_session_tail_unification_and_observer_architecture.md`
  * `architecture/adr/0038_workbench_session_launcher_and_regime_orchestration.md`
  * `https://clig.dev/#help`

---

## 1. Context and Problem Statement

`scripts/session.py` uses Python's `argparse` to dispatch workbench commands (`live`, `replay`, `export`, `down`, and the `tail` subcommand proposed in RFC 0023). While `-h` and `--help` work out of the box, an audit against the Command Line Interface Guidelines (`https://clig.dev/#help`) identified four gaps:

1. **No-argument invocation fails harshly:** Running `scripts/session.py` with no arguments prints `error: the following arguments are required: command` and exits `2`, instead of showing concise orientation help.
2. **No usage examples:** Neither the root `--help` nor subcommand `--help` pages include copy-pasteable `Examples:` blocks.
3. **No documentation or support links:** Help text does not point operators to `docs/how-to/run_workbench_sessions.md`, `docs/reference/session_cli_and_config.md`, or the repository issue tracker.
4. **No `help` subcommand:** Git-style `session.py help` / `session.py help <subcommand>` is absent.

This RFC specifies a minimal, backwards-compatible refactor of `scripts/session.py`'s `argparse` configuration to satisfy `clig.dev/#help` without introducing external parser dependencies.

---

## 2. Gap Audit (`clig.dev/#help`)

| Guideline | Current State | Target State |
| :--- | :--- | :--- |
| **`-h` / `--help` on root & subcommands** | Supported | Retain unchanged; `-h` never overloaded |
| **Most common commands first** | Supported (`live, replay, export, down`) | Retain order and append `tail` per RFC 0023 |
| **Concise help when invoked with no args** | Prints `argparse` error + exit `2` | Print concise intro, 2–3 examples, and `--help` hint (exit `0`) |
| **Lead with / include examples** | Missing | Add `Examples:` `epilog` on root parser and key subcommands |
| **Link to docs & support path** | Missing | Include local docs paths and GitHub repo URL in `epilog` |
| **`help` subcommand (`git`-like)** | Missing | Support `session.py help [command]` routing to `parser.print_help()` |

---

## 3. Proposed Design (`argparse` Refactor)

All changes remain isolated inside `scripts/session.py` using standard-library `argparse`:

### 3.1 `RawDescriptionHelpFormatter` + `Examples:` Epilog

Configure the root `ArgumentParser` and each subparser with `formatter_class=argparse.RawDescriptionHelpFormatter` so multi-line `Examples:` and `Docs:` blocks render cleanly without line-wrapping distortion.

```text
Examples:
  .venv/bin/python scripts/session.py live
  .venv/bin/python scripts/session.py replay .local/sample_events.jsonl
  .venv/bin/python scripts/session.py tail --view events
  .venv/bin/python scripts/session.py down

Docs & Support:
  How-to:    docs/how-to/run_workbench_sessions.md
  Reference: docs/reference/session_cli_and_config.md
  Issues:    https://github.com/mnaatjes/ed-integration-smoke/issues
```

### 3.2 Concise Help on Empty Invocation

Change `sub = parser.add_subparsers(dest="command", required=False)` so running `scripts/session.py` with no arguments (or only `--config`) does not emit a hard `argparse` error:

* When `args.command is None`: print a concise summary (description, top 3 examples, and `Run 'session.py --help' for all options.`) and return `0`.
* When `ed-harness` or Docker errors occur during an actual command, keep non-zero exit codes unchanged.

### 3.3 `help` Subcommand Routing

Add a `help` subparser accepting an optional `topic` positional argument (`nargs="?"`):

* `session.py help` prints root `parser.print_help()` and returns `0`.
* `session.py help <subcommand>` prints that subparser's help (or exits `2` with an unknown-command message if `<subcommand>` does not exist).

### 3.4 Per-Subcommand Examples

Each subparser (`live`, `replay`, `export`, `down`, and `tail` from RFC 0023) defines a short 1–2 line `epilog` showing the default invocation and one common flag override (for example, `--no-otel` on `live` or `--otel --max-events 100` on `replay`).

---

## 4. Compatibility & Impact

* **Backwards Compatibility:** Existing scripts, CI invocations, and `tests/unit/test_session_launcher.py` passing explicit subcommands (`live`, `replay`, `export`, `down`) are unaffected.
* **Test Updates:** Tests expecting empty `main([])` to raise `SystemExit(2)` will be updated to assert `main([]) == 0` and concise help output on `stdout`, plus new unit tests for `help` and `help <subcommand>`.
* **Documentation Updates:** `docs/reference/session_cli_and_config.md` will document `session.py help` alongside `-h` / `--help`.

---

## 5. Verification Criteria

1. `.venv/bin/python scripts/session.py` (no args) prints concise help + examples and exits `0`.
2. `.venv/bin/python scripts/session.py -h` and `--help` print full help with `Examples:` and `Docs & Support:`.
3. `.venv/bin/python scripts/session.py help live` matches `live --help`.
4. Quality gates pass: `.venv/bin/ruff check .`, `.venv/bin/mypy scripts/ tests/`, `.venv/bin/pytest -m "not smoke"`.
