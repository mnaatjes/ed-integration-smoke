---
title: "Spansh-to-ed-models Normalization HiTL Review"
tags: ["research", "normalization", "spansh", "ed-models", "hitl"]
created_at: "2026-12-19"
last_updated_at: "2026-12-19"
---

# Spansh-to-`ed-models` Normalization HiTL Review

- **Auto-matched fields:** 45
- **Unresolved (HiTL) fields:** 39
- **Categorical values requiring HiTL mapping:** 177

## 1. Auto-Matched Property Keys (Sanity Check)

| Scope | Spansh Key | `ed-models` Field | Models |
| --- | --- | --- | --- |
| system | `bodies` | `Bodies` (0.95) | DiscoveryScan |
| system | `bodyCount` | `BodyCount` (0.95) | FSSDiscoveryScan |
| system | `factions` | `Factions` (0.95) | CarrierJump, FSDJump, Location, RedeemVoucher |
| system | `name` | `name` (1.00) | PlanetaryBody, StarBody |
| system | `population` | `Population` (0.95) | CarrierJump, FSDJump, Location |
| system | `security` | `Security` (0.95) | Docked |
| star | `absoluteMagnitude` | `AbsoluteMagnitude` (0.95) | ScanStar |
| star | `ascendingNode` | `AscendingNode` (0.95) | ScanBaryCentre, ScanBody, ScanOther, ScanPlanet |
| star | `axialTilt` | `AxialTilt` (0.95) | ScanBody, ScanOther, ScanPlanet, ScanStar |
| star | `bodyId` | `BodyID` (0.95) | ApproachBody, ApproachSettlement, CarrierJump, CarrierJumpRequest |
| star | `luminosity` | `Luminosity` (0.95) | ScanStar |
| star | `meanAnomaly` | `MeanAnomaly` (0.95) | ScanBaryCentre, ScanBody, ScanOther, ScanPlanet |
| star | `name` | `name` (1.00) | PlanetaryBody, StarBody |
| star | `orbitalInclination` | `OrbitalInclination` (0.95) | ScanBaryCentre, ScanBody, ScanOther, ScanPlanet |
| star | `orbitalPeriod` | `OrbitalPeriod` (0.95) | ScanBaryCentre, ScanBody, ScanOther, ScanPlanet |
| star | `parents` | `Parents` (0.95) | ScanBody, ScanOther, ScanPlanet, ScanStar |
| star | `rings` | `Rings` (0.95) | ScanBody, ScanOther, ScanPlanet, ScanStar |
| star | `semiMajorAxis` | `SemiMajorAxis` (0.95) | ScanBaryCentre, ScanBody, ScanOther, ScanPlanet |
| star | `solarMasses` | `solar_masses` (0.95) | StarBody |
| star | `surfaceTemperature` | `surface_temperature_k` (0.97) | PlanetaryBody, StarBody |
| star | `type` | `Type` (0.95) | BuyDrones, ChangedBackpackItem, CollectCargo, CollectItems |
| planet | `ascendingNode` | `AscendingNode` (0.95) | ScanBaryCentre, ScanBody, ScanOther, ScanPlanet |
| planet | `atmosphereComposition` | `AtmosphereComposition` (0.95) | ScanPlanet |
| planet | `atmosphereType` | `AtmosphereType` (0.95) | ScanPlanet |
| planet | `axialTilt` | `AxialTilt` (0.95) | ScanBody, ScanOther, ScanPlanet, ScanStar |
| planet | `bodyId` | `BodyID` (0.95) | ApproachBody, ApproachSettlement, CarrierJump, CarrierJumpRequest |
| planet | `earthMasses` | `earth_masses` (0.95) | PlanetaryBody |
| planet | `gravity` | `Gravity` (0.95) | Status |
| planet | `isLandable` | `is_landable` (0.95) | PlanetaryBody |
| planet | `materials` | `Materials` (0.95) | ProspectedAsteroid, ScanPlanet, Synthesis, TechnologyBroker |
| planet | `meanAnomaly` | `MeanAnomaly` (0.95) | ScanBaryCentre, ScanBody, ScanOther, ScanPlanet |
| planet | `name` | `name` (1.00) | PlanetaryBody, StarBody |
| planet | `orbitalInclination` | `OrbitalInclination` (0.95) | ScanBaryCentre, ScanBody, ScanOther, ScanPlanet |
| planet | `orbitalPeriod` | `OrbitalPeriod` (0.95) | ScanBaryCentre, ScanBody, ScanOther, ScanPlanet |
| planet | `parents` | `Parents` (0.95) | ScanBody, ScanOther, ScanPlanet, ScanStar |
| planet | `radius` | `Radius` (0.95) | ScanPlanet, ScanStar |
| planet | `reserveLevel` | `ReserveLevel` (0.95) | ScanPlanet |
| planet | `rings` | `Rings` (0.95) | ScanBody, ScanOther, ScanPlanet, ScanStar |
| planet | `semiMajorAxis` | `SemiMajorAxis` (0.95) | ScanBaryCentre, ScanBody, ScanOther, ScanPlanet |
| planet | `signals` | `Signals` (0.95) | FSSBodySignals, SAASignalsFound |
| planet | `surfacePressure` | `SurfacePressure` (0.95) | ScanPlanet |
| planet | `surfaceTemperature` | `surface_temperature_k` (0.97) | PlanetaryBody, StarBody |
| planet | `type` | `Type` (0.95) | BuyDrones, ChangedBackpackItem, CollectCargo, CollectItems |
| signals | `genuses` | `Genuses` (0.95) | SAASignalsFound |
| signals | `signals` | `Signals` (0.95) | FSSBodySignals, SAASignalsFound |

