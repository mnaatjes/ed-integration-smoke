"""Live push-driven smoke viewer piping ed-event-client into ed-state-client."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from typing import Annotated

import typer
from ed_client_core import HydratedStream, hydrate_frame
from ed_event_client import GameProcessEvent, StreamConfig, create_event_client
from ed_models import JournalEvent, StatusTelemetry
from ed_state_client import GameState, create_state_client
from ed_transport import create_async_transport_client
from rich.console import Console, Group
from rich.live import Live
from rich.table import Table

app = typer.Typer(
    name="watch_state.py",
    help="Stream live ed-models from ed-event-client into EdStateClient and render state slices.",
    no_args_is_help=False,
)


def _utc_now() -> str:
    return datetime.now(UTC).strftime("%H:%M:%S")


def render_state_view(
    state: GameState,
    *,
    last_event: str,
    total_events: int,
    stream_url: str,
) -> Group:
    """Render current GameProcessSlice, LocationState, and ShipState as compact Rich tables."""
    header = Table.grid(padding=(0, 2))
    header.add_row(
        f"[bold cyan]ed-state-client[/bold cyan]  [dim]{stream_url}[/dim]",
        f"[dim]seq={state.sequence} | seen={total_events} | last={last_event} ({_utc_now()})[/dim]",
    )

    proc_table = Table(title="GameProcessSlice", box=None, pad_edge=False)
    proc_table.add_column("Field", style="yellow", no_wrap=True)
    proc_table.add_column("Value", style="bold")
    proc = state.process
    proc_table.add_row("state", str(proc.state))
    proc_table.add_row("is_running", str(proc.is_running))
    proc_table.add_row("pid", str(proc.pid))
    proc_table.add_row("process_name", str(proc.process_name))
    proc_table.add_row("exit_reason", str(proc.exit_reason))

    loc_table = Table(title="LocationState", box=None, pad_edge=False)
    loc_table.add_column("Field", style="cyan", no_wrap=True)
    loc_table.add_column("Value", style="bold")
    loc = state.location
    loc_table.add_row("star_system", str(loc.star_system))
    loc_table.add_row("system_address", str(loc.system_address))
    loc_table.add_row("body", str(loc.body))
    loc_table.add_row("body_id", str(loc.body_id))
    loc_table.add_row("station_name", str(loc.station_name))
    loc_table.add_row("market_id", str(loc.market_id))
    loc_table.add_row("docked", str(loc.docked))

    ship_table = Table(title="ShipState", box=None, pad_edge=False)
    ship_table.add_column("Field", style="green", no_wrap=True)
    ship_table.add_column("Value", style="bold")
    ship = state.ship
    ship_table.add_row("ship_type", str(ship.ship_type))
    ship_table.add_row("ship_id", str(ship.ship_id))
    ship_table.add_row("ship_name", str(ship.ship_name))
    ship_table.add_row("ship_ident", str(ship.ship_ident))
    ship_table.add_row("hull_health", str(ship.hull_health))
    ship_table.add_row("fuel_main", str(ship.fuel_main))
    ship_table.add_row("fuel_reservoir", str(ship.fuel_reservoir))

    return Group(header, "", proc_table, "", loc_table, "", ship_table)


async def run_watch(
    *,
    base_url: str,
    endpoint: str,
    api_key: str | None,
    filter_historical: bool,
) -> None:
    """Connect ed-event-client to EdStateClient and refresh display on every state change."""
    console = Console()
    state_client = create_state_client()
    config = StreamConfig(
        base_url=base_url,
        endpoint=endpoint,
        filter_historical=filter_historical,
        api_key=api_key,
    )
    event_client = create_event_client(config=config)
    stream_url = config.build_stream_url()

    seen = 0
    last_event = "waiting..."

    # Hydrate initial host game process state + recent journal history via REST before SSE connect
    async with HydratedStream(config) as bootstrap_stream:
        initial_proc = await bootstrap_stream.get_game_process_status()
        if initial_proc is not None:
            last_event = f"GameProcessEvent({initial_proc.state})"
            state_client.apply(initial_proc)

    headers = {"Authorization": f"Bearer {api_key}", "X-API-Key": api_key} if api_key else None
    async with create_async_transport_client(default_headers=headers) as http_client:
        history_url = f"{base_url.rstrip('/')}/api/v1/events/query"
        resp = await http_client.get_async(
            history_url,
            params={"topic": "telemetry.journal", "limit": "200", "order": "desc"},
        )
        if resp.is_success:
            try:
                rows = json.loads(resp.text)
            except json.JSONDecodeError:
                rows = []
            if isinstance(rows, list):
                for row in reversed(rows):
                    if not isinstance(row, dict):
                        continue
                    hydrated = hydrate_frame(row)
                    if hydrated is not None:
                        seen += 1
                        last_event = f"bootstrap:{type(hydrated).__name__}"
                        state_client.apply(hydrated)

    with Live(
        render_state_view(
            state_client.state,
            last_event=last_event,
            total_events=seen,
            stream_url=stream_url,
        ),
        console=console,
        auto_refresh=False,
    ) as live:

        def _on_state_change(new_state: GameState) -> None:
            live.update(
                render_state_view(
                    new_state,
                    last_event=last_event,
                    total_events=seen,
                    stream_url=stream_url,
                ),
                refresh=True,
            )

        state_client.subscribe(_on_state_change)

        @event_client.on(GameProcessEvent)
        async def _on_process(event: GameProcessEvent) -> None:
            nonlocal seen, last_event
            seen += 1
            last_event = f"GameProcessEvent({event.state})"
            state_client.apply(event)

        @event_client.on(JournalEvent)
        async def _on_journal(event: JournalEvent) -> None:
            nonlocal seen, last_event
            seen += 1
            last_event = type(event).__name__
            state_client.apply(event)

        @event_client.on(StatusTelemetry)
        async def _on_status(event: StatusTelemetry) -> None:
            nonlocal seen, last_event
            seen += 1
            last_event = "StatusTelemetry"
            state_client.apply(event)

        async with event_client:
            await asyncio.Event().wait()


@app.command()
def watch(
    base_url: Annotated[
        str,
        typer.Option("--base-url", "-u", help="Base URL of running ed-telemetry host"),
    ] = "http://192.168.1.214:8080",
    endpoint: Annotated[
        str,
        typer.Option("--endpoint", "-e", help="SSE stream endpoint path"),
    ] = "/api/v1/stream",
    api_key: Annotated[
        str | None,
        typer.Option("--api-key", "-k", envvar="ED_TELEMETRY_API_KEY", help="Optional API key"),
    ] = None,
    include_historical: Annotated[
        bool,
        typer.Option(
            "--include-historical",
            help="Replay buffered historical frames on connect to hydrate initial state",
        ),
    ] = True,
) -> None:
    """Watch live LocationState and ShipState projections via EdStateClient."""
    try:
        asyncio.run(
            run_watch(
                base_url=base_url,
                endpoint=endpoint,
                api_key=api_key,
                filter_historical=not include_historical,
            )
        )
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    app()
