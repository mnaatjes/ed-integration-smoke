---
title: "SDD-015: Workbench Session Launcher and Regime Orchestration"
tags: ["sdd", "ed-integration-smoke", "ed-harness", "cli", "orchestration", "observability"]
created_at: "2026-12-27"
last_updated_at: "2026-12-27"
status: "proposed"
---

# SDD-015: Workbench Session Launcher and Regime Orchestration

* **Status:** Proposed
* **Date:** 2026-12-27
* **Implements:** `architecture/adr/0038_workbench_session_launcher_and_regime_orchestration.md`
* **References:**
  * `architecture/rfcs/0021_workbench_session_launcher_and_regime_orchestration.md`
  * `architecture/rfcs/0022_cli_ui_standardization_and_tailer_library.md`
  * `architecture/adr/0036_workbench_directory_topology_and_legacy_cleanup.md`

---

## 1. Purpose & Scope

This Software Design Document specifies the concrete module design, YAML configuration schemas, subprocess lifecycle, presenter boundary, Diátaxis documentation, and unit test strategy for `scripts/session.py` in `ed-integration-smoke`.

**Zero `ed-harness` Changes:** All components specified here reside in `ed-integration-smoke` and consume `ed-harness` (`v0.3.0`) as an external dependency.

---

## 2. File & Configuration Topology

```text
ed-integration-smoke/
├── pyproject.toml                         # Add pyyaml>=6.0
├── .gitignore                             # Add session.local.yaml
├── session.yaml                           # Default session connection & sink config
├── bundles.yaml                           # Declarative Stage 2 export profiles
├── scripts/
│   └── session.py                         # Control-plane CLI (live, replay, export, down)
├── docs/
│   ├── how-to/
│   │   ├── run_workbench_sessions.md      # Session CLI + YAML config guide
│   │   └── collect_and_view_telemetry_in_grafana.md  # Updated Section 3
│   └── reference/
│       └── session_cli_and_config.md      # CLI flags, schemas, calculators, precedence
└── tests/
    └── unit/
        └── test_session_launcher.py       # Mocked preflight, config, CLI, and subprocess tests
```

---

## 3. Configuration Schemas & Precedence

### 3.1 `session.yaml` Schema

```yaml
telemetry:
  url: "http://michael-desktop:8080"
  api_key: null
otel:
  enabled: true
  endpoint: "http://localhost:4317"
  compose_file: "observability/docker-compose.yml"
  grafana_port: 3000
capture:
  out_dir: ".local/captures"
  jsonl: true
  sqlite: true
```

**Resolution Precedence (highest wins):**
1. CLI flags (`--url`, `--api-key`, `--no-otel`, `--no-sqlite`, `--out`, `--sqlite-path`)
2. Environment variables (`ED_TELEMETRY_URL`, `ED_TELEMETRY_API_KEY`)
3. YAML file (`--config <path>` -> `session.local.yaml` -> `session.yaml`)
4. Built-in defaults (`http://localhost:8080`, `.local/captures/`, `http://localhost:4317`, `jsonl: true`, `sqlite: true`)

### 3.2 `bundles.yaml` Schema

```yaml
profiles:
  default:
    source_dir: ".local/captures"
    calculators: "all"
    categories: []
    compress: false
  exobio_audit:
    source_dir: ".local/captures"
    calculators:
      - CoOccurrenceCalculator
      - FrequencyCalculator
      - HydrationCoverageCalculator
    categories:
      - raw_telemetry
      - hydrated_model
    compress: false
```

**Calculator Resolution (`ed_harness.core.calculators`):**
* `"all"` -> all 8 calculators (`builtin` + `extended`)
* `"builtin"` -> `[CoOccurrenceCalculator(), FrequencyCalculator()]`
* `"extended"` -> all 6 extended calculators (`HydrationCoverageCalculator`, `PayloadSizeAndDedupCalculator`, `PropertyInventoryCalculator`, `RuleOutcomeSummaryCalculator`, `SessionProgressionCalculator`, `StatusFlagCoOccurrenceCalculator`)
* List / comma-separated names -> instantiated by exact class name; unknown names fail fast with a clear `ValueError`.

---

## 4. Control-Plane Components (`scripts/session.py`)

### 4.1 Preflight Checks

1. **`check_telemetry_health(url: str, api_key: str | None, timeout: float = 2.0)`:**
   * Issues `GET <url>/api/v1/health` (with optional `Authorization: Bearer <api_key>` / `X-API-Key` header if configured).
   * Raises `RuntimeError` with actionable remediation if unreachable or non-2xx.
2. **`ensure_otel_stack(compose_file: Path)`:**
   * Runs `docker compose -f <compose_file> up -d` when OTLP is enabled, ensuring Grafana (`:3000`) and OTLP (`:4317`) are up.
3. **`check_replay_file(file_path: Path)`:**
   * Verifies `.jsonl` / `.jsonl.gz` exists and is a regular non-empty file.

### 4.2 Subprocess Orchestration

* **`live`:** Spawns `sys.executable -m ed_harness.bootstrap.cli capture` (or `.venv/bin/ed-harness capture`) with `--url`, optional `--api-key`, `--out <session.jsonl>`, optional `--sqlite <session.db>`, and optional `--otlp <endpoint>`.
* **`replay`:** Spawns `ed-harness replay --file <file>` with optional `--otlp`, `--out`, `--sqlite`, `--max-events`.
* **`export`:** Resolves `bundles.yaml` profile + CLI overrides and calls `ed_harness.export_corpus_bundle(source_dir, output_dir, compress=..., calculators=...)` in-process (filtering by `categories` when specified).
* **`down`:** Runs `docker compose -f observability/docker-compose.yml down`.
* **Signal Handling:** Traps `SIGINT` and `SIGTERM`, terminates the active `ed-harness` child process gracefully (`terminate()` then `wait(timeout=5)`), and exits cleanly.

### 4.3 Minimal Presentation Layer (`SessionStatus` + `SessionPresenter`)

```python
@dataclass(frozen=True)
class SessionStatus:
    mode: str
    pid: int | None
    uptime_s: float
    telemetry_url: str
    jsonl_path: Path | None
    sqlite_path: Path | None
    otel_enabled: bool
    grafana_url: str
    bytes_written: int = 0
```

`SessionPresenter` renders `SessionStatus` using borderless `rich.table.Table` (`box=None`) and `rich.console.Console`. Orchestration functions never emit Rich markup directly, allowing `SessionPresenter` to swap to `scripts/lib/ui/` (**RFC 0022**) later with zero logic changes.

---

## 5. Verification Plan

1. **Unit Tests (`tests/unit/test_session_launcher.py`):**
   * Verify `session.yaml` + `session.local.yaml` + env + CLI precedence.
   * Verify `bundles.yaml` profile loading, calculator name resolution, and invalid calculator error handling.
   * Verify `ed-harness capture` / `replay` command-line construction (confirming JSONL + SQLite + OTLP all enabled by default in `live`, and `--no-sqlite` / `--no-otel` opt-outs).
   * Verify mocked `check_telemetry_health` success/failure and `SessionPresenter` rendering.
2. **Full Workbench Verification:**
   * `.venv/bin/ruff check .`
   * `.venv/bin/mypy dashboards/ scripts/ tests/architecture/ tests/replay/ tests/unit/`
   * `.venv/bin/lint-imports`
   * `.venv/bin/pytest -m "not smoke"`
