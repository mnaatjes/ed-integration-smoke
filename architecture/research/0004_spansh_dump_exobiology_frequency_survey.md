---
title: "Spansh Data Dump Survey for Exobiology Frequency Derivation"
tags: ["research", "spansh", "exobiology", "exobio-scout", "frequency-tables"]
created_at: "2026-12-18"
last_updated_at: "2026-12-18"
---

# Spansh Data Dump Survey for Exobiology Frequency Derivation

## 1. Available Spansh `.json.gz` Dumps

All six standard Spansh nightly dumps at `https://downloads.spansh.co.uk/` returned `HTTP/2 200` on `HEAD` requests (with a non-default `User-Agent`; bare directory listing returns `403 Forbidden`):

| Dump File | Compressed Size | Scope | Candidate Fit |
| --- | --- | --- | --- |
| `galaxy.json.gz` | 125.52 GB | Complete galaxy | Too large for local iteration; authoritative full baseline |
| `galaxy_1month.json.gz` | 11.04 GB | Updated in last ~32 days | **Best candidate** for broad, unbiased frequency tables |
| `galaxy_7days.json.gz` | 3.35 GB | Updated in last 7 days | **Best fast candidate** for prototyping & validation |
| `galaxy_1day.json.gz` | 1.11 GB | Updated in last 24 hours | Good for schema checks and rapid streaming tests |
| `galaxy_populated.json.gz` | 4.82 GB | `population > 0` | Biased toward inhabited bubble; poor for exploration priors |
| `galaxy_stations.json.gz` | 4.79 GB | Systems with stations/carriers | Biased toward inhabited/carrier systems |

## 2. Sample Verification (`galaxy_1day.json.gz`)

Streamed `1,507,328` compressed bytes (`~1.5 MB`) into `data/spansh/sample_galaxy_1day.jsonl` (`100` systems, `11.9 MB` uncompressed).

### Required Frequency Properties Present

1. **Primary `StarType` -> `PlanetClass` appearance:**
   - Primary star is identified on `bodies[]` where `type == "Star"` and `mainStar == true`, using `subType` (e.g. `B (Blue-White) Star`, `Black Hole`, `Neutron Star`) and `spectralClass`.
   - Planets are identified where `type == "Planet"`, using `subType` (e.g. `Rocky body`, `High metal content world`, `Icy body`, `Metal-rich body`).
2. **`PlanetClass` -> Bio-signal occurrence & grouping:**
   - Present under `body.signals.signals["$SAA_SignalType_Biological;"]` (integer count).
   - In the 100-system sample, `60` bodies carried `$SAA_SignalType_Biological;`:
     - `Rocky body`: 44 bodies (counts 1–4)
     - `Metal-rich body`: 10 bodies (count 1)
     - `High metal content world`: 5 bodies (count 1)
     - `Icy body`: 1 body (count 1)
   - `body.signals.genuses` is also present when scanned (e.g. `["$Codex_Ent_Sphere_Name;", "$Codex_Ent_Bacterial_Genus_Name;"]`), enabling genus-level grouping by `PlanetClass`.

## 3. Correlating Properties Available

- **Stellar properties (`type == "Star"`):** `solarMasses`, `solarRadius`, `surfaceTemperature`, `spectralClass`, `luminosity`, `absoluteMagnitude`, `age`.
  - In the 100-system sample (`n = 84` with `mainStar` + `bodyCount`), `solarMasses` vs `bodyCount` showed `Pearson r = -0.095` (weak/no linear correlation in this small, high-mass-skewed sample).
- **Planetary & orbital properties (`type == "Planet"`):** `distanceToArrival`, `semiMajorAxis`, `orbitalEccentricity`, `orbitalInclination`, `orbitalPeriod`, `surfaceTemperature`, `gravity`, `atmosphereType`, `atmosphereComposition`, `surfacePressure`, `volcanismType`, `isLandable`, `terraformingState`.
  - These directly support Gate 3 physical filtering (`atmosphereType`, `surfaceTemperature`, `gravity`, `isLandable`) and allow testing whether `distanceToArrival` / `semiMajorAxis` (habitable/temperate zone proxy) correlates with bio-signal count per `StarType`.

## 4. Recommended Next Step

Stream `galaxy_7days.json.gz` (3.35 GB) or `galaxy_1month.json.gz` (11.04 GB) in a bounded pass (no full disk download required) to build a joint frequency table: `(primary_star_subType, planet_subType) -> (body_count, bio_body_count, bio_signal_sum, genus_counts)`.
