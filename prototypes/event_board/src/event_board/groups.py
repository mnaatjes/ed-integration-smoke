"""Concept tab groupings for Elite Dangerous event/model properties."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ConceptGroup:
    """Display metadata for a top-level dashboard tab."""

    key: str
    label: str
    tab_id: str


CONCEPT_GROUPS: tuple[ConceptGroup, ...] = (
    ConceptGroup(key="all", label="All", tab_id="tab-all"),
    ConceptGroup(key="location", label="Location & Travel", tab_id="tab-location"),
    ConceptGroup(key="ship", label="Ship & Loadout", tab_id="tab-ship"),
    ConceptGroup(key="commander", label="Commander", tab_id="tab-commander"),
    ConceptGroup(key="station", label="Station & Market", tab_id="tab-station"),
    ConceptGroup(key="combat", label="Combat & Target", tab_id="tab-combat"),
    ConceptGroup(key="other", label="Other", tab_id="tab-other"),
)

_EXACT_EVENT_GROUPS: dict[str, str] = {
    # Location & Travel
    "Location": "location",
    "FSDJump": "location",
    "FSDTarget": "location",
    "StartJump": "location",
    "SupercruiseEntry": "location",
    "SupercruiseExit": "location",
    "ApproachBody": "location",
    "LeaveBody": "location",
    "Touchdown": "location",
    "Liftoff": "location",
    "Scan": "location",
    "FSSDiscoveryScan": "location",
    "FSSSignalDiscovered": "location",
    "SAAScanComplete": "location",
    "NavRoute": "location",
    # Ship & Loadout
    "Loadout": "ship",
    "ShipyardSwap": "ship",
    "FuelScoop": "ship",
    "RefuelAll": "ship",
    "Repair": "ship",
    "RepairAll": "ship",
    "ModuleBuy": "ship",
    "ModuleSell": "ship",
    "ModuleStore": "ship",
    "ModuleRetrieve": "ship",
    "Synthesis": "ship",
    "Cargo": "ship",
    "Status": "ship",
    # Commander
    "Commander": "commander",
    "LoadGame": "commander",
    "Rank": "commander",
    "Progress": "commander",
    "Reputation": "commander",
    "Statistics": "commander",
    "Materials": "commander",
    "SuitLoadout": "commander",
    "Backpack": "commander",
    # Station & Market
    "Docked": "station",
    "Undocked": "station",
    "DockingGranted": "station",
    "DockingRequested": "station",
    "DockingDenied": "station",
    "Market": "station",
    "MarketBuy": "station",
    "MarketSell": "station",
    "Outfitting": "station",
    "Shipyard": "station",
    "MissionAccepted": "station",
    "MissionCompleted": "station",
    # Combat & Target
    "ShipTargeted": "combat",
    "UnderAttack": "combat",
    "HullDamage": "combat",
    "ShieldState": "combat",
    "Bounty": "combat",
    "FactionKillBond": "combat",
    "Died": "combat",
    "Interdicted": "combat",
    "EscapeInterdiction": "combat",
    "PVPKill": "combat",
}

_PREFIX_RULES: tuple[tuple[str, str], ...] = (
    ("fsd", "location"),
    ("scan", "location"),
    ("fss", "location"),
    ("saa", "location"),
    ("dock", "station"),
    ("market", "station"),
    ("mission", "station"),
    ("ship", "ship"),
    ("module", "ship"),
    ("fuel", "ship"),
    ("cargo", "ship"),
    ("suit", "commander"),
    ("rank", "commander"),
    ("combat", "combat"),
    ("bounty", "combat"),
    ("shield", "combat"),
    ("hull", "combat"),
)


def resolve_group(event_name: str) -> str:
    """Resolve an event/model name to a concept group key."""
    clean = event_name.removesuffix("Event").strip()
    if clean in _EXACT_EVENT_GROUPS:
        return _EXACT_EVENT_GROUPS[clean]
    if event_name in _EXACT_EVENT_GROUPS:
        return _EXACT_EVENT_GROUPS[event_name]
    lowered = clean.casefold()
    for prefix, group_key in _PREFIX_RULES:
        if prefix in lowered:
            return group_key
    return "other"
