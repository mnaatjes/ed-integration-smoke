---
title: "RFC 0043: CLI Human-Simulation and Combinatorial Matrix Testing in ed-runtime"
tags: ["rfc", "cli", "testing", "typer", "pexpect", "pty", "ed-runtime", "rfc-0031"]
created_at: "2027-01-02"
last_updated_at: "2027-01-02"
status: "draft"
---

# RFC 0043: CLI Human-Simulation and Combinatorial Matrix Testing in `ed-runtime`

* **References:**
  * `architecture/rfcs/0031_fleet_cli_standards_and_conventions.md`
  * `architecture/rfcs/0042_use_case_prototyping_and_replay_procedure.md`
  * `incubator/ed_runtime/README.md`
  * `incubator/ed_runtime/src/ed_runtime/adapters/driving/cli.py`

## 1. Context & Problem Statement

As `incubator/ed_runtime/` grows across `UC-01`–`UC-06`, manual terminal spot-checks cannot reliably cover every combination of subcommands (`run`, `status`, `watch`, `help`), global output flags (`--json`, `--plain`, `--quiet`, `--verbose`, `--no-color`), environment variables (`NO_COLOR`, `TERM=dumb`, `ED_TELEMETRY_URL`, `ED_API_KEY`), and error states (`401`, `503`, `ConnectError`, invalid arguments).

We need a systematic, automated CLI test architecture that exercises `ed-runtime` as a human operator would—covering both fast in-process flag matrices and real OS process / pseudo-terminal (`pty`) / `SIGINT` behavior.

## 2. Considered Testing Tiers

| Tier / Tool | Execution Model | What It Verifies | Trade-Offs |
| :--- | :--- | :--- | :--- |
| **Option 1: `typer.testing.CliRunner` only** | In-process Click/Typer runner (`stdout`/`stderr`/`exit_code`). | Fast combinatorial `@pytest.mark.parametrize` matrix across all flags, modes, and mocked HTTP states. | Does not test real OS `SIGINT`/`SIGTERM`, `pty` TTY detection, or `main()` entry-point wrapping. |
| **Option 2: `subprocess` + `pty` + `pexpect` only** | Spawns real OS processes for every case. | True TTY vs. pipe behavior, signals, and interactive `run` shutdown. | Too slow for a full N × M flag matrix. |
| **Option 3: Layered Hybrid (`CliRunner` + `subprocess`/`pty` + `pexpect`)** *(Recommended)* | Combines in-process `CliRunner` for the full flag matrix with `subprocess`/`pty` and `pexpect` for real process, TTY, and `SIGINT` lifecycle tests. | **100% coverage:** Fast matrix checks + true human-simulated terminal & signal verification. | Requires adding `pexpect` as an optional dev dependency (with clean skip/guard if absent). |

## 3. Recommendation

Adopt **Option 3 (Layered Hybrid)** inside `incubator/ed_runtime/tests/`:

1. **Layer 1 — Combinatorial Flag & Mode Matrix (`typer.testing.CliRunner`):**
   * Parametrize across all subcommands (`status`, `watch start`, `watch stop`, `help`, bare invocation) × all 4 output modes (`rich`, `--plain`, `--json`, `--quiet`) × environment overrides (`NO_COLOR=1`, `TERM=dumb`).
   * Assert deterministic precedence (`--json` > `--plain` > `--quiet` > `rich`), valid JSON parsing, ASCII-only output (no emojis), and exact exit codes (`0`, `1`, `2`).
2. **Layer 2 — Real Process & TTY Gating (`subprocess` + stdlib `pty`):**
   * Invoke `.venv/bin/python -m ed_runtime.adapters.driving.cli` as a real OS subprocess to verify `main()` error-boundary exit codes (`0`/`1`/`2`), piped non-TTY ANSI stripping, and `pty`-attached TTY rendering.
3. **Layer 3 — Interactive Human-Session Simulation (`pexpect`):**
   * Spawn interactive `ed-runtime run` in a pseudo-terminal against a lightweight local test HTTP server (or `ed-telemetry` test stub), `expect()` the `[OK] Connected` banner, send `Ctrl+C` (`sendintr()`), and assert `[OK] Stopped ed-runtime cleanly.` with exit code `0`.

## 4. Implementation Steps

1. **Dev Dependency:** Add `pexpect>=4.9.0` to `ed-integration-smoke` `[dependency-groups] dev` (and `incubator/ed_runtime` dev/test docs) via `uv` when authorized.
2. **Matrix Suite (`tests/test_cli_matrix.py`):** Implement `@pytest.mark.parametrize` `CliRunner` tests covering every subcommand × output mode × error state (`401`, `503`, `ConnectError`, `BadParameter`), plus JSON schema and no-emoji assertions.
3. **Process & PTY Suite (`tests/test_cli_process_and_pty.py`):** Implement `subprocess` tests for `main()` exit codes (`0`/`1`/`2`), `NO_COLOR`/`TERM=dumb` env vars, and `pty.openpty()` TTY vs. pipe ANSI checks.
4. **Interactive `pexpect` Suite (`tests/test_cli_interactive.py`):** Implement a `pexpect.spawn` test using an ephemeral local `http.server` health stub to verify `ed-runtime run` -> `[OK] Connected` -> `Ctrl+C` (`SIGINT`) -> clean shutdown (`exit 0`).
5. **Verification Gate:** Run `ruff check .`, `mypy`, `lint-imports`, and `pytest incubator/ed_runtime/tests` as part of the standard `verify-all` workflow.
