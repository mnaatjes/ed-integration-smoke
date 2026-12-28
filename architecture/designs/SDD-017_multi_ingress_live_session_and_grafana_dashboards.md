---
title: "SDD-017: Multi-Ingress Live Session Composition and Grafana Dashboards"
tags: ["sdd", "ed-integration-smoke", "session", "ingress", "grafana", "otel"]
created_at: "2026-12-28"
last_updated_at: "2026-12-28"
status: "draft"
---

# SDD-017: Multi-Ingress Live Session Composition and Grafana Dashboards

* **Status:** Draft
* **Date:** 2026-12-28
* **Author:** `@mnaatjes`
* **Implements:** `architecture/adr/0041_multi_ingress_live_session_and_grafana_dashboards.md`
* **Related:**
  * `architecture/designs/SDD-015_workbench_session_launcher_and_regime_orchestration.md`
  * `architecture/designs/SDD-016_cli_ui_standardization_session_tail_and_clig_compliance.md`

---

## 1. Scope & Architecture

This SDD specifies the exact configuration schema, Python runner composition, CLI flags, OTLP metric attributes, and Grafana provisioning layout to support all five live `ed-harness` driving ingress adapters in `scripts/session.py live`:

| Ingress Key | `ed-harness` Adapter | Envelope Category | Upstream Source |
| :--- | :--- | :--- | :--- |
| `telemetry` | `EdTelemetryHttpIngressAdapter` | `raw_telemetry` | `ed-telemetry` `/api/v1/stream` |
| `events` | `EdEventClientIngressAdapter` | `hydrated_model` | `ed-event-client` SSE stream |
| `state` | `EdStateClientIngressAdapter` | `state_projection` | `ed-state-client` projections |
| `rules` | `EdRulesIngressAdapter` | `rule_decision` | `ed-rules` evaluation stream |
| `monitor` | `MonitorBusIngressAdapter` | `observability_metric` | `ed-monitor` / `ed-probes` bus |

---

## 2. `session.yaml` Configuration Schema

Extend `session.yaml` with an optional `ingress:` block (defaulting to `telemetry: true` and all others `false` for backward compatibility):

```yaml
ingress:
  telemetry: true
  events: false
  state: false
  rules: false
  monitor: false
```

`SessionConfig` in `scripts/session.py` adds `enabled_ingresses: tuple[str, ...]` resolved from `session.yaml` and overridden by `--ingress <comma-list|all>`.

---

## 3. Runner Composition (`scripts/lib/ingress_runners.py`)

Create `scripts/lib/ingress_runners.py` (launched as a subprocess by `scripts/session.py live` when >1 ingress is enabled, or always):

1. **Shared Sinks:** Instantiates one `JsonlSinkAdapter(jsonl_path)` (if enabled), one `SqliteSinkAdapter(sqlite_path)` (if enabled), and one `OtlpSinkAdapter(otlp_endpoint)` (if `--otel` enabled), wrapped in `CompositeSinkAdapter`.
2. **Concurrent Async Tasks:** Runs one `asyncio.Task` per enabled ingress adapter inside a single `asyncio.TaskGroup` (or `asyncio.gather(..., return_exceptions=True)` so an inactive optional ingress logs `[WARN]` without aborting `telemetry`).
3. **Graceful Shutdown:** On `SIGINT`/`SIGTERM`, cancels active ingress tasks, flushes and closes `CompositeSinkAdapter`, and exits `0`.

---

## 4. `scripts/session.py` CLI & `status` Integration

* **`live` flag:** Add `--ingress` (`all` or comma-separated subset of `telemetry,events,state,rules,monitor`).
* **`replay` flag & routing:** Add optional `--ingress` filter (filtering `JsonlReplayIngressAdapter` records by `source` / `category`) and route `observability_metric` envelopes to `OtlpSinkAdapter` when `--otel` is enabled (no live network adapters are opened during `replay`).
* **`export`:** Unchanged—`CorpusBundleExporter` already aggregates all categories in `.local/captures/`.
* **`SessionStatus` / `SessionPresenter`:** Display active `Ingresses` row (e.g., `telemetry, events, state`) in `kv_table()`.
* **`status` subcommand:** Update `pgrep` pattern to match both `ed_harness.bootstrap.cli` and `scripts.lib.ingress_runners`.

---

## 5. Grafana Dashboard & Provisioning Procedure

### 5.1 Directory & Provider Layout

Update `observability/grafana/ed-harness.yaml` so dashboards load into the **`ED Harness`** folder:

```yaml
apiVersion: 1

providers:
  - name: "ed-harness"
    orgId: 1
    folder: "ED Harness"
    type: file
    disableDeletion: false
    editable: true
    options:
      path: /otel-lgtm/grafana/conf/provisioning/dashboards/ed-harness
```

Add three provisioned JSON dashboards under `observability/grafana/dashboards/`:

1. `ed_harness_overview.json` (**`ED Harness Capture Overview`**):
   * Adds `$source` template variable (`label_values(ed_harness_capture_envelopes_total, source)` with `All` enabled).
   * Queries filter by `source=~"$source"` for total envelopes, `Capture Errors` (`or vector(0)`), and p95 latency.
2. `ed_harness_telemetry_models.json` (**`ED Harness — Telemetry & Models`**):
   * Panels for `raw_telemetry` vs. `hydrated_model` vs. `state_projection` counts by `topic` and `source`.
3. `ed_harness_rules_monitor.json` (**`ED Harness — Rules & Monitor`**):
   * Panels for `rule_decision` counts by `topic` (`ed-rules`) and `ed-monitor` / `ed-probes` `MetricRecordDTO` gauges (`ed_harness_*` / probe lag).

### 5.2 Operator Procedure to Configure & View

1. Enable desired ingresses in `session.yaml` (or pass `--ingress all`).
2. Start live capture: `.venv/bin/python scripts/session.py live`.
3. Open Grafana (`http://<host>:3000`) → **Dashboards** → **`ED Harness`** folder.
4. Use the **`Source`** dropdown at the top of `ED Harness Capture Overview` to inspect all adapters together or isolate a single ingress, or open the domain-specific dashboards.

---

## 6. Verification Plan

1. **Unit tests (`tests/unit/test_ingress_runners.py` & `tests/unit/test_session_launcher.py`):**
   * `--ingress` parsing (`all`, comma-list, invalid name error).
   * Fault-isolated task execution when one mock ingress raises.
2. **Dashboard JSON validation:** `.venv/bin/python -m json.tool` on all 3 files under `observability/grafana/dashboards/`.
3. **Quality gates:** `.venv/bin/ruff check .`, `.venv/bin/mypy dashboards/ scripts/ tests/`, `.venv/bin/lint-imports`, `.venv/bin/pytest -m "not smoke"`.
