"""Unit tests for PropertyStore last-known overwrites and concept group routing."""

from __future__ import annotations

from dataclasses import dataclass

from ed_harness import HarnessEnvelope
from event_board.groups import resolve_group
from event_board.state import PropertyStore


@dataclass(frozen=True)
class _FakeFSDJump:
    event: str = "FSDJump"
    StarSystem: str = "Sol"
    FuelUsed: float = 1.25


def test_resolve_group_routes_known_and_unknown_events() -> None:
    assert resolve_group("FSDJump") == "location"
    assert resolve_group("LoadoutEvent") == "ship"
    assert resolve_group("Commander") == "commander"
    assert resolve_group("Docked") == "station"
    assert resolve_group("ShipTargeted") == "combat"
    assert resolve_group("CompletelyNovelEvent") == "other"


def test_property_store_keeps_last_known_value_and_counts() -> None:
    store = PropertyStore()
    env1 = HarnessEnvelope(
        category="hydrated_model",
        topic="FSDJump",
        timestamp_ns=1_000_000_000,
        source="ed-event-client",
        payload=_FakeFSDJump(StarSystem="Sol", FuelUsed=1.25),
    )
    env2 = HarnessEnvelope(
        category="hydrated_model",
        topic="FSDJump",
        timestamp_ns=2_000_000_000,
        source="ed-event-client",
        payload=_FakeFSDJump(StarSystem="Achenar", FuelUsed=2.5),
    )

    store.ingest(env1)
    store.ingest(env2)

    assert store.envelope_count == 2
    assert store.last_event_name == "FSDJump"

    location_rows = store.records_for_group("location")
    by_prop = {r.prop_name: r for r in location_rows}
    assert by_prop["StarSystem"].value == "Achenar"
    assert by_prop["StarSystem"].update_count == 2
    assert by_prop["StarSystem"].timestamp_ns == 2_000_000_000
    assert by_prop["FuelUsed"].value == "2.5"
    assert store.group_counts()["location"] == 2
