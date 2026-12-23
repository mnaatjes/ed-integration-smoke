---
title: "SDD-013: Integrating ed-rules, ed-monitor, and ed-probes into ed-integration-smoke"
status: "draft"
authors: ["@mnaatjes"]
reviewers: ["Systems Engineering Team"]
created_at: "2026-12-23"
last_updated_at: "2026-12-23"
related_adrs: ["architecture/adr/0033_ed_monitor_ed_probes_ed_rules_architecture.md"]
related_rfcs: ["architecture/rfcs/0013_ed_monitor_ed_probes_ed_rules_architecture.md"]
---

# SDD-013: Integrating `ed-rules`, `ed-monitor`, and `ed-probes` into `ed-integration-smoke`

## 1. Executive Summary & Goal

This plan wires the newly released observability and rule-engine packages (`ed-monitor`, `ed-probes`, `ed-rules`) into `ed-integration-smoke` to:

1. Add `ed-monitor`, `ed-probes`, and `ed-rules` as pinned dependencies in `ed-integration-smoke/pyproject.toml`.
2. Wire `MonitorBus` + `ConsoleSink` (and optional `JsonlSink`) with `ed-probes` boundary wrappers (`time_call`, `time_stream`) and `LoopLagProbe`/`ResourceProbe` to display live scalar metrics during smoke runs.
3. Run `ed-rules`'s `tools/scan_package.py` against `ed-connector` and `ed-state-client` so the generated `rules_scan.md` and `mapping.json` can be reviewed before deciding on target `RuleTable`s.

## 2. Structural & Dynamic Models

### 2.1 Structural Model

```mermaid
flowchart LR
    PY["ed-integration-smoke/pyproject.toml"] --> MON["ed-monitor"]
    PY --> PROBES["ed-probes"]
    PY --> RULES["ed-rules"]

    SMOKE["ed-integration-smoke Harness"] -->|"time_call / time_stream"| PROBES
    PROBES -->|"emit(MetricRecord)"| BUS["MonitorBus"]
    BUS --> CON["ConsoleSink (Live Display)"]
    BUS --> JSONL["JsonlSink (.local/metrics.jsonl)"]
```

### 2.2 Dynamic Flow (Live Display & Rule Scan)

```mermaid
sequenceDiagram
    participant Dev as Operator
    participant Smoke as ed-integration-smoke
    participant Probes as ed-probes
    participant Mon as ed-monitor (MonitorBus + ConsoleSink)
    participant Scan as ed-rules/tools/scan_package.py

    Dev->>Smoke: Run live smoke session with monitor enabled
    Smoke->>Probes: Wrap SSE stream & state_client.apply()
    Probes->>Mon: emit(MetricRecord)
    Mon-->>Dev: Live ConsoleSink lines ([timing], [gauge], [decision])
    Dev->>Scan: --target ed-connector / ed-state-client
    Scan-->>Dev: .local/scans/<pkg>/<ref>/rules_scan.md + mapping.json
```

## 3. Implementation Plan

### Step 1: Add `ed-monitor`, `ed-probes`, and `ed-rules` to `ed-integration-smoke`
* Update `ed-integration-smoke/pyproject.toml` (`dependencies` + `[tool.uv.sources]` pinned to `v0.1.0` / `main` tags).
* Run `uv sync` (or `uv lock && uv sync`) to install all three packages into `.venv/`.

### Step 2: Wire `ed-monitor` + `ed-probes` into `ed-smoke-harness`
* Inside `ed-smoke-harness`, instantiate `MonitorBus` with `JsonlSink(".local/metrics.jsonl")` (and optional `ConsoleSink` via `--monitor-console`).
* Wrap the SSE ingest stream with `time_stream(..., source="ed_telemetry.sse", name="sse_ingest_ms", emitter=bus.emit)` and `state_client.apply` with `time_call(..., source="ed_state_client", name="apply_event_ms", emitter=bus.emit)`.
* Start `LoopLagProbe(bus.emit)` and `ResourceProbe(bus.emit)` during the smoke session, pass `DecisionObserverAdapter(bus)` to any `ed-rules` evaluation, and call `bus.close()` on teardown.
* **Live tail in a second terminal:** Run `tail -f .local/metrics.jsonl` (or `tail -f .local/metrics.jsonl | jq .`) while `ed-smoke-harness` runs to observe live `MetricRecord`s without cluttering harness stdout.
* Verify with a unit/smoke test using `RecordingSink`.

### Step 3: Run `ed-rules` `scan_package.py`
* From `/home/michael/src/github.com/mnaatjes/ed-rules`:
  * `.venv/bin/python tools/scan_package.py --target ed-connector`
  * `.venv/bin/python tools/scan_package.py --target ed-state-client`
* Inspect `.local/scans/ed-connector/main/rules_scan.md` and `.local/scans/ed-state-client/main/rules_scan.md` (+ `mapping.json`) for HitL review.

## 4. Verification Checklist

* `.venv/bin/ruff check .`
* `.venv/bin/mypy scripts/ tests/`
* `.venv/bin/pytest`
* Live `ConsoleSink` output observed during smoke run and `rules_scan.md` / `mapping.json` generated for review.
