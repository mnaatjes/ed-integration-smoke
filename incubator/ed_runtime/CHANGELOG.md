# Changelog

All notable changes to the `ed-runtime` incubated package will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- **Hexagonal Incubator Scaffold (`ADR 0036` & `RFC 0009`):**
  - Created `incubator/ed_runtime/` with `pyproject.toml`, `core/ports/`, `core/application/orchestrator.py`, `adapters/driven/`, `adapters/driving/`, `bootstrap/composition.py`, and boundary AST tests (`PR #136`).
- **Telemetry Lifecycle, Remote Attach & Control (`UC-01`–`UC-03`):**
  - Authored Cockburn Sea-Level RUP specifications `UC-01`, `UC-02`, and `UC-03` (`PR #136`).
  - Implemented `ManagedSidecarAdapter`, `RemoteTelemetryAdapter`, and shared `TelemetryHttpClient` (`httpx`, `X-API-Key` auth, `/api/v1/system/health`, `/system/watcher`, `/system/game-process`, `/system/control`) (`PR #136`).
- **Domain Pipeline, Connector Routing & Replay Verification (`UC-04`–`UC-06`):**
  - Authored RUP specifications `UC-04`, `UC-05`, and `UC-06` (`PR #141`).
  - Implemented `EventClientStreamAdapter` (`ed-event-client`), `StateReducer` (`ed-state-client`), `ConnectorRouterAdapter` (`ed-translator` + `ed-connector` with `--dry-run` recording and per-target failure isolation), and `UC-04`–`UC-06` test suites including offline `ed-harness` replay tests (`PR #142`).
- **`RFC 0031` Typer CLI & `RFC 0043` 3-Layer CLI Tests:**
  - Implemented `ed_runtime.adapters.driving.cli` with `run`, `status`, `watch`, `state`, `events`, `connectors`, and `help` subcommands, deterministic output precedence (`--json` > `--plain` > `-q` > `rich`), and `CLI-09`/`CLI-10` error boundary (`PR #136`, `PR #142`).
  - Added `CliRunner` matrix, `subprocess`/`pty` TTY-gating, and `pexpect` interactive `SIGINT` test suites (`PR #138`).

### Fixed
- Propagated `typer.Exit` / `TyperException` exit codes in `main()` and enforced ASCII `-` rule characters in Rich status output (`PR #138`).
- Mapped `ed-telemetry`'s `WatcherStatusDTO` fields (`is_active`, `monitored_directory`) in `TelemetryHttpClient.get_status()` and caught `BaseException` during sidecar startup for clean `Ctrl+C` child termination (`PR #139`).
- Surfaced last connection/HTTP failure cause in `SidecarStartupError` on health-poll timeout and documented remote host setup prerequisites in `UC-02` (`PR #140`).
- Preserved multi-line `Examples:` and `Docs & Support:` help epilog formatting with Click `\b` blocks and added one-shot `state` hydration from `/api/v1/journal/events` (`order=desc`, `{"data": [...]}` unwrap) and `/api/v1/state`, plus full 5-slice `GameState` JSON output (`PR #143`, `PR #144`).

## [0.1.0] - 2027-01-02

### Added
- Initial `ed-runtime` incubator baseline (`Phase 1`: Spike & Exploration).