## 2. Unresolved Property Keys (HiTL Required)

| Approved | Scope | Spansh Key | Primary (`ed-models`) | Secondary (`ed-models`) | LLM Suggestion |
| --- | --- | --- | --- | --- | --- |
| [ ] | system | `allegiance` | `Alliance` (0.89) | `SystemAllegiance` (0.77) | `SystemAllegiance` |
| [ ] | system | `controllingFaction` | `ControllingPower` (0.71) | `AwardingFaction` (0.67) | `SystemFaction` |
| [ ] | system | `coords` | `Credits` (0.61) | `Scooped` (0.61) | `StarPos` |
| [ ] | system | `date` | `Data` (0.75) | `Donated` (0.73) | `timestamp` |
| [ ] | system | `government` | `SystemGovernment` (0.77) | `StationGovernment` (0.74) | `SystemGovernment` |
| [ ] | system | `id64` | `ID` (0.67) | `FID` (0.57) | `SystemAddress` |
| [ ] | system | `primaryEconomy` | `SystemEconomy` (0.59) | `StationEconomy` (0.57) | `SystemEconomy` |
| [ ] | system | `secondaryEconomy` | `SystemSecondEconomy` (0.74) | `StationEconomy` (0.67) | `SystemSecondEconomy` |
| [ ] | system | `stations` | `IsStation` (0.82) | `OnStation` (0.82) | `N/A` (Spansh array) |
| [ ] | system | `timestamps` | `timestamp` (0.95) | `StarPos` (0.59) | `timestamp` |
| [ ] | star | `age` | `Age_MY` (0.75) | `Target` (0.67) | `Age_MY` |
| [ ] | star | `argOfPeriapsis` | `Periapsis` (0.78) | `CargoType_Localised` (0.56) | `Periapsis` |
| [ ] | star | `belts` | `Bodies` (0.55) | `Health` (0.55) | `Rings` |
| [ ] | star | `distanceToArrival` | `DistanceFromArrivalLS` (0.84) | `Distance` (0.64) | `DistanceFromArrivalLS` |
| [ ] | star | `id64` | `ID` (0.67) | `FID` (0.57) | `BodyID` / `SystemAddress` |
| [ ] | star | `mainStar` | `is_main_star` (0.85) | `Manifest` (0.62) | `is_main_star` |
| [ ] | star | `orbitalEccentricity` | `Eccentricity` (0.85) | `OrbitalPeriod` (0.62) | `Eccentricity` |
| [ ] | star | `rotationalPeriod` | `RotationPeriod` (0.93) | `OrbitalPeriod` (0.69) | `RotationPeriod` |
| [ ] | star | `rotationalPeriodTidallyLocked` | `RotationPeriod` (0.65) | `StationAllegiance` (0.56) | `TidalLock` |
| [ ] | star | `solarRadius` | `solar_radii` (0.86) | `Radius` (0.85) | `Radius` |
| [ ] | star | `spectralClass` | `StarClass` (0.73) | `PlanetClass` (0.67) | `StarType` / `StarClass` |
| [ ] | star | `stations` | `IsStation` (0.82) | `OnStation` (0.82) | `N/A` (Spansh array) |
| [ ] | star | `subType` | `Type` (0.73) | `SRVType` (0.71) | `StarType` |
| [ ] | star | `timestamps` | `timestamp` (0.95) | `StarPos` (0.59) | `timestamp` |
| [ ] | star | `updateTime` | `UpdateType` (0.80) | `PackTheme` (0.63) | `timestamp` |
| [ ] | planet | `argOfPeriapsis` | `Periapsis` (0.78) | `CargoType_Localised` (0.56) | `Periapsis` |
| [ ] | planet | `distanceToArrival` | `DistanceFromArrivalLS` (0.84) | `Distance` (0.64) | `DistanceFromArrivalLS` |
| [ ] | planet | `id64` | `ID` (0.67) | `FID` (0.57) | `BodyID` / `SystemAddress` |
| [ ] | planet | `orbitalEccentricity` | `Eccentricity` (0.85) | `OrbitalPeriod` (0.62) | `Eccentricity` |
| [ ] | planet | `rotationalPeriod` | `RotationPeriod` (0.93) | `OrbitalPeriod` (0.69) | `RotationPeriod` |
| [ ] | planet | `rotationalPeriodTidallyLocked` | `RotationPeriod` (0.65) | `StationAllegiance` (0.56) | `TidalLock` |
| [ ] | planet | `solidComposition` | `Composition` (0.81) | `AtmosphereComposition` (0.65) | `Composition` |
| [ ] | planet | `stations` | `IsStation` (0.82) | `OnStation` (0.82) | `N/A` (Spansh array) |
| [ ] | planet | `subType` | `Type` (0.73) | `SRVType` (0.71) | `PlanetClass` |
| [ ] | planet | `terraformingState` | `TerraformState` (0.90) | `StationState` (0.62) | `TerraformState` |
| [ ] | planet | `timestamps` | `timestamp` (0.95) | `StarPos` (0.59) | `timestamp` |
| [ ] | planet | `updateTime` | `UpdateType` (0.80) | `PackTheme` (0.63) | `timestamp` |
| [ ] | planet | `volcanismType` | `Volcanism` (0.82) | `volcanism` (0.82) | `Volcanism` |
| [ ] | signals | `updateTime` | `UpdateType` (0.80) | `PackTheme` (0.63) | `timestamp` |

