---
title: "ADR 0031: Generalized Event-Driven Sequential Bayesian Pipeline Architecture"
tags: ["adr", "bayesian", "fsm", "pipeline", "ed-models", "hexagonal"]
created_at: "2026-12-19"
last_updated_at: "2026-12-19"
---

# ADR 0031: Generalized Event-Driven Sequential Bayesian Pipeline Architecture

- **Status:** Proposed
- **Date:** 2026-12-19
- **Context:** `scripts/prototypes/` (standalone prototype package, e.g. `ed_bayesian_pipeline`), `exobio_scout`

## 1. Context and Problem Statement

`exobio_scout` and future *Elite Dangerous* decision-support tools evaluate incoming `ed-models` events across progressive stages of knowledge (e.g., `Pre-Jump` -> `Arrival` -> `Honked` -> `FSS Scanning` -> `Surface Scan`). At each stage, different empirical priors apply, and new observations must update the running probability score deterministically.

We need a **generalized, domain-agnostic** prototype system outside `exobio_scout` that provides both:
1. A **Deterministic Builder Pipeline** to define Regimes, bind `(Regime, EventField)` pairs to Evidence-to-Likelihood registries, and inject generated priors.
2. A **Runtime Engine** that executes the built pipeline over live `ed-models` event streams.

## 2. Decision

We adopt a **Two-Plane Hexagonal Architecture** (`Builder Plane` + `Runtime Plane`) in a standalone prototype package (`scripts/prototypes/bayesian_pipeline/`):

```text
scripts/prototypes/bayesian_pipeline/
├── pyproject.toml
└── src/bayesian_pipeline/
    ├── ports/
    │   ├── regime.py          # RegimePort (enter, can_transition, extract_evidence)
    │   ├── likelihood.py      # LikelihoodSourcePort (lookup(key) -> float | None)
    │   └── reducer.py         # BeliefReducerPort (reduce(state, obs) -> BeliefState)
    ├── builder/
    │   ├── regime_registry.py # Declarative Regime catalog & FSM transition validator
    │   ├── binding_registry.py# Reproducible (Regime, EventField) -> LikelihoodSourcePort
    │   └── compiler.py        # Validates & freezes PipelineSpec (no dangling bindings)
    └── runtime/
        ├── state.py           # Immutable BeliefState (regime, posterior, evidence_log)
        ├── reducer.py         # Pure-functional Sequential Bayesian BeliefReducer
        └── engine.py          # Consumes ed-models events, advances FSM, invokes reducer
```

### 2.1 Finite State Machine (Regimes) & Consumption
1. **Regime Definition Pipeline:** Regimes are declared as typed specs (`name`, `entry_events`, `allowed_next_regimes`) and validated for reachability by `builder/compiler.py`.
2. **Regime Registry (`regime_registry.py`):** Central catalog of registered `RegimePort` adapters; supports `register()`, `deregister()`, and `get()`.
3. **Generalized Regime Logic (`RegimePort`):** Domain adapters implement `RegimePort` (`can_transition(event)`, `extract_observations(event)`) so any domain (exobiology, exploration, trade) inherits the same FSM lifecycle.

### 2.2 Evidence-to-Likelihood Registry & Belief Reducer
1. **Reproducible Bindings (`binding_registry.py`):** Maps `(regime_name, event_field)` -> `(LikelihoodSourcePort, normalizer_fn)` deterministically.
2. **Belief Reducer (`runtime/reducer.py`):** Pure function `(BeliefState, Observation) -> BeliefState`:
   - Hard-gates `0.0` empirical probabilities immediately to `posterior = 0.0`.
   - Updates non-zero evidence via log-odds / likelihood-ratio clamping to `[0.0, 0.99]`.
   - Records an immutable `evidence_log` for full auditability.

### 2.3 Systematic Prior Injection
- Generated prior modules (e.g., `exobio_scout/priors/*.py`) are wrapped in a `DictLikelihoodAdapter` implementing `LikelihoodSourcePort` and injected into `binding_registry.py` at build time—zero runtime file/DB I/O.

## 3. Consequences

- **Positive:** Clean separation between domain-agnostic Bayesian/FSM machinery and domain-specific priors (`exobio_scout`); 100% offline-testable; reproducible pipeline specs.
- **Negative / Trade-offs:** Requires explicit `(regime, event_field)` binding registration before `compiler.py` will emit a runnable `PipelineSpec`.
