"""Textual pilot tests verifying arrow-key navigation and cursor/scroll preservation."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from event_board.ingress import build_replay_ingress
from event_board.tui import EventBoardApp
from textual.containers import Vertical
from textual.widgets import DataTable, TabbedContent


def _write_many_events(path: Path, count: int = 30) -> None:
    lines = []
    for idx in range(count):
        lines.append(
            json.dumps(
                {
                    "category": "hydrated_model",
                    "topic": "FSDJump",
                    "timestamp_ns": 1_700_000_000_000_000_000 + idx * 1_000_000,
                    "source": "ed-event-client",
                    "payload": {
                        "event": "FSDJump",
                        f"Prop{idx:02d}": {"nested": idx, "items": [1, 2, 3]},
                    },
                }
            )
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_arrow_keys_and_cursor_preservation(tmp_path: Path) -> None:
    capture = tmp_path / "many.jsonl"
    _write_many_events(capture, count=25)

    async def _run() -> None:
        ingress = build_replay_ingress(capture)
        app = EventBoardApp(
            ingress,
            source_mode="REPLAY",
            source_detail=capture.name,
            total_packets=25,
            replay_rate=0.0,
        )
        async with app.run_test() as pilot:
            await pilot.pause(0.1)
            table = app.query_one("#table-all", DataTable)
            assert app.focused is table
            assert table.row_count == 25

            # Down arrow moves cursor without clicking first.
            await pilot.press("down", "down", "down")
            assert table.cursor_row == 3

            # Refreshing tables in-place must preserve cursor_row.
            app._refresh_tables()
            assert table.cursor_row == 3

            # Enter toggles #detail-drawer open, Down live-updates it, Escape closes it.
            drawer = app.query_one("#detail-drawer", Vertical)
            assert not drawer.has_class("visible")
            await pilot.press("enter")
            assert drawer.has_class("visible")
            assert app._inspected_key == ("FSDJump", "Prop03")
            await pilot.press("down")
            assert app._inspected_key == ("FSDJump", "Prop04")
            await pilot.press("escape")
            assert not drawer.has_class("visible")
            assert app._inspected_key is None

            # Right/left arrows switch tabs without clicking tab header.
            tabs = app.query_one("#group-tabs", TabbedContent)
            assert tabs.active == "tab-all"
            await pilot.press("right")
            assert tabs.active == "tab-location"
            assert app.focused is app.query_one("#table-location", DataTable)
            await pilot.press("left")
            assert tabs.active == "tab-all"
            assert app.focused is app.query_one("#table-all", DataTable)

    asyncio.run(_run())


def test_quit_during_active_replay_has_no_unmount_error(tmp_path: Path) -> None:
    capture = tmp_path / "slow.jsonl"
    _write_many_events(capture, count=20)

    async def _run() -> None:
        ingress = build_replay_ingress(capture)
        app = EventBoardApp(
            ingress,
            source_mode="REPLAY",
            source_detail=capture.name,
            total_packets=20,
            replay_delay_ms=100.0,
        )
        async with app.run_test() as pilot:
            await pilot.pause(0.15)
            await pilot.press("q")

    asyncio.run(_run())


def test_detail_drawer_displays_canonical_key_metadata(tmp_path: Path) -> None:
    capture = tmp_path / "canonical.jsonl"
    capture.write_text(
        json.dumps(
            {
                "category": "hydrated_model",
                "topic": "Location",
                "timestamp_ns": 1_700_000_000_000_000_000,
                "source": "ed-event-client",
                "payload": {
                    "event": "Location",
                    "SystemEconomy": "$economy_Industrial;",
                    "SystemEconomy_Localised": "Industrial",
                },
            }
        )
        + "\n",
        encoding="utf-8",
    )

    async def _run() -> None:
        from textual.widgets import Static

        ingress = build_replay_ingress(capture)
        app = EventBoardApp(
            ingress,
            source_mode="REPLAY",
            source_detail=capture.name,
            total_packets=1,
            replay_rate=0.0,
        )
        async with app.run_test() as pilot:
            await pilot.pause(0.1)
            await pilot.press("enter")
            drawer = app.query_one("#detail-drawer", Vertical)
            assert drawer.has_class("visible")
            body_text = str(app.query_one("#detail-body", Static).render())
            assert "Canonical Key:" in body_text
            assert "$economy_Industrial;" in body_text
            assert "*_Localised:" in body_text

    asyncio.run(_run())
