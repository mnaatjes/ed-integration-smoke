---
title: "Spansh-to-ed-models Normalization HiTL Review"
tags: ["research", "normalization", "spansh", "ed-models", "hitl"]
created_at: "2026-12-19"
last_updated_at: "2026-12-19"
---

# Spansh-to-`ed-models` Normalization HiTL Review

- **Auto-matched fields:** 10
- **Unresolved (HiTL) fields:** 74
- **Categorical values requiring HiTL mapping:** 177

## 1. Auto-Matched Property Keys (Sanity Check)

| Scope | Spansh Key | `ed-models` Field | Models |
| --- | --- | --- | --- |
| system | `bodyCount` | `BodyCount` | FSSDiscoveryScan |
| system | `factions` | `Factions` | FSDJump, Location |
| system | `name` | `Name` | FSDTarget |
| system | `population` | `Population` | FSDJump, Location |
| star | `bodyId` | `BodyID` | FSDJump, FSSBodySignals, Location |
| star | `name` | `Name` | FSDTarget |
| planet | `bodyId` | `BodyID` | FSDJump, FSSBodySignals, Location |
| planet | `name` | `Name` | FSDTarget |
| planet | `signals` | `Signals` | FSSBodySignals |
| signals | `signals` | `Signals` | FSSBodySignals |

## 2. Unresolved Property Keys (HiTL Required)

| Approved | Scope | Spansh Key | Target `ed-models` Field |
| --- | --- | --- | --- |
| [ ] | system | `allegiance` | |
| [ ] | system | `bodies` | |
| [ ] | system | `controllingFaction` | |
| [ ] | system | `coords` | |
| [ ] | system | `date` | |
| [ ] | system | `government` | |
| [ ] | system | `id64` | |
| [ ] | system | `primaryEconomy` | |
| [ ] | system | `secondaryEconomy` | |
| [ ] | system | `security` | |
| [ ] | system | `stations` | |
| [ ] | system | `timestamps` | |
| [ ] | star | `absoluteMagnitude` | |
| [ ] | star | `age` | |
| [ ] | star | `argOfPeriapsis` | |
| [ ] | star | `ascendingNode` | |
| [ ] | star | `axialTilt` | |
| [ ] | star | `belts` | |
| [ ] | star | `distanceToArrival` | |
| [ ] | star | `id64` | |
| [ ] | star | `luminosity` | |
| [ ] | star | `mainStar` | |
| [ ] | star | `meanAnomaly` | |
| [ ] | star | `orbitalEccentricity` | |
| [ ] | star | `orbitalInclination` | |
| [ ] | star | `orbitalPeriod` | |
| [ ] | star | `parents` | |
| [ ] | star | `rings` | |
| [ ] | star | `rotationalPeriod` | |
| [ ] | star | `rotationalPeriodTidallyLocked` | |
| [ ] | star | `semiMajorAxis` | |
| [ ] | star | `solarMasses` | |
| [ ] | star | `solarRadius` | |
| [ ] | star | `spectralClass` | |
| [ ] | star | `stations` | |
| [ ] | star | `subType` | |
| [ ] | star | `surfaceTemperature` | |
| [ ] | star | `timestamps` | |
| [ ] | star | `type` | |
| [ ] | star | `updateTime` | |
| [ ] | planet | `argOfPeriapsis` | |
| [ ] | planet | `ascendingNode` | |
| [ ] | planet | `atmosphereComposition` | |
| [ ] | planet | `atmosphereType` | |
| [ ] | planet | `axialTilt` | |
| [ ] | planet | `distanceToArrival` | |
| [ ] | planet | `earthMasses` | |
| [ ] | planet | `gravity` | |
| [ ] | planet | `id64` | |
| [ ] | planet | `isLandable` | |
| [ ] | planet | `materials` | |
| [ ] | planet | `meanAnomaly` | |
| [ ] | planet | `orbitalEccentricity` | |
| [ ] | planet | `orbitalInclination` | |
| [ ] | planet | `orbitalPeriod` | |
| [ ] | planet | `parents` | |
| [ ] | planet | `radius` | |
| [ ] | planet | `reserveLevel` | |
| [ ] | planet | `rings` | |
| [ ] | planet | `rotationalPeriod` | |
| [ ] | planet | `rotationalPeriodTidallyLocked` | |
| [ ] | planet | `semiMajorAxis` | |
| [ ] | planet | `solidComposition` | |
| [ ] | planet | `stations` | |
| [ ] | planet | `subType` | |
| [ ] | planet | `surfacePressure` | |
| [ ] | planet | `surfaceTemperature` | |
| [ ] | planet | `terraformingState` | |
| [ ] | planet | `timestamps` | |
| [ ] | planet | `type` | |
| [ ] | planet | `updateTime` | |
| [ ] | planet | `volcanismType` | |
| [ ] | signals | `genuses` | |
| [ ] | signals | `updateTime` | |

