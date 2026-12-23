---
title: "SDD-012: ed-probes Repository Scaffold and Hexagonal Design"
status: "draft"
authors: ["@mnaatjes"]
reviewers: ["Systems Engineering Team"]
created_at: "2026-12-23"
last_updated_at: "2026-12-23"
related_adrs: ["architecture/adr/0033_ed_monitor_ed_probes_ed_rules_architecture.md"]
related_rfcs: ["architecture/rfcs/0013_ed_monitor_ed_probes_ed_rules_architecture.md"]
---

# SDD-012: `ed-probes` Repository Scaffold and Hexagonal Design

## 1. Executive Summary & Justification

`ed-probes` provides decoupled instrumentation producers (boundary latency wrappers, `LoopLagProbe`, `ResourceProbe`) that measure `ed-*` runtime health and emit scalar `MetricRecord`s into `ed-monitor`.

* **Why a separate package?** Keeping probes out of `ed-monitor` prevents optional system dependencies (`psutil`, profiler hooks) from bloating `ed-monitor`'s stdlib-only core, and keeps leaf `ed-*` packages free of monitoring imports.
* **HSL & Template Target:**
  * **Local Path:** `/home/michael/src/github.com/mnaatjes/ed-probes`
  * **GitHub Remote:** `https://github.com/mnaatjes/ed-probes` (Public, owner: `mnaatjes`, branch: `main`)
  * **Template:** `https://github.com/mnaatjes/python-hexagonal-template.git` via `copier`

## 2. Structural & Dynamic Models

### 2.1 Structural Model (Hexagonal Package Layout)

```mermaid
flowchart TB
    subgraph Driving["adapters/driving/"]
        WRAP["boundary.py (time_call, wrap_sse_consumer, wrap_state_apply)"]
        LOOP["loop_lag.py (LoopLagProbe)"]
        RES["resource.py (ResourceProbe)"]
    end

    subgraph Core["core/"]
        PORT["ports/emitter.py (MetricEmitter Protocol -> emit(MetricRecord))"]
        HELPER["domain/builders.py (timing_record, gauge_record, counter_record)"]
    end

    subgraph Driven["adapters/driven/"]
        MON["ed_monitor.MonitorBus (injected at ed-app startup)"]
    end

    WRAP --> HELPER
    WRAP --> PORT
    LOOP --> HELPER
    LOOP --> PORT
    RES --> HELPER
    RES --> PORT
    MON -.-> PORT
```

### 2.2 Dynamic Flow (Boundary Timing & Background Sampling)

```mermaid
sequenceDiagram
    participant App as ed-app (Composition Root)
    participant Probe as ed-probes (Boundary Wrapper)
    participant SC as ed-state-client
    participant Mon as ed-monitor (MonitorBus)

    App->>Probe: wrap_state_apply(state_client, emitter=mon.emit)
    App->>Probe: apply(event)
    Probe->>SC: state_client.apply(event)
    SC-->>Probe: result
    Probe->>Mon: emit(MetricRecord(kind="timing", name="apply_event_ms", value=elapsed_ms, detail=event_type))
    Probe-->>App: result
```

## 3. Target Repository Topology

```text
ed-probes/
├── .copier-answers.yml
├── .gitignore                   # Standard Python + .venv/ + .local/
├── CHANGELOG.md                 # Keep a Changelog format (v0.1.0)
├── pyproject.toml               # Depends on ed-monitor; optional [psutil] extra
├── README.md
├── architecture/                # 6 canonical UP directories
│   ├── adr/.gitkeep
│   ├── api/.gitkeep
│   ├── designs/.gitkeep
│   ├── rfcs/.gitkeep
│   ├── risk/.gitkeep
│   └── use-cases/.gitkeep
├── docs/                        # Diataxis 4-quadrant skeleton
│   ├── explanation/.gitkeep
│   ├── how-to/.gitkeep
│   ├── reference/.gitkeep
│   └── tutorials/.gitkeep
├── src/ed_probes/
│   ├── core/
│   │   ├── domain/
│   │   └── ports/
│   └── adapters/
│       ├── driving/
│       └── driven/
└── tests/
```

## 4. Phased Implementation & Verification Sequencing

1. **Milestone 1 (Repository Scaffold):** Run `copier copy` from `python-hexagonal-template.git` to `/home/michael/src/github.com/mnaatjes/ed-probes`, add `.gitignore`, `CHANGELOG.md`, `architecture/` (6 UP dirs), and `docs/` (4 Diataxis dirs), create public GitHub repo `mnaatjes/ed-probes`, and push initial `main`.
2. **Milestone 2 (Emitter Port & Boundary Wrappers):** Implement `MetricEmitter` protocol, `timing_record`/`gauge_record`/`counter_record` builders, and boundary timing wrappers.
3. **Milestone 3 (Background Probes & Tests):** Implement `LoopLagProbe` and `ResourceProbe` (stdlib `resource` + optional `psutil`), verify with `ruff check .`, `mypy src/ tests/`, and `pytest`.
