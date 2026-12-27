"""Spansh-to-ed-models pure-functional normalizer (ADR 0029 & ADR 0030)."""

from __future__ import annotations

import re
from typing import Any

_SPECTRAL_RE = re.compile(r"^([A-Za-z]+)(\d+)$")
_STAR_PAREN_RE = re.compile(r"^([A-Z]+)\s*\(")
_ATMO_PREFIX_RE = re.compile(r"^(Hot\s+|Thin\s+|Thick\s+)+", re.IGNORECASE)
_SENTINELS = frozenset({"", "None", "Unknown"})

SPANSH_SYSTEM_KEY_MAP: dict[str, str] = {
    "name": "StarSystem",
    "bodyCount": "BodyCount",
    "population": "Population",
    "allegiance": "SystemAllegiance",
    "controllingFaction": "SystemFaction",
    "government": "SystemGovernment",
    "primaryEconomy": "SystemEconomy",
    "secondaryEconomy": "SystemSecondEconomy",
    "security": "SystemSecurity",
    "date": "timestamp",
}

SPANSH_BODY_KEY_MAP: dict[str, str] = {
    "name": "BodyName",
    "distanceToArrival": "DistanceFromArrivalLS",
    "argOfPeriapsis": "Periapsis",
    "orbitalEccentricity": "Eccentricity",
    "orbitalInclination": "OrbitalInclination",
    "orbitalPeriod": "OrbitalPeriod",
    "semiMajorAxis": "SemiMajorAxis",
    "ascendingNode": "AscendingNode",
    "meanAnomaly": "MeanAnomaly",
    "axialTilt": "AxialTilt",
    "rotationalPeriod": "RotationPeriod",
    "rotationalPeriodTidallyLocked": "TidalLock",
    "surfaceTemperature": "SurfaceTemperature",
    "gravity": "SurfaceGravity",
    "surfacePressure": "SurfacePressure",
    "earthMasses": "MassEM",
    "solarMasses": "StellarMass",
    "radius": "Radius",
    "solarRadius": "Radius",
    "age": "Age_MY",
    "absoluteMagnitude": "AbsoluteMagnitude",
    "luminosity": "Luminosity",
    "mainStar": "is_main_star",
    "isLandable": "Landable",
    "terraformingState": "TerraformState",
    "volcanismType": "Volcanism",
    "solidComposition": "Composition",
    "atmosphereComposition": "AtmosphereComposition",
    "materials": "Materials",
    "rings": "Rings",
    "belts": "Rings",
    "updateTime": "timestamp",
}

SPANSH_STATION_KEY_MAP: dict[str, str] = {
    "name": "StationName",
    "type": "StationType",
    "marketId": "MarketID",
    "id": "MarketID",
    "primaryEconomy": "StationEconomy",
    "government": "StationGovernment",
    "allegiance": "StationAllegiance",
    "services": "StationServices",
    "distanceToArrival": "DistFromStarLS",
}


def _clean_sentinel(val: Any, *, empty_str: bool = False) -> Any:
    if val is None or (isinstance(val, str) and val in _SENTINELS):
        return "" if empty_str else None
    return val


def normalize_star_type(val: Any) -> str | None:
    cleaned = _clean_sentinel(val)
    if cleaned is None:
        return None
    s = str(cleaned)
    m = _STAR_PAREN_RE.match(s)
    if m:
        return m.group(1)
    if "Neutron" in s:
        return "N"
    if "Black Hole" in s:
        return "H"
    if "White Dwarf" in s:
        m2 = re.search(r"\((D[A-Z]*)\)", s)
        return m2.group(1) if m2 else "D"
    if "T Tauri" in s:
        return "TTS"
    if "Herbig" in s:
        return "AeBe"
    if "Wolf-Rayet" in s:
        m3 = re.search(r"Wolf-Rayet\s+([A-Z]+)", s)
        return f"W{m3.group(1)}" if m3 else "W"
    if s.endswith(" Star"):
        return s[:-5].strip()
    return s


def normalize_planet_class(val: Any) -> str | None:
    cleaned = _clean_sentinel(val)
    if cleaned is None:
        return None
    s = str(cleaned)
    return s[:-6] + " body" if s.endswith(" world") else s


def normalize_atmosphere_type(val: Any) -> str | None:
    cleaned = _clean_sentinel(val)
    if cleaned is None:
        return None
    stripped = _ATMO_PREFIX_RE.sub("", str(cleaned)).strip()
    if not stripped:
        return None
    return "".join(w.capitalize() for w in re.split(r"[\s-]+", stripped) if w)


def unpack_id64(id64: int) -> tuple[int, int]:
    """Return (SystemAddress, BodyID) from a 64-bit Elite Dangerous body ID."""
    return id64 & ((1 << 55) - 1), (id64 >> 55) & 0x1FF


class SpanshNormalizer:
    """Pure-functional normalizer translating Spansh records into ed-models dicts."""

    source_name = "spansh"

    def normalize_system(self, raw: dict[str, Any]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for sk, ek in SPANSH_SYSTEM_KEY_MAP.items():
            if sk in raw:
                out[ek] = _clean_sentinel(raw[sk])
        if raw.get("id64") is not None:
            out["SystemAddress"] = int(raw["id64"])
        coords = raw.get("coords")
        if isinstance(coords, dict) and {"x", "y", "z"} <= coords.keys():
            out["StarPos"] = [coords["x"], coords["y"], coords["z"]]
        return out

    def normalize_body(self, raw: dict[str, Any]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for sk, ek in SPANSH_BODY_KEY_MAP.items():
            if sk in raw:
                out[ek] = _clean_sentinel(raw[sk])

        if raw.get("id64") is not None:
            sys_addr, body_id = unpack_id64(int(raw["id64"]))
            out["SystemAddress"] = sys_addr
            out["BodyID"] = body_id

        btype = raw.get("type")
        if btype == "Star":
            out["StarType"] = normalize_star_type(raw.get("subType"))
            spec = raw.get("spectralClass")
            if isinstance(spec, str):
                m = _SPECTRAL_RE.match(spec.strip())
                if m:
                    out["StarType"] = out.get("StarType") or m.group(1)
                    out["Subclass"] = int(m.group(2))
        elif btype == "Planet":
            out["PlanetClass"] = normalize_planet_class(raw.get("subType"))
            out["AtmosphereType"] = normalize_atmosphere_type(raw.get("atmosphereType"))
            if out["AtmosphereType"] is None:
                out["Atmosphere"] = ""

        sig_block = raw.get("signals")
        if isinstance(sig_block, dict):
            sig_map = sig_block.get("signals") or {}
            if isinstance(sig_map, dict):
                out["Signals"] = [
                    {"Type": k, "Count": v} for k, v in sig_map.items()
                ]
            if isinstance(sig_block.get("genuses"), list):
                out["Genuses"] = [{"Genus": g} for g in sig_block["genuses"]]
        return out

    def normalize_station(self, raw: dict[str, Any]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for sk, ek in SPANSH_STATION_KEY_MAP.items():
            if sk in raw:
                out[ek] = _clean_sentinel(raw[sk])
        return out
