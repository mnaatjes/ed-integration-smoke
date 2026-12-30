# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- **Fleet `uv` Workspace & Lockfile Compliance (`RFC 0035`):**
  - Added `scripts/inspect_uv.py`, `scripts/audit_uv.py` (`UV-01`..`UV-11`), and `tests/unit/test_uv_audit.py` (`PR #116`).
  - Added `.github/workflows/uv_invariants.yml` PR gate and `.pre-commit-config.yaml` `uv lock --check` hook (`PR #117`).
- **CI Fleet Audits & CLI Behavioral Contracts:**
  - Integrated strict self-audits into `.github/workflows/ci.yml` and cross-repo fleet audits into `.github/workflows/fleet_audit.yml` (`PR #112`).
  - Added `KeyboardInterrupt` exit `130` in `scripts/session.py`, `tests/unit/test_cli_contracts.py`, and behavioral probes in `scripts/audit_clis.py` (`PR #113`).
- **Fleet MCP Compliance & Workbench Server (`RFC 0033`):**
  - Added `scripts/inspect_mcp.py` and `scripts/audit_mcp.py` fleet MCP capability & contract gate (`PR #110`).
  - Added read-only workbench MCP server (`scripts/mcp_server.py`), offline unit tests (`tests/unit/test_mcp_server.py`), and `docs/reference/mcp_server.md` (`PR #111`).
  - Bumped `ed-telemetry` (`v1.4.1`) and `ed-harness` (`v0.10.0`) pins in `pyproject.toml`.
