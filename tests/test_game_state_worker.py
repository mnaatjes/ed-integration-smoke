"""Unit tests for ed_smoke_harness.workers.game_state_worker and registry integration."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest

from ed_smoke_harness.registry import load_registry, select_workers
from ed_smoke_harness.store import DiagnosticsStore
from ed_smoke_harness.workers.game_state_worker import _build_parser, run_game_state_worker


class _FakeRawStream:
    """In-memory raw frame stream yielding scripted SSE frames."""

    def __init__(self, frames: list[dict[str, Any]]) -> None:
        self._frames = frames

    async def open_stream(
        self,
        endpoint: str = "/api/v1/events/stream",
        topic: str | None = None,
    ) -> AsyncIterator[Any]:
        for frame in self._frames:
            yield frame


def test_smoke_registry_registers_game_state_worker() -> None:
    """smoke_registry.toml registers game_state_worker under default, harvest, and state."""
    registry = load_registry(Path("smoke_registry.toml"))
    default_names = {w.name for w in select_workers(registry, profile="default")}
    state_names = {w.name for w in select_workers(registry, profile="state")}
    assert "game_state_worker" in default_names
    assert state_names == {"game_state_worker", "reducer_audit_worker"}


@pytest.mark.asyncio
async def test_game_state_worker_projects_process_and_journal_events(tmp_path: Path) -> None:
    """game_state_worker projects GameProcessEvent and JournalEvent into DiagnosticsStore."""
    db_path = tmp_path / "diagnostics.db"
    frames = [
        {
            "topic": "telemetry.lifecycle",
            "timestamp": "2026-12-17T02:00:00+00:00",
            "payload": json.dumps(
                {
                    "event": "GameProcessStateChanged",
                    "state": "RUNNING_ACTIVE",
                    "is_running": True,
                    "pid": 20119,
                    "process_name": "EliteDangerous64.exe",
                }
            ),
        },
        {
            "topic": "telemetry.journal",
            "timestamp": "2026-12-17T02:00:05+00:00",
            "payload": json.dumps(
                {
                    "timestamp": "2026-12-17T02:00:05Z",
                    "event": "Location",
                    "StarSystem": "Sol",
                    "SystemAddress": 10477373803,
                    "Docked": True,
                    "StationName": "Abraham Lincoln",
                }
            ),
        },
    ]

    args = _build_parser().parse_args(
        [
            "--base-url",
            "http://michael-desktop:8080",
            "--db-path",
            str(db_path),
            "--telemetry-version",
            "1.2.2",
            "--max-events",
            "2",
            "--no-filter-historical",
        ]
    )
    exit_code = await run_game_state_worker(
        args,
        raw_stream=_FakeRawStream(frames),
        skip_bootstrap_rest=True,
    )
    assert exit_code == 0

    with DiagnosticsStore(db_path) as store:
        obs = store.query_observations()
        assert len(obs) == 2
        event_names = {row["event_name"] for row in obs}
        assert "GameProcessEvent:RUNNING_ACTIVE" in event_names
        assert any(row["hydrated_class"] == "Location" for row in obs)
