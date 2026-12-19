---
title: "ADR 0030: Spansh-to-ed-models Normalization Specification"
tags: ["adr", "normalization", "spansh", "ed-models", "exobio-scout"]
created_at: "2026-12-19"
last_updated_at: "2026-12-19"
---

# ADR 0030: Spansh-to-`ed-models` Normalization Specification

- **Status:** Proposed
- **Date:** 2026-12-19
- **Context:** ADR 0029, RFC 0007, `architecture/research/exobio/normalization_hitl_review.md`

## 1. Context and Problem Statement

Applying ADR 0029 to Spansh (`galaxy_1month.json.gz` / `exobio_priors.db`) requires concrete rules for both standard HiTL-reviewed mappings and the 5 structural outlier groups identified during evaluation.

## 2. Decision

The `SpanshNormalizer` adapter implements ADR 0029 with the following deterministic rules:

1. **System & Body Key Mappings:**
   - `allegiance` -> `SystemAllegiance`, `controllingFaction` -> `SystemFaction`, `coords` -> `StarPos` (`[x, y, z]`), `government` -> `SystemGovernment`, `primaryEconomy` -> `SystemEconomy`, `secondaryEconomy` -> `SystemSecondEconomy`.
   - `subType` -> `StarType` (when `type == "Star"`) or `PlanetClass` (when `type == "Planet"`).
   - `distanceToArrival` -> `DistanceFromArrivalLS`, `argOfPeriapsis` -> `Periapsis`, `orbitalEccentricity` -> `Eccentricity`, `rotationalPeriod` -> `RotationPeriod`, `rotationalPeriodTidallyLocked` -> `TidalLock`, `terraformingState` -> `TerraformState`, `volcanismType` -> `Volcanism`.
2. **Categorical Value Mappings:**
   - `primary_star_type`: Map display prose to `StarType` codes (`"G (White-Yellow) Star"` -> `"G"`, `"Neutron Star"` -> `"N"`, `"Black Hole"` -> `"H"`, `"T Tauri Star"` -> `"TTS"`, `"Herbig Ae/Be Star"` -> `"AeBe"`, `"White Dwarf (DC) Star"` -> `"DC"`, `"Wolf-Rayet O Star"` -> `"WO"`).
   - `planet_class`: Map `"* world"` -> `"* body"` (e.g. `"High metal content world"` -> `"High metal content body"`).
   - `atmosphere_type`: Strip `Hot`/`Thin`/`Thick` prefixes and PascalCase to `AtmosphereType` (e.g. `"Thin Carbon dioxide"` -> `"CarbonDioxide"`).
   - `genuses`: Preserve raw `$Codex_Ent_*_Name;` tokens for `ed-models` `Genus` hydration.
3. **Outlier Group Resolutions:**
   - **`stations` (`list[dict]`):** Decompose each element into an `ed-models` station/docking entity (`StationName`, `StationType`, `MarketID`, `StationEconomy`, `StationServices`, `DistFromStarLS`).
   - **`id64` (`star`, `planet`):** Unpack `SystemAddress = id64 & ((1 << 55) - 1)` and `BodyID = (id64 >> 55) & 0x1FF`.
   - **`spectralClass` (`star`):** Split via `^([A-Za-z]+)(\d+)$` into `StarType` and `Subclass`.
   - **`atmosphere_type = None`:** Map `None` / `"None"` -> `None` for `AtmosphereType` (`str | None`) and `""` for `Atmosphere` (`str = ""`).
   - **`"Unknown"` Sentinel:** Map `"Unknown"` on `primary_star_type`, `planet_class`, and `luminosity` -> `None` on nullable `ed-models` fields.

## 3. Consequences

- **Positive:** All 220 evaluated Spansh keys and values—including all 5 outlier groups—have deterministic, hydration-safe `ed-models` targets.
- **Negative / Trade-offs:** `SpanshNormalizer` must be updated if Spansh adds new `subType` or `atmosphereType` strings.
