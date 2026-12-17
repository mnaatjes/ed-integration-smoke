---
title: "ADR-0026: Frontier Scout Prototype Architecture"
tags: ["adr", "frontier-scout", "edsm", "spansh", "prototype"]
created_at: "2026-12-17"
last_updated_at: "2026-12-17"
---

# ADR-0026: Frontier Scout Prototype Architecture

## Status

Accepted (Prototype `v0.1.0`)

## Context

`ed-integration-smoke` needed a rapid, standalone prototype (`frontier-scout`) to locate the nearest unexplored regions of *Elite Dangerous* space from a commander's current position, verify third-party API behavior (EDSM and Spansh), and generate <= 500 ly Fleet Carrier jump routes.

## Decision

We structured `frontier-scout` as a self-contained Python package under `scripts/prototypes/frontier_scout/` with its own `pyproject.toml` (`version = "0.1.0"`), editable-installed into `.venv` as the `frontier_scout` CLI command.

### Directory Topology

```text
scripts/prototypes/frontier_scout/
├── pyproject.toml                  # Standalone package metadata & CLI entrypoint
└── src/frontier_scout/
    ├── __init__.py                 # Reads __version__ from pyproject.toml
    ├── __main__.py                 # python -m frontier_scout entrypoint
    ├── cli.py                      # Beam search, EDSM/Spansh queries, Rich output
    ├── filter.py                   # Spoke generation, permit filter, density model
    └── history_store.py            # SQLite persistence (data/edsm/frontier_history.db)
```

### Architecture & Data Flow

```mermaid
flowchart LR
    CLI["frontier_scout CLI (cli.py)"] -->|"1. Origin / Sphere (100 ly)"| EDSM["EDSM API"]
    CLI -->|"2. Cache Sphere"| Cache[("edsm_sphere_cache.db")]
    CLI -->|"3. Rank Spokes"| Filter["evaluate_spokes() (filter.py)"]
    Filter -->|"Permit-Lock Prefix Filter"| Filter
    Filter -->|"R_gal + |y| expected_dens"| Filter
    CLI -->|"4. Target Metadata Fallback"| Spansh["Spansh /api/systems/search"]
    CLI -->|"5. Record Run (v0.1.0)"| Hist[("frontier_history.db")]
    CLI -->|"6. Rich Summary & FC Route"| Term["Terminal Output"]
```

### Key Mechanisms

1. **Top-K Beam Search (`cli.py`):** Marches outward in 100 ly EDSM spheres (`--beam-k 2`, `--steps 5`, `--radius 100`, `--target-density 50.0`, `--all-y True` by default), maintaining per-branch `seen_systems` and 50 ly beam separation.
2. **Spoke Scoring (`filter.py`):**
   - Filters out known permit-locked regional prefixes (`Col 70 Sector`, `Col 121 Sector`, etc.).
   - Models theoretical total star density `expected_dens` using Galactocentric radial falloff from Sagittarius A* (`R_gal`, `H_R = 8500 ly`) and a two-component vertical disk (`|y|` scale heights `200 ly` and `800 ly`).
   - Computes `explored_ratio = density / max(expected_dens, 50.0)` and penalizes net distance from origin.
3. **Third-Party Metadata Fallback & Error Handling:** Queries EDSM `/api-v1/system` and `/api-v1/system/bodies` first, falls back to Spansh `POST /api/systems/search`, and defaults missing fields to `"Unknown"`. Raises `EDSMTimeoutError` on socket timeouts for graceful CLI exit.
4. **Fleet Carrier Routing & History:** Greedily selects <= 500 ly waypoints along the winning branch and records each versioned run in `data/edsm/frontier_history.db`.

## Consequences

- `frontier_scout` is isolated from `ed-smoke-harness` while sharing `.venv` and `rich` console conventions.
- Historical runs in `data/edsm/frontier_history.db` enable cross-version accuracy and efficiency analysis.