## 3. Categorical Values (HiTL Required)

| Approved | Category | Spansh Value | Target `ed-models` Value |
| --- | --- | --- | --- |
| [ ] | primary_star_type | `A (Blue-White super giant) Star` | |
| [ ] | primary_star_type | `A (Blue-White) Star` | |
| [ ] | primary_star_type | `B (Blue-White super giant) Star` | |
| [ ] | primary_star_type | `B (Blue-White) Star` | |
| [ ] | primary_star_type | `Black Hole` | |
| [ ] | primary_star_type | `C Star` | |
| [ ] | primary_star_type | `CJ Star` | |
| [ ] | primary_star_type | `CN Star` | |
| [ ] | primary_star_type | `F (White super giant) Star` | |
| [ ] | primary_star_type | `F (White) Star` | |
| [ ] | primary_star_type | `G (White-Yellow super giant) Star` | |
| [ ] | primary_star_type | `G (White-Yellow) Star` | |
| [ ] | primary_star_type | `Herbig Ae/Be Star` | |
| [ ] | primary_star_type | `K (Yellow-Orange giant) Star` | |
| [ ] | primary_star_type | `K (Yellow-Orange) Star` | |
| [ ] | primary_star_type | `L (Brown dwarf) Star` | |
| [ ] | primary_star_type | `M (Red dwarf) Star` | |
| [ ] | primary_star_type | `M (Red giant) Star` | |
| [ ] | primary_star_type | `M (Red super giant) Star` | |
| [ ] | primary_star_type | `MS-type Star` | |
| [ ] | primary_star_type | `Neutron Star` | |
| [ ] | primary_star_type | `O (Blue-White) Star` | |
| [ ] | primary_star_type | `S-type Star` | |
| [ ] | primary_star_type | `Supermassive Black Hole` | |
| [ ] | primary_star_type | `T (Brown dwarf) Star` | |
| [ ] | primary_star_type | `T Tauri Star` | |
| [ ] | primary_star_type | `Unknown` | |
| [ ] | primary_star_type | `White Dwarf (D) Star` | |
| [ ] | primary_star_type | `White Dwarf (DA) Star` | |
| [ ] | primary_star_type | `White Dwarf (DAB) Star` | |
| [ ] | primary_star_type | `White Dwarf (DAV) Star` | |
| [ ] | primary_star_type | `White Dwarf (DAZ) Star` | |
| [ ] | primary_star_type | `White Dwarf (DB) Star` | |
| [ ] | primary_star_type | `White Dwarf (DBV) Star` | |
| [ ] | primary_star_type | `White Dwarf (DBZ) Star` | |
| [ ] | primary_star_type | `White Dwarf (DC) Star` | |
| [ ] | primary_star_type | `White Dwarf (DCV) Star` | |
| [ ] | primary_star_type | `White Dwarf (DQ) Star` | |
| [ ] | primary_star_type | `Wolf-Rayet C Star` | |
| [ ] | primary_star_type | `Wolf-Rayet N Star` | |
| [ ] | primary_star_type | `Wolf-Rayet NC Star` | |
| [ ] | primary_star_type | `Wolf-Rayet O Star` | |
| [ ] | primary_star_type | `Wolf-Rayet Star` | |
| [ ] | primary_star_type | `Y (Brown dwarf) Star` | |
| [ ] | planet_class | `Ammonia world` | |
| [ ] | planet_class | `Class I gas giant` | |
| [ ] | planet_class | `Class II gas giant` | |
| [ ] | planet_class | `Class III gas giant` | |
| [ ] | planet_class | `Class IV gas giant` | |
| [ ] | planet_class | `Class V gas giant` | |
| [ ] | planet_class | `Earth-like world` | |
| [ ] | planet_class | `Gas giant with ammonia-based life` | |
| [ ] | planet_class | `Gas giant with water-based life` | |
| [ ] | planet_class | `Helium gas giant` | |
| [ ] | planet_class | `Helium-rich gas giant` | |
| [ ] | planet_class | `High metal content world` | |
| [ ] | planet_class | `Icy body` | |
| [ ] | planet_class | `Metal-rich body` | |
| [ ] | planet_class | `Rocky Ice world` | |
| [ ] | planet_class | `Rocky body` | |
| [ ] | planet_class | `Unknown` | |
| [ ] | planet_class | `Water giant` | |
| [ ] | planet_class | `Water world` | |
| [ ] | atmosphere_type | `Ammonia` | |
| [ ] | atmosphere_type | `Ammonia and Oxygen` | |
| [ ] | atmosphere_type | `Ammonia-rich` | |
| [ ] | atmosphere_type | `Argon` | |
| [ ] | atmosphere_type | `Argon-rich` | |
| [ ] | atmosphere_type | `Carbon dioxide` | |
| [ ] | atmosphere_type | `Carbon dioxide-rich` | |
| [ ] | atmosphere_type | `Helium` | |
| [ ] | atmosphere_type | `Hot Carbon dioxide` | |
| [ ] | atmosphere_type | `Hot Carbon dioxide-rich` | |
| [ ] | atmosphere_type | `Hot Silicate vapour` | |
| [ ] | atmosphere_type | `Hot Sulphur dioxide` | |
| [ ] | atmosphere_type | `Hot Water` | |
| [ ] | atmosphere_type | `Hot Water-rich` | |
| [ ] | atmosphere_type | `Hot thick Ammonia` | |
| [ ] | atmosphere_type | `Hot thick Ammonia-rich` | |
| [ ] | atmosphere_type | `Hot thick Argon` | |
| [ ] | atmosphere_type | `Hot thick Argon-rich` | |
| [ ] | atmosphere_type | `Hot thick Carbon dioxide` | |
| [ ] | atmosphere_type | `Hot thick Carbon dioxide-rich` | |
| [ ] | atmosphere_type | `Hot thick Metallic vapour` | |
| [ ] | atmosphere_type | `Hot thick Methane` | |
| [ ] | atmosphere_type | `Hot thick Methane-rich` | |
| [ ] | atmosphere_type | `Hot thick Nitrogen` | |
| [ ] | atmosphere_type | `Hot thick Silicate vapour` | |
| [ ] | atmosphere_type | `Hot thick Sulphur dioxide` | |
| [ ] | atmosphere_type | `Hot thick Water` | |
| [ ] | atmosphere_type | `Hot thick Water-rich` | |
| [ ] | atmosphere_type | `Hot thin Carbon dioxide` | |
| [ ] | atmosphere_type | `Hot thin Metallic vapour` | |
| [ ] | atmosphere_type | `Hot thin Silicate vapour` | |
| [ ] | atmosphere_type | `Hot thin Sulphur dioxide` | |
| [ ] | atmosphere_type | `Methane` | |
| [ ] | atmosphere_type | `Methane-rich` | |
| [ ] | atmosphere_type | `Neon-rich` | |
| [ ] | atmosphere_type | `Nitrogen` | |
| [ ] | atmosphere_type | `No atmosphere` | |
| [ ] | atmosphere_type | `None` | |
| [ ] | atmosphere_type | `Oxygen` | |
| [ ] | atmosphere_type | `Suitable for water-based life` | |
| [ ] | atmosphere_type | `Sulphur dioxide` | |
| [ ] | atmosphere_type | `Thick Ammonia` | |
| [ ] | atmosphere_type | `Thick Ammonia and Oxygen` | |
| [ ] | atmosphere_type | `Thick Ammonia-rich` | |
| [ ] | atmosphere_type | `Thick Argon` | |
| [ ] | atmosphere_type | `Thick Argon-rich` | |
| [ ] | atmosphere_type | `Thick Carbon dioxide` | |
| [ ] | atmosphere_type | `Thick Carbon dioxide-rich` | |
| [ ] | atmosphere_type | `Thick Helium` | |
| [ ] | atmosphere_type | `Thick Methane` | |
| [ ] | atmosphere_type | `Thick Methane-rich` | |
| [ ] | atmosphere_type | `Thick Nitrogen` | |
| [ ] | atmosphere_type | `Thick No atmosphere` | |
| [ ] | atmosphere_type | `Thick Suitable for water-based life` | |
| [ ] | atmosphere_type | `Thick Sulphur dioxide` | |
| [ ] | atmosphere_type | `Thick Water` | |
| [ ] | atmosphere_type | `Thick Water-rich` | |
| [ ] | atmosphere_type | `Thin Ammonia` | |
| [ ] | atmosphere_type | `Thin Ammonia and Oxygen` | |
| [ ] | atmosphere_type | `Thin Ammonia-rich` | |
| [ ] | atmosphere_type | `Thin Argon` | |
| [ ] | atmosphere_type | `Thin Argon-rich` | |
| [ ] | atmosphere_type | `Thin Carbon dioxide` | |
| [ ] | atmosphere_type | `Thin Carbon dioxide-rich` | |
| [ ] | atmosphere_type | `Thin Helium` | |
| [ ] | atmosphere_type | `Thin Methane` | |
| [ ] | atmosphere_type | `Thin Methane-rich` | |
| [ ] | atmosphere_type | `Thin Neon` | |
| [ ] | atmosphere_type | `Thin Neon-rich` | |
| [ ] | atmosphere_type | `Thin Nitrogen` | |
| [ ] | atmosphere_type | `Thin Oxygen` | |
| [ ] | atmosphere_type | `Thin Sulphur dioxide` | |
| [ ] | atmosphere_type | `Thin Water` | |
| [ ] | atmosphere_type | `Thin Water-rich` | |
| [ ] | atmosphere_type | `Water` | |
| [ ] | atmosphere_type | `Water-rich` | |
| [ ] | luminosity | `I` | |
| [ ] | luminosity | `III` | |
| [ ] | luminosity | `IIIab` | |
| [ ] | luminosity | `IIIb` | |
| [ ] | luminosity | `IIab` | |
| [ ] | luminosity | `IV` | |
| [ ] | luminosity | `IVa` | |
| [ ] | luminosity | `IVab` | |
| [ ] | luminosity | `IVb` | |
| [ ] | luminosity | `Unknown` | |
| [ ] | luminosity | `V` | |
| [ ] | luminosity | `VI` | |
| [ ] | luminosity | `VII` | |
| [ ] | luminosity | `Va` | |
| [ ] | luminosity | `Vab` | |
| [ ] | luminosity | `Vb` | |
| [ ] | luminosity | `Vz` | |
| [ ] | genuses | `$Codex_Ent_Aleoids_Genus_Name;` | |
| [ ] | genuses | `$Codex_Ent_Bacterial_Genus_Name;` | |
| [ ] | genuses | `$Codex_Ent_Brancae_Name;` | |
| [ ] | genuses | `$Codex_Ent_Cactoid_Genus_Name;` | |
| [ ] | genuses | `$Codex_Ent_Clypeus_Genus_Name;` | |
| [ ] | genuses | `$Codex_Ent_Conchas_Genus_Name;` | |
| [ ] | genuses | `$Codex_Ent_Cone_Name;` | |
| [ ] | genuses | `$Codex_Ent_Electricae_Genus_Name;` | |
| [ ] | genuses | `$Codex_Ent_Fonticulus_Genus_Name;` | |
| [ ] | genuses | `$Codex_Ent_Fumerolas_Genus_Name;` | |
| [ ] | genuses | `$Codex_Ent_Fungoids_Genus_Name;` | |
| [ ] | genuses | `$Codex_Ent_Ground_Struct_Ice_Name;` | |
| [ ] | genuses | `$Codex_Ent_Osseus_Genus_Name;` | |
| [ ] | genuses | `$Codex_Ent_Recepta_Genus_Name;` | |
| [ ] | genuses | `$Codex_Ent_Shrubs_Genus_Name;` | |
| [ ] | genuses | `$Codex_Ent_Sphere_Name;` | |
| [ ] | genuses | `$Codex_Ent_Stratum_Genus_Name;` | |
| [ ] | genuses | `$Codex_Ent_Tube_Name;` | |
| [ ] | genuses | `$Codex_Ent_Tubus_Genus_Name;` | |
| [ ] | genuses | `$Codex_Ent_Tussocks_Genus_Name;` | |
| [ ] | genuses | `$Codex_Ent_Vents_Name;` | |
