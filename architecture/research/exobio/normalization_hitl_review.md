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

| Approved | Scope | Spansh Key | Spansh Type | Primary (`ed-models`) | Secondary (`ed-models`) | LLM Suggestion |
| --- | --- | --- | --- | --- | --- | --- |
| [ ] | system | `allegiance` | `None | str` | `Alliance` (0.89) | `SystemAllegiance` (0.77) | `SystemAllegiance` (`str`) |
| [ ] | system | `controllingFaction` | `dict` | `ControllingPower` (0.71) | `AwardingFaction` (0.67) | `SystemFaction` (`dict`) |
| [ ] | system | `coords` | `dict` | `Credits` (0.61) | `Scooped` (0.61) | `StarPos` (`dict` -> `[x, y, z]`) |
| [ ] | system | `date` | `str` | `Data` (0.75) | `Donated` (0.73) | `timestamp` (`str`) |
| [ ] | system | `government` | `str` | `SystemGovernment` (0.77) | `StationGovernment` (0.74) | `SystemGovernment` (`str`) |
| [ ] | system | `id64` | `int` | `ID` (0.67) | `FID` (0.57) | `SystemAddress` (`int`) |
| [ ] | system | `primaryEconomy` | `str` | `SystemEconomy` (0.59) | `StationEconomy` (0.57) | `SystemEconomy` (`str`) |
| [ ] | system | `secondaryEconomy` | `str` | `SystemSecondEconomy` (0.74) | `StationEconomy` (0.67) | `SystemSecondEconomy` (`str`) |
| [ ] | system | `stations` | `list` | `IsStation` (0.82) | `OnStation` (0.82) | `N/A` (Spansh `list[dict]`) |
| [ ] | system | `timestamps` | `dict` | `timestamp` (0.95) | `StarPos` (0.59) | `timestamp` (`dict`) |
| [ ] | star | `age` | `int` | `Age_MY` (0.75) | `Target` (0.67) | `Age_MY` (`int`) |
| [ ] | star | `argOfPeriapsis` | `float` | `Periapsis` (0.78) | `CargoType_Localised` (0.56) | `Periapsis` (`float`) |
| [ ] | star | `belts` | `list` | `Bodies` (0.55) | `Health` (0.55) | `Rings` (`list[dict]`) |
| [ ] | star | `distanceToArrival` | `float` | `DistanceFromArrivalLS` (0.84) | `Distance` (0.64) | `DistanceFromArrivalLS` (`float`) |
| [ ] | star | `id64` | `int` | `ID` (0.67) | `FID` (0.57) | `BodyID` / `SystemAddress` (`int`) |
| [ ] | star | `mainStar` | `bool` | `is_main_star` (0.85) | `Manifest` (0.62) | `is_main_star` (`bool`) |
| [ ] | star | `orbitalEccentricity` | `float` | `Eccentricity` (0.85) | `OrbitalPeriod` (0.62) | `Eccentricity` (`float`) |
| [ ] | star | `rotationalPeriod` | `float` | `RotationPeriod` (0.93) | `OrbitalPeriod` (0.69) | `RotationPeriod` (`float`) |
| [ ] | star | `rotationalPeriodTidallyLocked` | `bool` | `RotationPeriod` (0.65) | `StationAllegiance` (0.56) | `TidalLock` (`bool`) |
| [ ] | star | `solarRadius` | `float` | `solar_radii` (0.86) | `Radius` (0.85) | `Radius` (`float`) |
| [ ] | star | `spectralClass` | `None | str` | `StarClass` (0.73) | `PlanetClass` (0.67) | `StarType` / `StarClass` (`str`) |
| [ ] | star | `stations` | `list` | `IsStation` (0.82) | `OnStation` (0.82) | `N/A` (Spansh `list[dict]`) |
| [ ] | star | `subType` | `str` | `Type` (0.73) | `SRVType` (0.71) | `StarType` (`str`) |
| [ ] | star | `timestamps` | `dict` | `timestamp` (0.95) | `StarPos` (0.59) | `timestamp` (`dict`) |
| [ ] | star | `updateTime` | `str` | `UpdateType` (0.80) | `PackTheme` (0.63) | `timestamp` (`str`) |
| [ ] | planet | `argOfPeriapsis` | `float` | `Periapsis` (0.78) | `CargoType_Localised` (0.56) | `Periapsis` (`float`) |
| [ ] | planet | `distanceToArrival` | `float` | `DistanceFromArrivalLS` (0.84) | `Distance` (0.64) | `DistanceFromArrivalLS` (`float`) |
| [ ] | planet | `id64` | `int` | `ID` (0.67) | `FID` (0.57) | `BodyID` / `SystemAddress` (`int`) |
| [ ] | planet | `orbitalEccentricity` | `float` | `Eccentricity` (0.85) | `OrbitalPeriod` (0.62) | `Eccentricity` (`float`) |
| [ ] | planet | `rotationalPeriod` | `float` | `RotationPeriod` (0.93) | `OrbitalPeriod` (0.69) | `RotationPeriod` (`float`) |
| [ ] | planet | `rotationalPeriodTidallyLocked` | `bool` | `RotationPeriod` (0.65) | `StationAllegiance` (0.56) | `TidalLock` (`bool`) |
| [ ] | planet | `solidComposition` | `dict` | `Composition` (0.81) | `AtmosphereComposition` (0.65) | `Composition` (`dict`) |
| [ ] | planet | `stations` | `list` | `IsStation` (0.82) | `OnStation` (0.82) | `N/A` (Spansh `list[dict]`) |
| [ ] | planet | `subType` | `str` | `Type` (0.73) | `SRVType` (0.71) | `PlanetClass` (`str`) |
| [ ] | planet | `terraformingState` | `str` | `TerraformState` (0.90) | `StationState` (0.62) | `TerraformState` (`str`) |
| [ ] | planet | `timestamps` | `dict` | `timestamp` (0.95) | `StarPos` (0.59) | `timestamp` (`dict`) |
| [ ] | planet | `updateTime` | `str` | `UpdateType` (0.80) | `PackTheme` (0.63) | `timestamp` (`str`) |
| [ ] | planet | `volcanismType` | `str` | `Volcanism` (0.82) | `volcanism` (0.82) | `Volcanism` (`str`) |
| [ ] | signals | `updateTime` | `str` | `UpdateType` (0.80) | `PackTheme` (0.63) | `timestamp` (`str`) |

