---
title: "ADR-0028: Exobio Scout Staged-Gate Architecture"
tags: ["adr", "exobio-scout", "exobiology", "ed-models", "ed-state-client"]
created_at: "2026-12-17"
last_updated_at: "2026-12-17"
---

# ADR-0028: Exobio Scout Staged-Gate Architecture

## Status

Accepted (Prototype `v0.1.0`)

## Context

Maximizing *Elite Dangerous* exobiology discovery requires deciding—at each stage of system entry—whether a system is worth scanning, which bodies are likely to host high-value biologicals, and which genera/species match a scanned planet's physical properties.

## Decision

We implement `exobio-scout` (`scripts/prototypes/exobio_scout/`) as a standalone Python package with modular filters, a 3-stage hierarchical gate pipeline, and a SQLite historical training store (`data/edsm/exobio_history.db`).

### Staged Gate Workflow

```mermaid
flowchart TD
    Entry["Player Arrives (FSDJump / System)"] --> G1{"Gate 1: System Known?\n(EDSM + Spansh)"}
    G1 -->|"Known + Bodies"| Known["Load Known Bodies\n(Skip redundant FSS)"]
    G1 -->|"Undiscovered / Sparse"| G2["Gate 2: Pre-FSS Prior\n(StarClass + Honk BodyCount + History)"]
    G2 -->|"P(High-Value Bio) >= threshold"| G3["Gate 3: Live FSS & Signals\n(Scan + FSSBodySignals)"]
    G2 -->|"Below threshold"| Skip["Recommend Skip / Move On"]
    G3 -->|"Bio Signals > 0"| Filter["Modular Genus/Species Filter\n(BodyType, Atmo, Temp, Gravity -> Payout)"]
    G3 -->|"Remaining Bodies"| Recalc["Recalculate Remaining P(Bio)"]
```

### Authoritative `ed-models` / `ed-telemetry` Events & `ed-state-client` Reducers

- **Required `ed-models` Events:**
  - `FSDJump` / `Location`: `StarSystem`, `SystemAddress`, `StarClass` (via `Scan` on primary star).
  - `FSSDiscoveryScan`: `BodyCount`, `NonBodyCount`, `Progress` (pre-FSS honk).
  - `Scan`: `BodyID`, `BodyName`, `PlanetClass`, `AtmosphereType`, `SurfaceTemperature`, `SurfaceGravity`, `Landable`, `StarType`, `WasDiscovered`, `WasMapped`.
  - `FSSBodySignals` / `SAASignalsFound`: `BodyID`, `Signals` (`$SAA_SignalType_Biological;` `Count`).
- **Required `ed-state-client` Reducers (to be added in `ed-state-client`):**
  - `SystemExplorationState`: tracks `body_count`, `scanned_bodies`, `bio_bodies`, and `remaining_unscanned`.

### Directory Topology

```text
scripts/prototypes/exobio_scout/
├── pyproject.toml                  # Standalone package (v0.1.0), CLI: exobio_scout
└── src/exobio_scout/
    ├── __init__.py                 # __version__
    ├── __main__.py                 # python -m exobio_scout
    ├── rules.py                    # Authoritative star/body/genus exobiology rules
    ├── gates.py                    # Modular Gate 1, Gate 2, Gate 3 evaluators
    ├── history_store.py            # SQLite training & calibration store
    └── cli.py                      # Rich CLI entrypoint
```

## Consequences

- Operators get an immediate go/no-go decision before and during FSS scanning.
- Historical `Scan` + `FSSBodySignals` outcomes in `data/edsm/exobio_history.db` allow deterministic calibration of star-class and planet-class priors without relying solely on third-party estimates.
