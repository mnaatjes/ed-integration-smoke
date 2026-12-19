---
title: "RFC 0007: Spansh-to-ed-models Normalization & HiTL Review Pipeline"
tags: ["rfc", "normalization", "spansh", "ed-models", "hitl", "exobio-scout"]
created_at: "2026-12-19"
last_updated_at: "2026-12-19"
---

# RFC 0007: Spansh-to-`ed-models` Normalization & HiTL Review Pipeline

## 1. Status & Scope

- **Status:** Proposed
- **Scope:** Defines the `normalizers/` directory topology, the deterministic property/value collection & equivalence-evaluation mechanism, and the Human-in-the-Loop (HiTL) review workflow.
- **Explicit Exclusion:** Normalization ports and runtime adapters (`PropertyNormalizerPort`, `spansh.py`, `edsm.py`) are **not** implemented in this phase.

## 2. Problem Statement

Empirical priors derived from Spansh (`exobio_priors.db` and `data/spansh/analytics/*.json`) use Spansh's schema keys and display prose (e.g. `subType`, `"G (White-Yellow) Star"`, `"High metal content world"`, `"Thin Carbon dioxide"`), whereas live telemetry and `exobio_scout` gates operate on `ed-models` journal events (`StarType`, `PlanetClass`, `AtmosphereType`, `"G"`, `"High metal content body"`, `"CarbonDioxide"`).

Some equivalencies can be matched deterministically (e.g. case-insensitive field alignment like `bodyCount` -> `BodyCount`), while others are structurally divergent and require human verification.

## 3. Normalizer Directory Topology

```text
scripts/prototypes/exobio_scout/src/exobio_scout/normalizers/
├── __init__.py
├── collector.py          # Collects distinct Spansh keys & categorical values from samples/DB
├── evaluator.py          # Evaluates deterministic matches against ed-models AST/enums
└── hitl_report.py        # Emits HiTL Markdown review document for unresolved mappings

architecture/research/exobio/
└── normalization_hitl_review.md   # Generated HiTL review artifact
```

## 4. Collection & Evaluation Mechanism

1. **Collection (`collector.py`):**
   - Scans `data/spansh/sample_galaxy_1month.jsonl` and `data/spansh/analytics/*.json` (or `exobio_priors.db` distinct values) to extract:
     - All Spansh property keys (`system`, `star`, `planet`, `signals`).
     - All distinct categorical values (`primary_star_type`, `planet_class`, `atmosphere_type`, `luminosity`, `genuses`).
2. **Deterministic Evaluation (`evaluator.py`):**
   - Scans all domain classes in `ed_models.core.domain.events` and `ed_models.core.domain.bodies` to extract canonical field names and `Literal` / `Enum` values.
   - Scores candidate equivalencies deterministically:
     - `1.00`: Exact key match.
     - `0.95`: Case- and underscore-folded match (e.g. `bodyCount` -> `BodyCount`, `surface_temp_k` -> `SurfaceTemperature`).
     - `0.85`: Regex/prefix-stripped token match (e.g. stripping `is`, `solar`, `surface`, `orbital`, `Thin `, `Thick `, `$Codex_Ent_*_Name;`).
     - `< 0.85`: `difflib.SequenceMatcher` similarity on normalized tokens.
   - **Auto-accepted (`score >= 0.95`):** Emitted as verified mappings.
   - **HiTL (`score < 0.95`):** Flagged with **Primary** (best match + score) and **Secondary** (backup match + score).
3. **HiTL Review Document (`hitl_report.py`):**
   - Writes `architecture/research/exobio/normalization_hitl_review.md` listing auto-matched fields, unresolved fields with Primary/Secondary suggestions, and categorical values with Primary/Secondary suggestions and `[ ]` approval checkboxes.

## 5. Verification Plan

- Offline `pytest` suite verifying `collector.py`, `evaluator.py`, and `hitl_report.py` against mock Spansh payloads and `ed-models` types.
- `ruff check` and `mypy` strict checks across `exobio_scout/normalizers/` and `tests/`.
