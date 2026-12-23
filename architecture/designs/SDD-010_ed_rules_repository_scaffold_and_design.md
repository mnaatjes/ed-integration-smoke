---
title: "SDD-010: ed-rules Repository Scaffold and Hexagonal Design"
status: "draft"
authors: ["@mnaatjes"]
reviewers: ["Systems Engineering Team"]
created_at: "2026-12-23"
last_updated_at: "2026-12-23"
related_adrs: ["architecture/adr/0033_ed_monitor_ed_probes_ed_rules_architecture.md"]
related_rfcs: ["architecture/rfcs/0013_ed_monitor_ed_probes_ed_rules_architecture.md"]
---

# SDD-010: `ed-rules` Repository Scaffold and Hexagonal Design

## 1. Executive Summary & Justification

`ed-rules` provides a pure-CPU, zero-I/O, stdlib-only declarative rule engine for package-local business decisions (`RuleTable`, `RuleTableBuilder`, `evaluate_rules`, `Decision`, `DecisionObserver`).

* **Why not inline `if/else` or `ed-monitor`?** Inline `if/else` scatters policy logic and hides why a branch fired. Bundling `ed-rules` with `ed-monitor` would force leaf `ed-*` packages (`ed-connector`) to import monitoring dependencies.
* **HSL & Template Target:**
  * **Local Path:** `/home/michael/src/github.com/mnaatjes/ed-rules`
  * **GitHub Remote:** `https://github.com/mnaatjes/ed-rules` (Public, owner: `mnaatjes`, branch: `main`)
  * **Template:** `https://github.com/mnaatjes/python-hexagonal-template.git` via `copier`

## 2. Structural & Dynamic Models

### 2.1 Structural Model (Hexagonal Package Layout)

```mermaid
flowchart TB
    subgraph Driving["adapters/driving/"]
        FACADE["facade.py (evaluate_rules, RuleTableBuilder)"]
    end

    subgraph Core["core/"]
        DOM["domain/models.py (Decision, Rule, RuleTable + Invariants)"]
        PORT["ports/observer.py (DecisionObserver Protocol)"]
        SVC["use_cases/evaluator.py (evaluate_rules engine)"]
        SVC --> DOM
        SVC --> PORT
    end

    FACADE --> SVC
    FACADE --> DOM
```

### 2.2 Dynamic Flow (Rule Evaluation & Optional Observation)

```mermaid
sequenceDiagram
    participant Caller as Leaf Package (e.g. ed-connector)
    participant Facade as ed-rules Facade
    participant Table as RuleTable (Immutable)
    participant Obs as DecisionObserver (Optional)

    Caller->>Facade: evaluate_rules(ctx, table, observer=obs)
    loop Each enabled Rule in RuleTable
        Facade->>Table: rule.when(ctx)
        Table-->>Facade: bool
        Facade->>Facade: Decision(policy, matched, reason)
        opt observer is provided
            Facade->>Obs: on_decision(decision) (fault-isolated)
        end
    end
    Facade-->>Caller: list[Decision]
```

## 3. Target Repository Topology

```text
ed-rules/
├── .copier-answers.yml
├── .gitignore                   # Standard Python + .venv/ + .local/
├── CHANGELOG.md                 # Keep a Changelog format (v0.1.0)
├── pyproject.toml               # Zero runtime dependencies (stdlib only)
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
├── src/ed_rules/
│   ├── core/
│   │   ├── domain/
│   │   └── ports/
│   └── adapters/
│       └── driving/
└── tests/
```

## 4. Phased Implementation & Verification Sequencing

1. **Milestone 1 (Repository Scaffold):** Run `copier copy` from `python-hexagonal-template.git` to `/home/michael/src/github.com/mnaatjes/ed-rules`, add `.gitignore`, `CHANGELOG.md`, `architecture/` (6 UP dirs), and `docs/` (4 Diataxis dirs), create public GitHub repo `mnaatjes/ed-rules`, and push initial `main`.
2. **Milestone 2 (Core Domain & Ports):** Implement `Decision`, `Rule`, `RuleTable`, `RuleTableBuilder`, and `DecisionObserver` enforcing `INV-RUL-NS-01`, `INV-RUL-ID-01`, `INV-RUL-FN-01`, `INV-RUL-IMM-01`, and `INV-RUL-HEX-01`.
3. **Milestone 3 (Evaluator & Invariant Tests):** Implement `evaluate_rules` (`INV-RUL-TOG-01`, `INV-RUL-TOG-02`), verify with `ruff check .`, `mypy src/ tests/`, and `pytest`.