- **Event Counts & Sequence Latency Analyzers (`ADR 0049`):**
  - Added `EventCountsAnalyzer` (`event-counts`, `src/analyzers/event_counts.py`) emitting `analyzer_event_total` running totals and per-category/source/topic summaries (PR #82, PR #83).
  - Added `SequenceLatencyAnalyzer` (`sequence-latency`, `src/analyzers/sequence_latency.py`) emitting `analyzer_sequence_latency_ms`, latency-spike findings, and `p95_ms`/`avg_ms`/`max_ms` stream summaries ([ADR 0049](architecture/adr/0049_sequence_latency_analyzer.md), PR #86).
- **Variable-Speed Replay (`ADR 0048`):**
  - Bumped `ed-harness` to `v0.7.0` and wired `--speed` (`max`/`fast`, `realtime`, or float multiplier) and `--max-gap` into `scripts/session.py replay` and `scripts/lib/ingress_runners.py` ([ADR 0048](architecture/adr/0048_variable_speed_replay_and_grafana_telemetry.md), PR #84).
- **Grafana Analyzers Dashboard:**
  - Provisioned `observability/grafana/dashboards/ed_harness_analyzers.json` (`uid: ed-harness-analyzers`) with 5 panels (`Cross-Source Agreement Score`, `Confluence Arrival Skew`, `Value Conflict Events`, `Analyzer Events Processed`, `Sequence / Cadence Latency`) aggregating across ephemeral `instance` UUIDs with `showPoints: "always"` (PR #83, PR #86).

### Fixed
- Unwrapped stringified `telemetry.journal` inner JSON (`payload["payload"]`) and added PascalCase paths (`Ship`, `StarSystem`, `Docked`) for `ed-event-client` in `src/analyzers/_property_extract.py` (PR #82).
- Updated `ValueDivergenceAnalyzer` to emit cumulative running conflict totals (`_total_conflicts`) for `property_confluence_conflict_total` instead of `1.0` (PR #85).

## [0.9.0] - 2026-12-29

### Added
- **Canonical Workbench Analyzers & Session CLI Wiring (`ADR 0047`, `SDD-018`, `RFC 0028`):**
  - Created `src/analyzers/` (`registry.py`, `_property_extract.py`, `timing_skew.py`, `value_divergence.py`) implementing `EnvelopeAnalyzerPort` for `timing-skew` and `value-divergence` (emitting `MetricRecord`s, real-time `*_findings.jsonl` streams, and `flush()`/`close()` `.json` summary snapshots under `.local/reports/`).
  - Added `--analyzer`, `--report-dir` (default `.local/reports/`), and `--no-otel` (replay) to `scripts/session.py` and `scripts/lib/ingress_runners.py` using `AnalyzerSinkAdapter` and `create_composite_sink(...)` (PR #81).
  - Added unit and CLI smoke tests in `tests/unit/test_analyzers_registry.py` and `tests/unit/test_session_cli_smoke.py` (`68 passed`).
  - Added `analyzers` to `.importlinter` and updated CI / `GEMINI.md` to run `.venv/bin/mypy src/ scripts/ tests/`.

### Changed
- Bumped `ed-harness` dependency to `v0.6.0` (`ADR 0012`, `SDD-002`) (PR #81).

## [0.8.0] - 2026-12-29

### Added
- Codified workbench directory boundaries (`src/`, `scripts/`, `prototypes/`, `incubator/`) in [RFC 0027](architecture/rfcs/0027_workbench_directory_boundaries_and_enforcement.md) and [ADR 0046](architecture/adr/0046_workbench_directory_boundaries_and_enforcement.md) (PR #79).
- Added `.pre-commit-config.yaml`, `.github/workflows/ci.yml`, `tests/architecture/test_workbench_boundaries.py`, and offline CLI subprocess smoke tests in `tests/unit/test_session_cli_smoke.py` (PR #79, PR #80).
- Consolidated `incubators/` into `incubator/` and tracked `src/.gitkeep` for fresh CI checkouts (PR #79).
- Semantic `--view sink` tags (`[RAW]`, `[MODEL]`, `[STATE]`, `[RULE]`, `[METRIC]`, `[ERR]`), `raw_telemetry` payload unwrapping, `observability_metric` formatting, `--view harness` sidecar logging (`.local/logs/harness_events.jsonl`), and `--view metrics` Grafana Prometheus polling ([ADR 0045](architecture/adr/0045_semantic_sink_tags_and_harness_tail_views.md), PR #72, PR #73).
- Canonical `--view sink` (default, with `--category` and `--source` filters) and `--view otel` tail views, plus Diátaxis documentation updates ([ADR 0044](architecture/adr/0044_canonical_sink_and_otel_tail_views.md), PR #70, PR #71).
- Pre-stream connection status banners and verbose DTO / raw-vs-hydrated audit in `session.py tail` ([ADR 0042](architecture/adr/0042_tail_connection_status_and_verbose_fields.md), [ADR 0043](architecture/adr/0043_tail_raw_events_and_hydration_audit.md), PR #68, PR #69).

### Changed
- Defaulted `scripts/session.py live` and `session.yaml` to `--ingress all` (`telemetry,events,state,rules,monitor`) (PR #66).
- Deprecated `--view events|models|state` in favor of `--view sink --category <...>` (PR #70).

### Fixed
- Fixed `state` (`create_state_client()` + `ed_event_client` `apply()`), `rules` (`EdRulesIngressAdapter()`), and `monitor` (`MonitorBusIngressAdapter()`) wiring in `scripts/lib/ingress_runners.py` and `scripts/lib/tailers.py` (PR #67).
- Fixed `--view metrics` to query Prometheus via Grafana's datasource proxy (`http://localhost:3000/api/datasources/proxy/uid/prometheus`) using `ed_harness_capture_latency_ms_milliseconds_sum` (PR #73).
- Isolated `pytest` from `.local/logs/harness_events.jsonl` via `harness_log_path` in `run_multi_ingress()` and `tests/unit/test_ingress_runners.py` (PR #74).

## [0.7.0] - 2026-12-28

### Added
- Multi-ingress live session runner (`scripts/lib/ingress_runners.py`), `session.yaml` `ingress:` block, and `session.py live --ingress` / `replay --ingress` support for `telemetry`, `events`, `state`, `rules`, and `monitor` ([ADR 0041](architecture/adr/0041_multi_ingress_live_session_and_grafana_dashboards.md), [SDD-017](architecture/designs/SDD-017_multi_ingress_live_session_and_grafana_dashboards.md)).
- Provisioned Grafana **`ED Harness`** folder (`observability/grafana/ed-harness.yaml`) with `$source`-filtered `ed_harness_overview.json`, `ed_harness_telemetry_models.json`, and `ed_harness_rules_monitor.json`.
- Unit tests in `tests/unit/test_ingress_runners.py` (`47 passed` offline).

### Changed
- Bumped `ed-harness` dependency to `v0.4.0` (continuous SSE `capture` + OTLP capture throughput, error, and latency metrics).
- Wired all Grafana panels to real `Prometheus` (`uid: "prometheus"`), added plain-language panel descriptions, updated PromQL windows (`ed_harness_capture_latency_ms_milliseconds_bucket`, `or vector(0)` on `Capture Errors`), and updated `session.py status` `pgrep` detection.

## [0.6.0] - 2026-12-27

### Added
- Read-only `scripts/session.py status` subcommand (`--json`, `--plain`, `--quiet`, `--no-color`, `help status`) reporting `ed-harness` process liveness, `ed-telemetry` `/api/v1/health`, `ed-harness-otel-lgtm` container state, and latest `.local/captures/session_*.jsonl` ([ADR 0040](architecture/adr/0040_session_status_command.md)).
- Updated Diátaxis docs [`docs/how-to/run_workbench_sessions.md`](docs/how-to/run_workbench_sessions.md) and [`docs/reference/session_cli_and_config.md`](docs/reference/session_cli_and_config.md), plus unit tests in `tests/unit/test_session_launcher.py`.

## [0.5.0] - 2026-12-27

### Added
- Shared CLI UI library (`scripts/lib/ui/`) with `WORKBENCH_THEME`, ASCII-only status tokens, `NO_COLOR`/`TERM=dumb`/`--no-color` `Console` factory, zero-dependency `logfmt` formatter, and borderless Rich components ([RFC 0022](architecture/rfcs/0022_cli_ui_standardization_and_tailer_library.md), [ADR 0039](architecture/adr/0039_cli_ui_standardization_session_tail_and_clig_compliance.md), [SDD-016](architecture/designs/SDD-016_cli_ui_standardization_session_tail_and_clig_compliance.md)).
- Shared observer/tailer library (`scripts/lib/tailers.py`) and `scripts/session.py tail` subcommand (`--view events|state|models|sink|otel`, `--limit`, `--json`, `--plain`) ([RFC 0023](architecture/rfcs/0023_session_tail_unification_and_observer_architecture.md)).
- Unit tests in `tests/unit/test_cli_ui.py` and `tests/unit/test_tailers.py`, plus `clig.dev` help/error tests in `tests/unit/test_session_launcher.py`.

### Changed
- Upgraded `scripts/session.py` for `clig.dev` `#help`, `#output`, and `#errors` compliance: `RawDescriptionHelpFormatter` epilogs, concise no-argument help (`exit 0`), `help [topic]` routing, global `--json`/`--plain`/`-q`/`-v`/`--no-color`, `-ing` → `-ed` state transitions, and `.local/logs/session_error_*.log` traceback capture ([RFC 0024](architecture/rfcs/0024_session_cli_help_and_clig_compliance.md), [RFC 0025](architecture/rfcs/0025_session_cli_output_and_error_handling.md)).

## [0.4.0] - 2026-12-27

### Added
- Implemented `scripts/session.py` control-plane launcher (`live`, `replay`, `export`, `down`) with `<2s` `ed-telemetry` & port `3000`/`4317` preflight checks, `SessionStatus` + `SessionPresenter` (local & LAN Grafana URLs), and `tests/unit/test_session_launcher.py` ([RFC 0021](architecture/rfcs/0021_workbench_session_launcher_and_regime_orchestration.md), [ADR 0038](architecture/adr/0038_workbench_session_launcher_and_regime_orchestration.md), [SDD-015](architecture/designs/SDD-015_workbench_session_launcher_and_regime_orchestration.md)).
- Added `session.yaml` (default `michael-desktop:8080`, JSONL + SQLite + OTLP enabled) and `bundles.yaml` (declarative Stage 2 export profiles) with `pyyaml>=6.0`.
- Added Diátaxis documentation [`docs/how-to/run_workbench_sessions.md`](docs/how-to/run_workbench_sessions.md) and [`docs/reference/session_cli_and_config.md`](docs/reference/session_cli_and_config.md), and updated [`docs/how-to/collect_and_view_telemetry_in_grafana.md`](docs/how-to/collect_and_view_telemetry_in_grafana.md).

## [0.3.1] - 2026-12-27

### Removed
- Deprecated and removed `prototypes/ui_workbench/` and dependent `preview_*` tests ahead of the standalone `ed-ui` refactor ([ADR 0037](architecture/adr/0037_deprecate_ui_workbench_prototypes.md)).

## [0.3.0] - 2026-12-27

### Added
- Adopted `ed-harness` (`v0.3.0`) and `duckdb>=1.1.0` in `pyproject.toml`, replacing legacy `ed-smoke-harness`.
- Implemented Grafana `otel-lgtm` observability stack (`observability/docker-compose.yml`, `observability/otel-collector.yaml`, `observability/grafana/dashboards/ed_harness_overview.json`) with offline config validation (`tests/unit/test_observability_config.py`).
- Implemented read-only dashboards (`dashboards/live_cockpit.py` consuming `IngressPort`, `dashboards/replay_explorer.py` using DuckDB) and `ed-harness` `pytest11` replay tests (`tests/replay/test_dashboards_replay.py`).
- Added architectural boundary gates (`.importlinter`, `tests/architecture/test_workbench_invariants.py`) enforcing `INV-WB-SEG-01`, `INV-WB-INC-01`, `INV-WB-PROTO-01`, and `INV-WB-NO-LEGACY-01`.
- Authored [ADR 0036](architecture/adr/0036_workbench_directory_topology_and_legacy_cleanup.md), [RFC 0019](architecture/rfcs/0019_ed_integration_smoke_workbench_and_ed_harness_adoption.md), and [RFC 0020](architecture/rfcs/0020_legacy_worker_decomposition_plan.md).

### Changed
- Consolidated prototypes (`exobio_scout`, `frontier_scout`, `bayesian_pipeline`, `ui_workbench/`) under `prototypes/`, analytics scripts under `scripts/analytics/`, and refactored `exobio_scout.bayesian_regimes` to consume `ed_harness.IngressPort` (`--live` / `--replay`).
- Updated `.gitignore` to exclude `logs/`, `observability/volumes/`, `observability/grafana/data/`, `*.duckdb`, `*.duckdb.wal`, and `.scratch/`.

### Removed
- Removed deprecated `src/ed_smoke_harness/`, `smoke_registry.toml`, `ed-smoke-session` entrypoint, `apps/`, legacy `logs/*.jsonl`, legacy worker docs, and 13 superseded `ed_smoke_harness` test files.

### Previous Additions (Pre-0.3.0 Workbench)
- Implemented `exobio_scout` Spansh streaming aggregator (`spansh_streamer.py`) and pluggable frequency analytics harness (`analytics/`) with 8 calculators (`star_bio_prior`, `star_to_planet`, `planet_bio_genus`, `planet_atmosphere_corr`, `atmosphere_bio_genus`, `star_body_corr`, `body_hierarchy_bio`, `body_count_threshold`) outputting per-calculator Markdown, JSON, and normalized `ed-models` Python priors (`priors/*.py`).
- Implemented Spansh-to-`ed-models` normalization collection, scored evaluation, HiTL review pipeline ([RFC 0007](architecture/rfcs/0007_spansh_ed_models_normalization_and_hitl_pipeline.md), `architecture/research/exobio/normalization_hitl_review.md`), `PropertyNormalizerPort`, and `SpanshNormalizer` ([ADR 0029](architecture/adr/0029_universal_external_catalog_normalizer_architecture.md), [ADR 0030](architecture/adr/0030_spansh_to_ed_models_normalization_specification.md)).
- Implemented standalone `bayesian_pipeline` prototype package (`scripts/prototypes/bayesian_pipeline/`, [ADR 0031](architecture/adr/0031_event_driven_sequential_bayesian_pipeline_architecture.md)) providing a Two-Plane Hexagonal `Builder` (`RegimeRegistry`, `BindingRegistry`, `compile_pipeline`) and `Runtime` (`PipelineEngine`, `SequentialBayesianReducer`, `BeliefState`).
- Added `exobio_scout.bayesian_regimes` (`exobio_bayesian_watch`) wiring 5 exobiology discovery regimes (`pre_jump`, `arrived`, `honked`, `fss_body`, `bio_confirmed`) to `bayesian_pipeline` and `ed-event-client` with live borderless Rich progression and event/prior display.
- Implemented `ed-smoke-session` declarative test session harness (`src/ed_smoke_harness/`, [RFC 0003](architecture/rfcs/0003_declarative_test_session_runner_and_telemetry_diagnostics.md), [ADR 0022](architecture/adr/0022_declarative_test_session_harness_and_diagnostics_store.md), [SDD-007](architecture/designs/SDD-007_declarative_test_session_harness_and_diagnostics_store.md)) with read-only HTTP preflight verification, `smoke_registry.toml` worker registry, `ForegroundSupervisor` process lifecycle management, stdlib-only `DiagnosticsStore` (`.local/db/diagnostics.db`), and 3-layer AST/schema/runtime worker compliance tests (`tests/test_worker_compliance.py`).
- Implemented structured `WorkerReporter` Logfmt facade ([ADR 0023](architecture/adr/0023_worker_reporter_structured_output_protocol.md)) with Diataxis worker guides (`docs/how-to/build_a_smoke_worker.md`, `docs/reference/worker_reporter_protocol.md`) and `TestWorker` reference implementation.
- Implemented `raw_corpus_harvester` worker and `CorpusStore` (`.local/db/corpus_cache.db`, [ADR 0024](architecture/adr/0024_raw_corpus_harvester_worker.md)) capturing raw `/api/v1/events/query` telemetry with `source_endpoint` and canonical `{telemetry_version}` provenance.
- Implemented `event_client_harvester` worker and `DiagnosticsStore` schema v2 `hydrated_observations` table ([ADR 0025](architecture/adr/0025_event_client_harvester_and_reconciliation_store.md)) streaming live events via `ed-event-client` for raw-vs-hydrated reconciliation.
- Added borderless Rich console styling (`src/ed_smoke_harness/console.py`, `tests/test_console.py`) with padded `Rule` dividers and live Logfmt highlighting in `ed-smoke-session` while keeping `.local/logs/*.log` plain uncolored text.
- Updated `scripts/tail_events.py` to support `ed-event-client` control-plane event subscriptions (`StreamConnectedEvent`, `TelemetryAuditEvent`, `FileDeltaEvent`).
- Implemented decoupled presentation DTOs under `dto/navigation.py` (`NavigationRouteDto`, `RouteWaypointDto`, `FsdTargetDto`) isolating widget rendering from raw telemetry payloads.
- Implemented `RouteTrackingUseCase` (`use_cases/route_tracking.py`) mapping reactive `RouteProgressUpdated` events and public navigation state into clean presentation DTOs.
- Implemented discrete UI molecules:
  - `render_fsd_target_table()` in `widgets/fsd_target.py` for Rich CLI target lock tables.
  - `NavigationRouteCard` in `widgets/nav_route.py` as a discrete, self-contained Textual component consuming only `NavigationRouteDto`.
- Built unified component Workbench harness (`workbench/registry.py`, `scripts/run_workbench.py`) allowing instant inspection and live streaming of slotted components (`list`, `show <name> [--live]`) without creating one-off preview scripts.
- Added comprehensive unit tests for workbench registration and CLI execution in `tests/test_workbench.py`.
- Created showcase utility [`scripts/preview_ui_elements.py`](scripts/preview_ui_elements.py) displaying all `ed-ui-cli` UI components with mock/filler data across interactive full-screen TUI mode (Textual `TelemetryConsoleApp`) and static console renderables (`--rich`).
- Authored [ADR 0021](architecture/adr/0021_repository_taxonomy_incubator_and_apps_topology.md) establishing repository taxonomy across single-file utilities (`scripts/`), candidate library subpackages (`incubator/`), and runnable prototype applications (`apps/`).
- Scaffolded [`incubator/README.md`](incubator/README.md) defining subpackage `src-layout`, testing requirements, and promotion/extraction quality gates.
- Scaffolded [`apps/README.md`](apps/README.md) defining prototype application structure, runbook expectations, and composition root governance.
- Authored [ADR 0020](architecture/adr/0020_ed_ui_monorepo_architecture.md) defining the `ed-ui` monorepo architecture and component-driven multi-package distribution spanning `ed-ui-core` (hexagonal display models), `ed-ui-tk` (Tkinter/EDMC), `ed-ui-cli` (Rich/Textual), and `ed-ui-vue` (Vue 3 / TypeScript).
- Authored [ADR 0019](architecture/adr/0019_ed_sdk_meta_tooling_architecture.md) defining the meta-tooling vs. runtime facade architecture for `ed-sdk`, establishing scaffolding, diagnostics (`doctor`), AI agent MCP server, offline telemetry mocks, and clean separation from `ed-fleet-client`.
- Authored [ADR 0018](architecture/adr/0018_developer_diagnostics_and_connection_verification.md) defining developer diagnostics, connection configuration, and streaming probe verification for `ed-fleet-client`.
- Enhanced [`scripts/diagnose_telemetry.py`](scripts/diagnose_telemetry.py) with:
  - Explicit `TelemetryConnectionConfig` configuration binding `--target` (host/port) and `--api-key` into `create_client(config=config)`.
  - Live SSE streaming smoke probe (`--stream-probe`, `--probe-duration`) verifying active event ingestion and state reduction sequence progression.
  - Corrected `client.get_snapshot(name, endpoint)` argument ordering.
  - Machine-readable `--json` output format for CI and developer automation.
  - Actionable remediation advice on check failures.
- Authored EDMC Tkinter UI research ([`architecture/research/edmc_ui_architecture.md`](architecture/research/edmc_ui_architecture.md)) and component library specification ([`architecture/research/tkinter_component_library.md`](architecture/research/tkinter_component_library.md)).
- Authored [ADR 0015](architecture/adr/0015_hexagonal_gui_core_and_component_library_architecture.md) and [SDD-004](architecture/designs/SDD-004_hexagonal_gui_core_and_legacy_edmc_components.md) defining a Hexagonal (Ports & Adapters) GUI core.
- Created workspace subpackage `src/ed_gui_core` (`ed-gui-core`) with `domain`, `ports`, and `adapters/tkinter/legacy_edmc` (`shell`, `theme`, `telemetry`, `settings`, `bridge`).
- Created presentation-only EDMC GUI preview script [`scripts/preview_edmc_gui.py`](scripts/preview_edmc_gui.py) using `ed_gui_core`.
- Authored [ADR 0013](architecture/adr/0013_reactive_domain_services_and_stream_derivers.md) detailing reactive domain services and stream derivers across Pattern 1 (State-Guarded Pull) and Pattern 2 (Reactive Stream Pipe).
- Created workspace subpackage `src/ed_services` (`ed-services`) providing abstract `TelemetryService` contract and specialized domain services:
  - `NavigationService`: Surface great-circle bearing, distance, heading deflection, target locking, and hyperspace route progress.
  - `OrbitalMechanicsService`: Keplerian equation solver and 3D orbital propagation ($x, y, z$ in light-seconds) for scanned celestial bodies.
  - `FlightPerformanceService`: Real-time vessel mass computation, mass-scaled jump reach, and fuel consumption burn rate.
  - `CombatAnalyticsService`: Real-time DPS dealt/received, Time-To-Kill estimation, and SYS capacitor pip shield damage resistance modeling.
  - `AstrophysicsService`: Stellar luminosity via Stefan-Boltzmann law and liquid-water habitable zone boundary evaluations.
- Mounted domain services onto `EliteDangerousClient` facade (`client.nav`, `client.orbital`, `client.performance`, `client.combat`, `client.astrophysics`).
- Created live terminal dashboard script [`scripts/live_ship_dashboard.py`](scripts/live_ship_dashboard.py) powered by `ed_cli_core` and `ed_fleet_client` featuring cockpit annunciator grid, power distribution meters, and real-time surface navigation vectors.
- [Conversation UUID: `350dc601-cf64-423f-b4bf-696d0d5a3070`]
- Authored [ADR 0006](architecture/adr/0006_workspace_driven_monorepo_architecture.md) recording repository migration to a UV workspace-driven monorepo architecture and fleet upstream decoupling.
- Created reusable workspace subpackage `src/ed_telemetry_client` (`ed-telemetry-client`) for connecting to `ed-telemetry` REST endpoints via `ed-transport`.
- Implemented `TelemetryHttpClient` with configurable connection settings (defaults: host `192.168.1.214`, port `8080`, target path `/api/v1/state`), API key authentication injection (`X-API-Key` and `Authorization: Bearer`), and ETag caching headers.
- Implemented `MetadataHydrationMiddleware` capturing and hydrating endpoint headers (`X-Telemetry-Plane`, `X-Telemetry-Source`, `ETag`, `Content-Type`) and roundtrip latency into `EndpointMetadata`.
- Defined `TelemetryResponseDTO[T]` unifying hydrated domain metadata and deserialized payload bodies.
- Added pytest unit test suite under `src/ed_telemetry_client/tests/test_client.py` validating client defaults, metadata parsing, convenience endpoints, and error handling.

### Changed
- Upgraded `ed-ui` fleet packages (`ed-ui-core`, `ed-ui-tk`, `ed-ui-cli`) to upstream release [`v0.3.0`](https://github.com/mnaatjes/ed-ui/releases/tag/v0.3.0) adding theme tokens and retro hardware instrumentation components.
- Upgraded `ed-fleet-client` to [`v0.1.2`](https://github.com/mnaatjes/ed-fleet-client/releases/tag/v0.1.2) fixing SSE envelope hydration (`"payload"` key support), enabling domain event dispatching on stream ingestion, adding initial state sync on connect, and adding historical frame filtering.
- Updated Elite Dangerous fleet dependencies to latest upstream versions:
  - `ed-schema`: `v1.1.0`
  - `ed-transport`: `main` (rev `f0b0476`)
  - `ed-models`: `v0.2.1`
  - `ed-resolver`: `v0.2.0`
  - `ed-telemetry`: `v0.10.0`
- Configured Ruff and MyPy rules across the monorepo for Python 3.13.

### Removed
- Removed 7 superseded prototype submodules from `src/` (`ed_dispatcher`, `ed_fleet_client`, `ed_hydrator`, `ed_reducer`, `ed_services`, `ed_stream_monitor`, `ed_telemetry_client`) while preserving `src/ed_cli_core`.
- Removed deprecated local `schemas/` directory; schemas are now canonically imported directly from upstream `ed-schema`.
- Removed legacy `generated_dtos/` directory across Spansh, EDDN, EDSM, Inara, EDMC CAPI, and EDAstro.
- Purged obsolete legacy scripts, tests, and documentation.
- Cleared local database and mismatch logs in `data/`.

