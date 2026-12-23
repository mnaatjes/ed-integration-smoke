---
title: "SDD-011: ed-monitor Repository Scaffold and Hexagonal Design"
status: "draft"
authors: ["@mnaatjes"]
reviewers: ["Systems Engineering Team"]
created_at: "2026-12-23"
last_updated_at: "2026-12-23"
related_adrs: ["architecture/adr/0033_ed_monitor_ed_probes_ed_rules_architecture.md"]
related_rfcs: ["architecture/rfcs/0013_ed_monitor_ed_probes_ed_rules_architecture.md"]
---

# SDD-011: `ed-monitor` Repository Scaffold and Hexagonal Design

## 1. Executive Summary & Justification

`ed-monitor` is a minimal, stdlib-only observability core consisting of **three components**: `MetricRecord` (with scalar-only invariants), `MonitorBus`, and `MetricSink` implementations.

* **Why not `logging` or a full telemetry warehouse?** Standard `logging` lacks a typed scalar contract for SLI/graphing sinks, while warehousing full `ed-models` payloads violates scope and adds serialization overhead.
* **HSL & Template Target:**
  * **Local Path:** `/home/michael/src/github.com/mnaatjes/ed-monitor`
  * **GitHub Remote:** `https://github.com/mnaatjes/ed-monitor` (Public, owner: `mnaatjes`, branch: `main`)
  * **Template:** `https://github.com/mnaatjes/python-hexagonal-template.git` via `copier`

## 2. Structural & Dynamic Models

### 2.1 Structural Model (Hexagonal Package Layout)

```mermaid
flowchart TB
    subgraph Driving["adapters/driving/"]
        BUS["monitor_bus.py (MonitorBus.emit, subscribe)"]
        OBS["rules_observer.py (DecisionObserver -> MetricRecord)"]
    end

    subgraph Core["core/"]
        DOM["domain/record.py (MetricRecord + INV-MON-* Invariants)"]
        PORT["ports/sink.py (MetricSink Protocol)"]
    end

    subgraph Driven["adapters/driven/"]
        CON["console_sink.py (ConsoleSink)"]
        JSONL["jsonl_sink.py (JsonlSink)"]
        REC["recording_sink.py (RecordingSink)"]
        OTLP["otlp_sink.py (OtlpSink, optional [otel])"]
    end

    BUS --> DOM
    BUS --> PORT
    OBS --> BUS
    CON -.-> PORT
    JSONL -.-> PORT
    REC -.-> PORT
    OTLP -.-> PORT
```

### 2.2 Dynamic Flow (Emit, Filter, and Fault-Isolated Sink Write)

```mermaid
sequenceDiagram
    participant Prod as Producer (ed-probes / DecisionObserver)
    participant Bus as MonitorBus
    participant Rec as MetricRecord
    participant Sink as MetricSink

    Prod->>Rec: MetricRecord(timestamp_ns, source, kind, name, value, detail)
    Rec-->>Prod: Validated (INV-MON-KIND-01, VAL-01, VAL-02, ID-01)
    Prod->>Bus: emit(record)
    loop Each subscribed sink matching kind filter
        Bus->>Sink: write(record) (fault-isolated, INV-MON-SNK-01)
    end
```

## 3. Target Repository Topology

```text
ed-monitor/
├── .copier-answers.yml
├── .gitignore                   # Standard Python + .venv/ + .local/
├── CHANGELOG.md                 # Keep a Changelog format (v0.1.0)
├── pyproject.toml               # Stdlib-only core; optional [otel] extra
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
├── src/ed_monitor/
│   ├── core/
│   │   ├── domain/
│   │   └── ports/
│   └── adapters/
│       ├── driving/
│       └── driven/
└── tests/
```

## 4. Phased Implementation & Verification Sequencing

1. **Milestone 1 (Repository Scaffold):** Run `copier copy` from `python-hexagonal-template.git` to `/home/michael/src/github.com/mnaatjes/ed-monitor`, add `.gitignore`, `CHANGELOG.md`, `architecture/` (6 UP dirs), and `docs/` (4 Diataxis dirs), create public GitHub repo `mnaatjes/ed-monitor`, and push initial `main`.
2. **Milestone 2 (Core Record, Bus & Sink Port):** Implement `MetricRecord` (`INV-MON-KIND-01`, `INV-MON-VAL-01`, `INV-MON-VAL-02`, `INV-MON-ID-01`), `MetricSink` (`INV-MON-SNK-01..03`), and `MonitorBus` (sync fan-out + optional bounded drop-oldest queue + `kinds` filter).
3. **Milestone 3 (Sinks, `ed-rules` Adapter & Tests):** Implement `ConsoleSink`, `JsonlSink`, `RecordingSink`, optional `OtlpSink`, and `DecisionObserver` adapter; verify with `ruff check .`, `mypy src/ tests/`, and `pytest`.