## 3. Categorical Values (HiTL Required)

| Approved | Category | Spansh Value | Primary Suggestion | Secondary Suggestion | LLM Suggestion |
| --- | --- | --- | --- | --- | --- |
| [ ] | primary_star_type | `A (Blue-White super giant) Star` | `A` (0.90) | `A` | `A` (`StarType`) |
| [ ] | primary_star_type | `A (Blue-White) Star` | `A` (0.90) | `A` | `A` (`StarType`) |
| [ ] | primary_star_type | `B (Blue-White super giant) Star` | `B` (0.90) | `B` | `B` (`StarType`) |
| [ ] | primary_star_type | `B (Blue-White) Star` | `B` (0.90) | `B` | `B` (`StarType`) |
| [ ] | primary_star_type | `Black Hole` | `Black Hole` (0.50) | `-` | `H` (`StarType`) |
| [ ] | primary_star_type | `C Star` | `C Star` (0.50) | `-` | `C Star` |
| [ ] | primary_star_type | `CJ Star` | `CJ Star` (0.50) | `-` | `CJ Star` |
| [ ] | primary_star_type | `CN Star` | `CN Star` (0.50) | `-` | `CN Star` |
| [ ] | primary_star_type | `F (White super giant) Star` | `F` (0.90) | `F` | `F` (`StarType`) |
| [ ] | primary_star_type | `F (White) Star` | `F` (0.90) | `F` | `F` (`StarType`) |
| [ ] | primary_star_type | `G (White-Yellow super giant) Star` | `G` (0.90) | `G` | `G` (`StarType`) |
| [ ] | primary_star_type | `G (White-Yellow) Star` | `G` (0.90) | `G` | `G` (`StarType`) |
| [ ] | primary_star_type | `Herbig Ae/Be Star` | `Herbig Ae/Be Star` (0.50) | `-` | `AeBe` (`StarType`) |
| [ ] | primary_star_type | `K (Yellow-Orange giant) Star` | `K` (0.90) | `K` | `K` (`StarType`) |
| [ ] | primary_star_type | `K (Yellow-Orange) Star` | `K` (0.90) | `K` | `K` (`StarType`) |
| [ ] | primary_star_type | `L (Brown dwarf) Star` | `L` (0.90) | `L` | `L` (`StarType`) |
| [ ] | primary_star_type | `M (Red dwarf) Star` | `M` (0.90) | `M` | `M` (`StarType`) |
| [ ] | primary_star_type | `M (Red giant) Star` | `M` (0.90) | `M` | `M` (`StarType`) |
| [ ] | primary_star_type | `M (Red super giant) Star` | `M` (0.90) | `M` | `M` (`StarType`) |
| [ ] | primary_star_type | `MS-type Star` | `MS-type Star` (0.50) | `-` | `MS-type Star` |
| [ ] | primary_star_type | `Neutron Star` | `Neutron Star` (0.50) | `-` | `N` (`StarType`) |
| [ ] | primary_star_type | `O (Blue-White) Star` | `O` (0.90) | `O` | `O` (`StarType`) |
| [ ] | primary_star_type | `S-type Star` | `S-type Star` (0.50) | `-` | `S-type Star` |
| [ ] | primary_star_type | `Supermassive Black Hole` | `Supermassive Black Hole` (0.50) | `-` | `H` (`StarType`) |
| [ ] | primary_star_type | `T (Brown dwarf) Star` | `T` (0.90) | `T` | `T` (`StarType`) |
| [ ] | primary_star_type | `T Tauri Star` | `T Tauri Star` (0.50) | `-` | `TTS` (`StarType`) |
| [ ] | primary_star_type | `Unknown` | `Unknown` (0.50) | `-` | `Unknown` |
| [ ] | primary_star_type | `White Dwarf (D) Star` | `White Dwarf (D) Star` (0.50) | `-` | `D` (`StarType`) |
| [ ] | primary_star_type | `White Dwarf (DA) Star` | `White Dwarf (DA) Star` (0.50) | `-` | `DA` (`StarType`) |
| [ ] | primary_star_type | `White Dwarf (DAB) Star` | `White Dwarf (DAB) Star` (0.50) | `-` | `DAB` (`StarType`) |
| [ ] | primary_star_type | `White Dwarf (DAV) Star` | `White Dwarf (DAV) Star` (0.50) | `-` | `DAV` (`StarType`) |
| [ ] | primary_star_type | `White Dwarf (DAZ) Star` | `White Dwarf (DAZ) Star` (0.50) | `-` | `DAZ` (`StarType`) |
| [ ] | primary_star_type | `White Dwarf (DB) Star` | `White Dwarf (DB) Star` (0.50) | `-` | `DB` (`StarType`) |
| [ ] | primary_star_type | `White Dwarf (DBV) Star` | `White Dwarf (DBV) Star` (0.50) | `-` | `DBV` (`StarType`) |
| [ ] | primary_star_type | `White Dwarf (DBZ) Star` | `White Dwarf (DBZ) Star` (0.50) | `-` | `DBZ` (`StarType`) |
| [ ] | primary_star_type | `White Dwarf (DC) Star` | `White Dwarf (DC) Star` (0.50) | `-` | `DC` (`StarType`) |
| [ ] | primary_star_type | `White Dwarf (DCV) Star` | `White Dwarf (DCV) Star` (0.50) | `-` | `DCV` (`StarType`) |
| [ ] | primary_star_type | `White Dwarf (DQ) Star` | `White Dwarf (DQ) Star` (0.50) | `-` | `DQ` (`StarType`) |
| [ ] | primary_star_type | `Wolf-Rayet C Star` | `Wolf-Rayet C Star` (0.50) | `-` | `WC` (`StarType`) |
| [ ] | primary_star_type | `Wolf-Rayet N Star` | `Wolf-Rayet N Star` (0.50) | `-` | `WN` (`StarType`) |
| [ ] | primary_star_type | `Wolf-Rayet NC Star` | `Wolf-Rayet NC Star` (0.50) | `-` | `WNC` (`StarType`) |
| [ ] | primary_star_type | `Wolf-Rayet O Star` | `Wolf-Rayet O Star` (0.50) | `-` | `WO` (`StarType`) |
| [ ] | primary_star_type | `Wolf-Rayet Star` | `Wolf-Rayet Star` (0.50) | `-` | `WS` (`StarType`) |
| [ ] | primary_star_type | `Y (Brown dwarf) Star` | `Y` (0.90) | `Y` | `Y` (`StarType`) |
| [ ] | planet_class | `Ammonia world` | `Ammonia body` (0.85) | `Ammonia world` | `Ammonia body` |
| [ ] | planet_class | `Class I gas giant` | `Class I gas giant` (0.60) | `-` | `Class I gas giant` |
| [ ] | planet_class | `Class II gas giant` | `Class II gas giant` (0.60) | `-` | `Class II gas giant` |
| [ ] | planet_class | `Class III gas giant` | `Class III gas giant` (0.60) | `-` | `Class III gas giant` |
| [ ] | planet_class | `Class IV gas giant` | `Class IV gas giant` (0.60) | `-` | `Class IV gas giant` |
| [ ] | planet_class | `Class V gas giant` | `Class V gas giant` (0.60) | `-` | `Class V gas giant` |
| [ ] | planet_class | `Earth-like world` | `Earth-like body` (0.85) | `Earth-like world` | `Earth-like body` |
| [ ] | planet_class | `Gas giant with ammonia-based life` | `Gas giant with ammonia-based life` (0.60) | `-` | `Gas giant with ammonia-based life` |
| [ ] | planet_class | `Gas giant with water-based life` | `Gas giant with water-based life` (0.60) | `-` | `Gas giant with water-based life` |
| [ ] | planet_class | `Helium gas giant` | `Helium gas giant` (0.60) | `-` | `Helium gas giant` |
| [ ] | planet_class | `Helium-rich gas giant` | `Helium-rich gas giant` (0.60) | `-` | `Helium-rich gas giant` |
| [ ] | planet_class | `High metal content world` | `High metal content body` (0.85) | `High metal content world` | `High metal content body` |
| [ ] | planet_class | `Icy body` | `Icy body` (0.60) | `-` | `Icy body` |
| [ ] | planet_class | `Metal-rich body` | `Metal-rich body` (0.60) | `-` | `Metal-rich body` |
| [ ] | planet_class | `Rocky Ice world` | `Rocky Ice body` (0.85) | `Rocky Ice world` | `Rocky Ice body` |
| [ ] | planet_class | `Rocky body` | `Rocky body` (0.60) | `-` | `Rocky body` |
| [ ] | planet_class | `Unknown` | `Unknown` (0.60) | `-` | `Unknown` |
| [ ] | planet_class | `Water giant` | `Water giant` (0.60) | `-` | `Water giant` |
| [ ] | planet_class | `Water world` | `Water body` (0.85) | `Water world` | `Water body` |
| [ ] | atmosphere_type | `Ammonia` | `Ammonia` (0.60) | `Ammonia` | `Ammonia` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Ammonia and Oxygen` | `AmmoniaAndOxygen` (0.85) | `Ammonia and Oxygen` | `AmmoniaAndOxygen` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Ammonia-rich` | `AmmoniaRich` (0.85) | `Ammonia-rich` | `AmmoniaRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Argon` | `Argon` (0.60) | `Argon` | `Argon` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Argon-rich` | `ArgonRich` (0.85) | `Argon-rich` | `ArgonRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Carbon dioxide` | `CarbonDioxide` (0.85) | `Carbon dioxide` | `CarbonDioxide` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Carbon dioxide-rich` | `CarbonDioxideRich` (0.85) | `Carbon dioxide-rich` | `CarbonDioxideRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Helium` | `Helium` (0.60) | `Helium` | `Helium` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot Carbon dioxide` | `CarbonDioxide` (0.85) | `Carbon dioxide` | `CarbonDioxide` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot Carbon dioxide-rich` | `CarbonDioxideRich` (0.85) | `Carbon dioxide-rich` | `CarbonDioxideRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot Silicate vapour` | `SilicateVapour` (0.85) | `Silicate vapour` | `SilicateVapour` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot Sulphur dioxide` | `SulphurDioxide` (0.85) | `Sulphur dioxide` | `SulphurDioxide` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot Water` | `Water` (0.85) | `Water` | `Water` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot Water-rich` | `WaterRich` (0.85) | `Water-rich` | `WaterRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Ammonia` | `Ammonia` (0.85) | `Ammonia` | `Ammonia` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Ammonia-rich` | `AmmoniaRich` (0.85) | `Ammonia-rich` | `AmmoniaRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Argon` | `Argon` (0.85) | `Argon` | `Argon` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Argon-rich` | `ArgonRich` (0.85) | `Argon-rich` | `ArgonRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Carbon dioxide` | `CarbonDioxide` (0.85) | `Carbon dioxide` | `CarbonDioxide` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Carbon dioxide-rich` | `CarbonDioxideRich` (0.85) | `Carbon dioxide-rich` | `CarbonDioxideRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Metallic vapour` | `MetallicVapour` (0.85) | `Metallic vapour` | `MetallicVapour` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Methane` | `Methane` (0.85) | `Methane` | `Methane` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Methane-rich` | `MethaneRich` (0.85) | `Methane-rich` | `MethaneRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Nitrogen` | `Nitrogen` (0.85) | `Nitrogen` | `Nitrogen` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Silicate vapour` | `SilicateVapour` (0.85) | `Silicate vapour` | `SilicateVapour` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Sulphur dioxide` | `SulphurDioxide` (0.85) | `Sulphur dioxide` | `SulphurDioxide` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Water` | `Water` (0.85) | `Water` | `Water` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Water-rich` | `WaterRich` (0.85) | `Water-rich` | `WaterRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thin Carbon dioxide` | `CarbonDioxide` (0.85) | `Carbon dioxide` | `CarbonDioxide` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thin Metallic vapour` | `MetallicVapour` (0.85) | `Metallic vapour` | `MetallicVapour` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thin Silicate vapour` | `SilicateVapour` (0.85) | `Silicate vapour` | `SilicateVapour` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thin Sulphur dioxide` | `SulphurDioxide` (0.85) | `Sulphur dioxide` | `SulphurDioxide` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Methane` | `Methane` (0.60) | `Methane` | `Methane` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Methane-rich` | `MethaneRich` (0.85) | `Methane-rich` | `MethaneRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Neon-rich` | `NeonRich` (0.85) | `Neon-rich` | `NeonRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Nitrogen` | `Nitrogen` (0.60) | `Nitrogen` | `Nitrogen` (`AtmosphereType`) |
| [ ] | atmosphere_type | `No atmosphere` | `NoAtmosphere` (0.85) | `No atmosphere` | `NoAtmosphere` (`AtmosphereType`) |
| [ ] | atmosphere_type | `None` | `None` (0.60) | `None` | `None` / `""` |
| [ ] | atmosphere_type | `Oxygen` | `Oxygen` (0.60) | `Oxygen` | `Oxygen` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Suitable for water-based life` | `SuitableForWaterBasedLife` (0.85) | `Suitable for water-based life` | `SuitableForWaterBasedLife` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Sulphur dioxide` | `SulphurDioxide` (0.85) | `Sulphur dioxide` | `SulphurDioxide` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Ammonia` | `Ammonia` (0.85) | `Ammonia` | `Ammonia` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Ammonia and Oxygen` | `AmmoniaAndOxygen` (0.85) | `Ammonia and Oxygen` | `AmmoniaAndOxygen` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Ammonia-rich` | `AmmoniaRich` (0.85) | `Ammonia-rich` | `AmmoniaRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Argon` | `Argon` (0.85) | `Argon` | `Argon` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Argon-rich` | `ArgonRich` (0.85) | `Argon-rich` | `ArgonRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Carbon dioxide` | `CarbonDioxide` (0.85) | `Carbon dioxide` | `CarbonDioxide` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Carbon dioxide-rich` | `CarbonDioxideRich` (0.85) | `Carbon dioxide-rich` | `CarbonDioxideRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Helium` | `Helium` (0.85) | `Helium` | `Helium` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Methane` | `Methane` (0.85) | `Methane` | `Methane` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Methane-rich` | `MethaneRich` (0.85) | `Methane-rich` | `MethaneRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Nitrogen` | `Nitrogen` (0.85) | `Nitrogen` | `Nitrogen` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick No atmosphere` | `NoAtmosphere` (0.85) | `No atmosphere` | `NoAtmosphere` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Suitable for water-based life` | `SuitableForWaterBasedLife` (0.85) | `Suitable for water-based life` | `SuitableForWaterBasedLife` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Sulphur dioxide` | `SulphurDioxide` (0.85) | `Sulphur dioxide` | `SulphurDioxide` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Water` | `Water` (0.85) | `Water` | `Water` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Water-rich` | `WaterRich` (0.85) | `Water-rich` | `WaterRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Ammonia` | `Ammonia` (0.85) | `Ammonia` | `Ammonia` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Ammonia and Oxygen` | `AmmoniaAndOxygen` (0.85) | `Ammonia and Oxygen` | `AmmoniaAndOxygen` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Ammonia-rich` | `AmmoniaRich` (0.85) | `Ammonia-rich` | `AmmoniaRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Argon` | `Argon` (0.85) | `Argon` | `Argon` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Argon-rich` | `ArgonRich` (0.85) | `Argon-rich` | `ArgonRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Carbon dioxide` | `CarbonDioxide` (0.85) | `Carbon dioxide` | `CarbonDioxide` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Carbon dioxide-rich` | `CarbonDioxideRich` (0.85) | `Carbon dioxide-rich` | `CarbonDioxideRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Helium` | `Helium` (0.85) | `Helium` | `Helium` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Methane` | `Methane` (0.85) | `Methane` | `Methane` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Methane-rich` | `MethaneRich` (0.85) | `Methane-rich` | `MethaneRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Neon` | `Neon` (0.85) | `Neon` | `Neon` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Neon-rich` | `NeonRich` (0.85) | `Neon-rich` | `NeonRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Nitrogen` | `Nitrogen` (0.85) | `Nitrogen` | `Nitrogen` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Oxygen` | `Oxygen` (0.85) | `Oxygen` | `Oxygen` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Sulphur dioxide` | `SulphurDioxide` (0.85) | `Sulphur dioxide` | `SulphurDioxide` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Water` | `Water` (0.85) | `Water` | `Water` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Water-rich` | `WaterRich` (0.85) | `Water-rich` | `WaterRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Water` | `Water` (0.60) | `Water` | `Water` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Water-rich` | `WaterRich` (0.85) | `Water-rich` | `WaterRich` (`AtmosphereType`) |
| [ ] | luminosity | `I` | `I` (0.50) | `-` | `I` (preserve for `Luminosity`) |
| [ ] | luminosity | `III` | `III` (0.50) | `-` | `III` (preserve for `Luminosity`) |
| [ ] | luminosity | `IIIab` | `IIIab` (0.50) | `-` | `IIIab` (preserve for `Luminosity`) |
| [ ] | luminosity | `IIIb` | `IIIb` (0.50) | `-` | `IIIb` (preserve for `Luminosity`) |
| [ ] | luminosity | `IIab` | `IIab` (0.50) | `-` | `IIab` (preserve for `Luminosity`) |
| [ ] | luminosity | `IV` | `IV` (0.50) | `-` | `IV` (preserve for `Luminosity`) |
| [ ] | luminosity | `IVa` | `IVa` (0.50) | `-` | `IVa` (preserve for `Luminosity`) |
| [ ] | luminosity | `IVab` | `IVab` (0.50) | `-` | `IVab` (preserve for `Luminosity`) |
| [ ] | luminosity | `IVb` | `IVb` (0.50) | `-` | `IVb` (preserve for `Luminosity`) |
| [ ] | luminosity | `Unknown` | `Unknown` (0.50) | `-` | `Unknown` (preserve for `Luminosity`) |
| [ ] | luminosity | `V` | `V` (0.50) | `-` | `V` (preserve for `Luminosity`) |
| [ ] | luminosity | `VI` | `VI` (0.50) | `-` | `VI` (preserve for `Luminosity`) |
| [ ] | luminosity | `VII` | `VII` (0.50) | `-` | `VII` (preserve for `Luminosity`) |
| [ ] | luminosity | `Va` | `Va` (0.50) | `-` | `Va` (preserve for `Luminosity`) |
| [ ] | luminosity | `Vab` | `Vab` (0.50) | `-` | `Vab` (preserve for `Luminosity`) |
| [ ] | luminosity | `Vb` | `Vb` (0.50) | `-` | `Vb` (preserve for `Luminosity`) |
| [ ] | luminosity | `Vz` | `Vz` (0.50) | `-` | `Vz` (preserve for `Luminosity`) |
| [ ] | genuses | `$Codex_Ent_Aleoids_Genus_Name;` | `$Codex_Ent_Aleoids_Genus_Name;` (1.00) | `Aleoids` | `$Codex_Ent_Aleoids_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Bacterial_Genus_Name;` | `$Codex_Ent_Bacterial_Genus_Name;` (1.00) | `Bacterial` | `$Codex_Ent_Bacterial_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Brancae_Name;` | `$Codex_Ent_Brancae_Name;` (1.00) | `Brancae` | `$Codex_Ent_Brancae_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Cactoid_Genus_Name;` | `$Codex_Ent_Cactoid_Genus_Name;` (1.00) | `Cactoid` | `$Codex_Ent_Cactoid_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Clypeus_Genus_Name;` | `$Codex_Ent_Clypeus_Genus_Name;` (1.00) | `Clypeus` | `$Codex_Ent_Clypeus_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Conchas_Genus_Name;` | `$Codex_Ent_Conchas_Genus_Name;` (1.00) | `Conchas` | `$Codex_Ent_Conchas_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Cone_Name;` | `$Codex_Ent_Cone_Name;` (1.00) | `Cone` | `$Codex_Ent_Cone_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Electricae_Genus_Name;` | `$Codex_Ent_Electricae_Genus_Name;` (1.00) | `Electricae` | `$Codex_Ent_Electricae_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Fonticulus_Genus_Name;` | `$Codex_Ent_Fonticulus_Genus_Name;` (1.00) | `Fonticulus` | `$Codex_Ent_Fonticulus_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Fumerolas_Genus_Name;` | `$Codex_Ent_Fumerolas_Genus_Name;` (1.00) | `Fumerolas` | `$Codex_Ent_Fumerolas_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Fungoids_Genus_Name;` | `$Codex_Ent_Fungoids_Genus_Name;` (1.00) | `Fungoids` | `$Codex_Ent_Fungoids_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Ground_Struct_Ice_Name;` | `$Codex_Ent_Ground_Struct_Ice_Name;` (1.00) | `Ground Struct Ice` | `$Codex_Ent_Ground_Struct_Ice_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Osseus_Genus_Name;` | `$Codex_Ent_Osseus_Genus_Name;` (1.00) | `Osseus` | `$Codex_Ent_Osseus_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Recepta_Genus_Name;` | `$Codex_Ent_Recepta_Genus_Name;` (1.00) | `Recepta` | `$Codex_Ent_Recepta_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Shrubs_Genus_Name;` | `$Codex_Ent_Shrubs_Genus_Name;` (1.00) | `Shrubs` | `$Codex_Ent_Shrubs_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Sphere_Name;` | `$Codex_Ent_Sphere_Name;` (1.00) | `Sphere` | `$Codex_Ent_Sphere_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Stratum_Genus_Name;` | `$Codex_Ent_Stratum_Genus_Name;` (1.00) | `Stratum` | `$Codex_Ent_Stratum_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Tube_Name;` | `$Codex_Ent_Tube_Name;` (1.00) | `Tube` | `$Codex_Ent_Tube_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Tubus_Genus_Name;` | `$Codex_Ent_Tubus_Genus_Name;` (1.00) | `Tubus` | `$Codex_Ent_Tubus_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Tussocks_Genus_Name;` | `$Codex_Ent_Tussocks_Genus_Name;` (1.00) | `Tussocks` | `$Codex_Ent_Tussocks_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Vents_Name;` | `$Codex_Ent_Vents_Name;` (1.00) | `Vents` | `$Codex_Ent_Vents_Name;` (preserve for `Genus`) |