## 3. Categorical Values (HiTL Required)

| Approved | Category | Spansh Value | Spansh Type | Primary Suggestion | Secondary Suggestion | LLM Suggestion |
| --- | --- | --- | --- | --- | --- | --- |
| [ ] | primary_star_type | `A (Blue-White super giant) Star` | `str` | `A` (0.90) | `A` | `A` (`StarType`) |
| [ ] | primary_star_type | `A (Blue-White) Star` | `str` | `A` (0.90) | `A` | `A` (`StarType`) |
| [ ] | primary_star_type | `B (Blue-White super giant) Star` | `str` | `B` (0.90) | `B` | `B` (`StarType`) |
| [ ] | primary_star_type | `B (Blue-White) Star` | `str` | `B` (0.90) | `B` | `B` (`StarType`) |
| [ ] | primary_star_type | `Black Hole` | `str` | `Black Hole` (0.50) | `-` | `H` (`StarType`) |
| [ ] | primary_star_type | `C Star` | `str` | `C Star` (0.50) | `-` | `C Star` |
| [ ] | primary_star_type | `CJ Star` | `str` | `CJ Star` (0.50) | `-` | `CJ Star` |
| [ ] | primary_star_type | `CN Star` | `str` | `CN Star` (0.50) | `-` | `CN Star` |
| [ ] | primary_star_type | `F (White super giant) Star` | `str` | `F` (0.90) | `F` | `F` (`StarType`) |
| [ ] | primary_star_type | `F (White) Star` | `str` | `F` (0.90) | `F` | `F` (`StarType`) |
| [ ] | primary_star_type | `G (White-Yellow super giant) Star` | `str` | `G` (0.90) | `G` | `G` (`StarType`) |
| [ ] | primary_star_type | `G (White-Yellow) Star` | `str` | `G` (0.90) | `G` | `G` (`StarType`) |
| [ ] | primary_star_type | `Herbig Ae/Be Star` | `str` | `Herbig Ae/Be Star` (0.50) | `-` | `AeBe` (`StarType`) |
| [ ] | primary_star_type | `K (Yellow-Orange giant) Star` | `str` | `K` (0.90) | `K` | `K` (`StarType`) |
| [ ] | primary_star_type | `K (Yellow-Orange) Star` | `str` | `K` (0.90) | `K` | `K` (`StarType`) |
| [ ] | primary_star_type | `L (Brown dwarf) Star` | `str` | `L` (0.90) | `L` | `L` (`StarType`) |
| [ ] | primary_star_type | `M (Red dwarf) Star` | `str` | `M` (0.90) | `M` | `M` (`StarType`) |
| [ ] | primary_star_type | `M (Red giant) Star` | `str` | `M` (0.90) | `M` | `M` (`StarType`) |
| [ ] | primary_star_type | `M (Red super giant) Star` | `str` | `M` (0.90) | `M` | `M` (`StarType`) |
| [ ] | primary_star_type | `MS-type Star` | `str` | `MS-type Star` (0.50) | `-` | `MS-type Star` |
| [ ] | primary_star_type | `Neutron Star` | `str` | `Neutron Star` (0.50) | `-` | `N` (`StarType`) |
| [ ] | primary_star_type | `O (Blue-White) Star` | `str` | `O` (0.90) | `O` | `O` (`StarType`) |
| [ ] | primary_star_type | `S-type Star` | `str` | `S-type Star` (0.50) | `-` | `S-type Star` |
| [ ] | primary_star_type | `Supermassive Black Hole` | `str` | `Supermassive Black Hole` (0.50) | `-` | `H` (`StarType`) |
| [ ] | primary_star_type | `T (Brown dwarf) Star` | `str` | `T` (0.90) | `T` | `T` (`StarType`) |
| [ ] | primary_star_type | `T Tauri Star` | `str` | `T Tauri Star` (0.50) | `-` | `TTS` (`StarType`) |
| [ ] | primary_star_type | `Unknown` | `str` | `Unknown` (0.50) | `-` | `Unknown` |
| [ ] | primary_star_type | `White Dwarf (D) Star` | `str` | `White Dwarf (D) Star` (0.50) | `-` | `D` (`StarType`) |
| [ ] | primary_star_type | `White Dwarf (DA) Star` | `str` | `White Dwarf (DA) Star` (0.50) | `-` | `DA` (`StarType`) |
| [ ] | primary_star_type | `White Dwarf (DAB) Star` | `str` | `White Dwarf (DAB) Star` (0.50) | `-` | `DAB` (`StarType`) |
| [ ] | primary_star_type | `White Dwarf (DAV) Star` | `str` | `White Dwarf (DAV) Star` (0.50) | `-` | `DAV` (`StarType`) |
| [ ] | primary_star_type | `White Dwarf (DAZ) Star` | `str` | `White Dwarf (DAZ) Star` (0.50) | `-` | `DAZ` (`StarType`) |
| [ ] | primary_star_type | `White Dwarf (DB) Star` | `str` | `White Dwarf (DB) Star` (0.50) | `-` | `DB` (`StarType`) |
| [ ] | primary_star_type | `White Dwarf (DBV) Star` | `str` | `White Dwarf (DBV) Star` (0.50) | `-` | `DBV` (`StarType`) |
| [ ] | primary_star_type | `White Dwarf (DBZ) Star` | `str` | `White Dwarf (DBZ) Star` (0.50) | `-` | `DBZ` (`StarType`) |
| [ ] | primary_star_type | `White Dwarf (DC) Star` | `str` | `White Dwarf (DC) Star` (0.50) | `-` | `DC` (`StarType`) |
| [ ] | primary_star_type | `White Dwarf (DCV) Star` | `str` | `White Dwarf (DCV) Star` (0.50) | `-` | `DCV` (`StarType`) |
| [ ] | primary_star_type | `White Dwarf (DQ) Star` | `str` | `White Dwarf (DQ) Star` (0.50) | `-` | `DQ` (`StarType`) |
| [ ] | primary_star_type | `Wolf-Rayet C Star` | `str` | `Wolf-Rayet C Star` (0.50) | `-` | `WC` (`StarType`) |
| [ ] | primary_star_type | `Wolf-Rayet N Star` | `str` | `Wolf-Rayet N Star` (0.50) | `-` | `WN` (`StarType`) |
| [ ] | primary_star_type | `Wolf-Rayet NC Star` | `str` | `Wolf-Rayet NC Star` (0.50) | `-` | `WNC` (`StarType`) |
| [ ] | primary_star_type | `Wolf-Rayet O Star` | `str` | `Wolf-Rayet O Star` (0.50) | `-` | `WO` (`StarType`) |
| [ ] | primary_star_type | `Wolf-Rayet Star` | `str` | `Wolf-Rayet Star` (0.50) | `-` | `WS` (`StarType`) |
| [ ] | primary_star_type | `Y (Brown dwarf) Star` | `str` | `Y` (0.90) | `Y` | `Y` (`StarType`) |
| [ ] | planet_class | `Ammonia world` | `str` | `Ammonia body` (0.85) | `Ammonia world` | `Ammonia body` |
| [ ] | planet_class | `Class I gas giant` | `str` | `Class I gas giant` (0.60) | `-` | `Class I gas giant` |
| [ ] | planet_class | `Class II gas giant` | `str` | `Class II gas giant` (0.60) | `-` | `Class II gas giant` |
| [ ] | planet_class | `Class III gas giant` | `str` | `Class III gas giant` (0.60) | `-` | `Class III gas giant` |
| [ ] | planet_class | `Class IV gas giant` | `str` | `Class IV gas giant` (0.60) | `-` | `Class IV gas giant` |
| [ ] | planet_class | `Class V gas giant` | `str` | `Class V gas giant` (0.60) | `-` | `Class V gas giant` |
| [ ] | planet_class | `Earth-like world` | `str` | `Earth-like body` (0.85) | `Earth-like world` | `Earth-like body` |
| [ ] | planet_class | `Gas giant with ammonia-based life` | `str` | `Gas giant with ammonia-based life` (0.60) | `-` | `Gas giant with ammonia-based life` |
| [ ] | planet_class | `Gas giant with water-based life` | `str` | `Gas giant with water-based life` (0.60) | `-` | `Gas giant with water-based life` |
| [ ] | planet_class | `Helium gas giant` | `str` | `Helium gas giant` (0.60) | `-` | `Helium gas giant` |
| [ ] | planet_class | `Helium-rich gas giant` | `str` | `Helium-rich gas giant` (0.60) | `-` | `Helium-rich gas giant` |
| [ ] | planet_class | `High metal content world` | `str` | `High metal content body` (0.85) | `High metal content world` | `High metal content body` |
| [ ] | planet_class | `Icy body` | `str` | `Icy body` (0.60) | `-` | `Icy body` |
| [ ] | planet_class | `Metal-rich body` | `str` | `Metal-rich body` (0.60) | `-` | `Metal-rich body` |
| [ ] | planet_class | `Rocky Ice world` | `str` | `Rocky Ice body` (0.85) | `Rocky Ice world` | `Rocky Ice body` |
| [ ] | planet_class | `Rocky body` | `str` | `Rocky body` (0.60) | `-` | `Rocky body` |
| [ ] | planet_class | `Unknown` | `str` | `Unknown` (0.60) | `-` | `Unknown` |
| [ ] | planet_class | `Water giant` | `str` | `Water giant` (0.60) | `-` | `Water giant` |
| [ ] | planet_class | `Water world` | `str` | `Water body` (0.85) | `Water world` | `Water body` |
| [ ] | atmosphere_type | `Ammonia` | `str` | `Ammonia` (0.60) | `Ammonia` | `Ammonia` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Ammonia and Oxygen` | `str` | `AmmoniaAndOxygen` (0.85) | `Ammonia and Oxygen` | `AmmoniaAndOxygen` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Ammonia-rich` | `str` | `AmmoniaRich` (0.85) | `Ammonia-rich` | `AmmoniaRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Argon` | `str` | `Argon` (0.60) | `Argon` | `Argon` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Argon-rich` | `str` | `ArgonRich` (0.85) | `Argon-rich` | `ArgonRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Carbon dioxide` | `str` | `CarbonDioxide` (0.85) | `Carbon dioxide` | `CarbonDioxide` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Carbon dioxide-rich` | `str` | `CarbonDioxideRich` (0.85) | `Carbon dioxide-rich` | `CarbonDioxideRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Helium` | `str` | `Helium` (0.60) | `Helium` | `Helium` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot Carbon dioxide` | `str` | `CarbonDioxide` (0.85) | `Carbon dioxide` | `CarbonDioxide` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot Carbon dioxide-rich` | `str` | `CarbonDioxideRich` (0.85) | `Carbon dioxide-rich` | `CarbonDioxideRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot Silicate vapour` | `str` | `SilicateVapour` (0.85) | `Silicate vapour` | `SilicateVapour` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot Sulphur dioxide` | `str` | `SulphurDioxide` (0.85) | `Sulphur dioxide` | `SulphurDioxide` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot Water` | `str` | `Water` (0.85) | `Water` | `Water` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot Water-rich` | `str` | `WaterRich` (0.85) | `Water-rich` | `WaterRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Ammonia` | `str` | `Ammonia` (0.85) | `Ammonia` | `Ammonia` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Ammonia-rich` | `str` | `AmmoniaRich` (0.85) | `Ammonia-rich` | `AmmoniaRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Argon` | `str` | `Argon` (0.85) | `Argon` | `Argon` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Argon-rich` | `str` | `ArgonRich` (0.85) | `Argon-rich` | `ArgonRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Carbon dioxide` | `str` | `CarbonDioxide` (0.85) | `Carbon dioxide` | `CarbonDioxide` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Carbon dioxide-rich` | `str` | `CarbonDioxideRich` (0.85) | `Carbon dioxide-rich` | `CarbonDioxideRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Metallic vapour` | `str` | `MetallicVapour` (0.85) | `Metallic vapour` | `MetallicVapour` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Methane` | `str` | `Methane` (0.85) | `Methane` | `Methane` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Methane-rich` | `str` | `MethaneRich` (0.85) | `Methane-rich` | `MethaneRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Nitrogen` | `str` | `Nitrogen` (0.85) | `Nitrogen` | `Nitrogen` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Silicate vapour` | `str` | `SilicateVapour` (0.85) | `Silicate vapour` | `SilicateVapour` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Sulphur dioxide` | `str` | `SulphurDioxide` (0.85) | `Sulphur dioxide` | `SulphurDioxide` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Water` | `str` | `Water` (0.85) | `Water` | `Water` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thick Water-rich` | `str` | `WaterRich` (0.85) | `Water-rich` | `WaterRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thin Carbon dioxide` | `str` | `CarbonDioxide` (0.85) | `Carbon dioxide` | `CarbonDioxide` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thin Metallic vapour` | `str` | `MetallicVapour` (0.85) | `Metallic vapour` | `MetallicVapour` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thin Silicate vapour` | `str` | `SilicateVapour` (0.85) | `Silicate vapour` | `SilicateVapour` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Hot thin Sulphur dioxide` | `str` | `SulphurDioxide` (0.85) | `Sulphur dioxide` | `SulphurDioxide` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Methane` | `str` | `Methane` (0.60) | `Methane` | `Methane` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Methane-rich` | `str` | `MethaneRich` (0.85) | `Methane-rich` | `MethaneRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Neon-rich` | `str` | `NeonRich` (0.85) | `Neon-rich` | `NeonRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Nitrogen` | `str` | `Nitrogen` (0.60) | `Nitrogen` | `Nitrogen` (`AtmosphereType`) |
| [ ] | atmosphere_type | `No atmosphere` | `str` | `NoAtmosphere` (0.85) | `No atmosphere` | `NoAtmosphere` (`AtmosphereType`) |
| [ ] | atmosphere_type | `None` | `str` | `None` (0.60) | `None` | `None` / `""` |
| [ ] | atmosphere_type | `Oxygen` | `str` | `Oxygen` (0.60) | `Oxygen` | `Oxygen` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Suitable for water-based life` | `str` | `SuitableForWaterBasedLife` (0.85) | `Suitable for water-based life` | `SuitableForWaterBasedLife` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Sulphur dioxide` | `str` | `SulphurDioxide` (0.85) | `Sulphur dioxide` | `SulphurDioxide` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Ammonia` | `str` | `Ammonia` (0.85) | `Ammonia` | `Ammonia` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Ammonia and Oxygen` | `str` | `AmmoniaAndOxygen` (0.85) | `Ammonia and Oxygen` | `AmmoniaAndOxygen` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Ammonia-rich` | `str` | `AmmoniaRich` (0.85) | `Ammonia-rich` | `AmmoniaRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Argon` | `str` | `Argon` (0.85) | `Argon` | `Argon` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Argon-rich` | `str` | `ArgonRich` (0.85) | `Argon-rich` | `ArgonRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Carbon dioxide` | `str` | `CarbonDioxide` (0.85) | `Carbon dioxide` | `CarbonDioxide` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Carbon dioxide-rich` | `str` | `CarbonDioxideRich` (0.85) | `Carbon dioxide-rich` | `CarbonDioxideRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Helium` | `str` | `Helium` (0.85) | `Helium` | `Helium` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Methane` | `str` | `Methane` (0.85) | `Methane` | `Methane` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Methane-rich` | `str` | `MethaneRich` (0.85) | `Methane-rich` | `MethaneRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Nitrogen` | `str` | `Nitrogen` (0.85) | `Nitrogen` | `Nitrogen` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick No atmosphere` | `str` | `NoAtmosphere` (0.85) | `No atmosphere` | `NoAtmosphere` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Suitable for water-based life` | `str` | `SuitableForWaterBasedLife` (0.85) | `Suitable for water-based life` | `SuitableForWaterBasedLife` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Sulphur dioxide` | `str` | `SulphurDioxide` (0.85) | `Sulphur dioxide` | `SulphurDioxide` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Water` | `str` | `Water` (0.85) | `Water` | `Water` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thick Water-rich` | `str` | `WaterRich` (0.85) | `Water-rich` | `WaterRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Ammonia` | `str` | `Ammonia` (0.85) | `Ammonia` | `Ammonia` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Ammonia and Oxygen` | `str` | `AmmoniaAndOxygen` (0.85) | `Ammonia and Oxygen` | `AmmoniaAndOxygen` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Ammonia-rich` | `str` | `AmmoniaRich` (0.85) | `Ammonia-rich` | `AmmoniaRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Argon` | `str` | `Argon` (0.85) | `Argon` | `Argon` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Argon-rich` | `str` | `ArgonRich` (0.85) | `Argon-rich` | `ArgonRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Carbon dioxide` | `str` | `CarbonDioxide` (0.85) | `Carbon dioxide` | `CarbonDioxide` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Carbon dioxide-rich` | `str` | `CarbonDioxideRich` (0.85) | `Carbon dioxide-rich` | `CarbonDioxideRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Helium` | `str` | `Helium` (0.85) | `Helium` | `Helium` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Methane` | `str` | `Methane` (0.85) | `Methane` | `Methane` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Methane-rich` | `str` | `MethaneRich` (0.85) | `Methane-rich` | `MethaneRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Neon` | `str` | `Neon` (0.85) | `Neon` | `Neon` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Neon-rich` | `str` | `NeonRich` (0.85) | `Neon-rich` | `NeonRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Nitrogen` | `str` | `Nitrogen` (0.85) | `Nitrogen` | `Nitrogen` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Oxygen` | `str` | `Oxygen` (0.85) | `Oxygen` | `Oxygen` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Sulphur dioxide` | `str` | `SulphurDioxide` (0.85) | `Sulphur dioxide` | `SulphurDioxide` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Water` | `str` | `Water` (0.85) | `Water` | `Water` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Thin Water-rich` | `str` | `WaterRich` (0.85) | `Water-rich` | `WaterRich` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Water` | `str` | `Water` (0.60) | `Water` | `Water` (`AtmosphereType`) |
| [ ] | atmosphere_type | `Water-rich` | `str` | `WaterRich` (0.85) | `Water-rich` | `WaterRich` (`AtmosphereType`) |
| [ ] | luminosity | `I` | `str` | `I` (0.50) | `-` | `I` (preserve for `Luminosity`) |
| [ ] | luminosity | `III` | `str` | `III` (0.50) | `-` | `III` (preserve for `Luminosity`) |
| [ ] | luminosity | `IIIab` | `str` | `IIIab` (0.50) | `-` | `IIIab` (preserve for `Luminosity`) |
| [ ] | luminosity | `IIIb` | `str` | `IIIb` (0.50) | `-` | `IIIb` (preserve for `Luminosity`) |
| [ ] | luminosity | `IIab` | `str` | `IIab` (0.50) | `-` | `IIab` (preserve for `Luminosity`) |
| [ ] | luminosity | `IV` | `str` | `IV` (0.50) | `-` | `IV` (preserve for `Luminosity`) |
| [ ] | luminosity | `IVa` | `str` | `IVa` (0.50) | `-` | `IVa` (preserve for `Luminosity`) |
| [ ] | luminosity | `IVab` | `str` | `IVab` (0.50) | `-` | `IVab` (preserve for `Luminosity`) |
| [ ] | luminosity | `IVb` | `str` | `IVb` (0.50) | `-` | `IVb` (preserve for `Luminosity`) |
| [ ] | luminosity | `Unknown` | `str` | `Unknown` (0.50) | `-` | `Unknown` (preserve for `Luminosity`) |
| [ ] | luminosity | `V` | `str` | `V` (0.50) | `-` | `V` (preserve for `Luminosity`) |
| [ ] | luminosity | `VI` | `str` | `VI` (0.50) | `-` | `VI` (preserve for `Luminosity`) |
| [ ] | luminosity | `VII` | `str` | `VII` (0.50) | `-` | `VII` (preserve for `Luminosity`) |
| [ ] | luminosity | `Va` | `str` | `Va` (0.50) | `-` | `Va` (preserve for `Luminosity`) |
| [ ] | luminosity | `Vab` | `str` | `Vab` (0.50) | `-` | `Vab` (preserve for `Luminosity`) |
| [ ] | luminosity | `Vb` | `str` | `Vb` (0.50) | `-` | `Vb` (preserve for `Luminosity`) |
| [ ] | luminosity | `Vz` | `str` | `Vz` (0.50) | `-` | `Vz` (preserve for `Luminosity`) |
| [ ] | genuses | `$Codex_Ent_Aleoids_Genus_Name;` | `str` | `$Codex_Ent_Aleoids_Genus_Name;` (1.00) | `Aleoids` | `$Codex_Ent_Aleoids_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Bacterial_Genus_Name;` | `str` | `$Codex_Ent_Bacterial_Genus_Name;` (1.00) | `Bacterial` | `$Codex_Ent_Bacterial_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Brancae_Name;` | `str` | `$Codex_Ent_Brancae_Name;` (1.00) | `Brancae` | `$Codex_Ent_Brancae_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Cactoid_Genus_Name;` | `str` | `$Codex_Ent_Cactoid_Genus_Name;` (1.00) | `Cactoid` | `$Codex_Ent_Cactoid_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Clypeus_Genus_Name;` | `str` | `$Codex_Ent_Clypeus_Genus_Name;` (1.00) | `Clypeus` | `$Codex_Ent_Clypeus_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Conchas_Genus_Name;` | `str` | `$Codex_Ent_Conchas_Genus_Name;` (1.00) | `Conchas` | `$Codex_Ent_Conchas_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Cone_Name;` | `str` | `$Codex_Ent_Cone_Name;` (1.00) | `Cone` | `$Codex_Ent_Cone_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Electricae_Genus_Name;` | `str` | `$Codex_Ent_Electricae_Genus_Name;` (1.00) | `Electricae` | `$Codex_Ent_Electricae_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Fonticulus_Genus_Name;` | `str` | `$Codex_Ent_Fonticulus_Genus_Name;` (1.00) | `Fonticulus` | `$Codex_Ent_Fonticulus_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Fumerolas_Genus_Name;` | `str` | `$Codex_Ent_Fumerolas_Genus_Name;` (1.00) | `Fumerolas` | `$Codex_Ent_Fumerolas_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Fungoids_Genus_Name;` | `str` | `$Codex_Ent_Fungoids_Genus_Name;` (1.00) | `Fungoids` | `$Codex_Ent_Fungoids_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Ground_Struct_Ice_Name;` | `str` | `$Codex_Ent_Ground_Struct_Ice_Name;` (1.00) | `Ground Struct Ice` | `$Codex_Ent_Ground_Struct_Ice_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Osseus_Genus_Name;` | `str` | `$Codex_Ent_Osseus_Genus_Name;` (1.00) | `Osseus` | `$Codex_Ent_Osseus_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Recepta_Genus_Name;` | `str` | `$Codex_Ent_Recepta_Genus_Name;` (1.00) | `Recepta` | `$Codex_Ent_Recepta_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Shrubs_Genus_Name;` | `str` | `$Codex_Ent_Shrubs_Genus_Name;` (1.00) | `Shrubs` | `$Codex_Ent_Shrubs_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Sphere_Name;` | `str` | `$Codex_Ent_Sphere_Name;` (1.00) | `Sphere` | `$Codex_Ent_Sphere_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Stratum_Genus_Name;` | `str` | `$Codex_Ent_Stratum_Genus_Name;` (1.00) | `Stratum` | `$Codex_Ent_Stratum_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Tube_Name;` | `str` | `$Codex_Ent_Tube_Name;` (1.00) | `Tube` | `$Codex_Ent_Tube_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Tubus_Genus_Name;` | `str` | `$Codex_Ent_Tubus_Genus_Name;` (1.00) | `Tubus` | `$Codex_Ent_Tubus_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Tussocks_Genus_Name;` | `str` | `$Codex_Ent_Tussocks_Genus_Name;` (1.00) | `Tussocks` | `$Codex_Ent_Tussocks_Genus_Name;` (preserve for `Genus`) |
| [ ] | genuses | `$Codex_Ent_Vents_Name;` | `str` | `$Codex_Ent_Vents_Name;` (1.00) | `Vents` | `$Codex_Ent_Vents_Name;` (preserve for `Genus`) |
