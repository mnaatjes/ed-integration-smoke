"""Live multi-pattern event tailer for observing ed-event-client against ed-telemetry."""

from __future__ import annotations

import asyncio
import dataclasses
import logging
from datetime import UTC, datetime
from typing import Annotated, Any, cast

import ed_models
import typer
from ed_client_core import RawFrameStreamProtocol
from ed_event_client import (
    FileDeltaEvent,
    StreamConfig,
    StreamConnectedEvent,
    SubscriptionHandle,
    TelemetryAuditEvent,
    create_event_client,
)
from ed_models import JournalEvent, StatusTelemetry
from rich.console import Console
from rich.panel import Panel

type TailEventTarget = (
    type[JournalEvent]
    | type[StatusTelemetry]
    | type[StreamConnectedEvent]
    | type[FileDeltaEvent]
    | type[TelemetryAuditEvent]
)

app = typer.Typer(
    name="tail_events.py",
    help=(
        "Tail live Elite Dangerous events via ed-event-client "
        "and observe @on, subscribe, wait_for, and control-plane DTOs."
    ),
    no_args_is_help=False,
)

_CONTROL_EVENT_MAP: dict[str, TailEventTarget] = {
    "StreamConnectedEvent": StreamConnectedEvent,
    "FileDeltaEvent": FileDeltaEvent,
    "TelemetryAuditEvent": TelemetryAuditEvent,
}


def resolve_event_class(name: str) -> TailEventTarget:
    """Resolve an ed-models or control-plane class name to its Python type."""
    if name in _CONTROL_EVENT_MAP:
        return _CONTROL_EVENT_MAP[name]
    if name == "JournalEvent":
        return cast(type[JournalEvent], JournalEvent)
    if name == "StatusTelemetry":
        return cast(type[StatusTelemetry], StatusTelemetry)
    candidate = getattr(ed_models, name, None)
    if isinstance(candidate, type) and issubclass(candidate, JournalEvent | StatusTelemetry):
        return candidate
    raise typer.BadParameter(
        f"Unknown event class '{name}'. "
        "Examples: FSDJump, Docked, StatusTelemetry, StreamConnectedEvent, TelemetryAuditEvent."
    )


def format_event_summary(event: object, *, max_fields: int = 5) -> str:
    """Format a compact single-line summary of an ed-models or control-plane dataclass."""
    if dataclasses.is_dataclass(event) and not isinstance(event, type):
        data = dataclasses.asdict(event)
        items = [f"{k}={v!r}" for k, v in list(data.items())[:max_fields]]
        suffix = ", ..." if len(data) > max_fields else ""
        return ", ".join(items) + suffix
    return repr(event)


def _utc_now() -> str:
    return datetime.now(UTC).strftime("%H:%M:%S")


async def run_tail(
    *,
    base_url: str,
    endpoint: str = "/api/v1/stream",
    topic: str | None = None,
    api_key: str | None = None,
    filter_historical: bool = True,
    show_control: bool = True,
    max_status: int | None = None,
    wait_event: str | None = None,
    wait_timeout: float = 30.0,
    callback_timeout: float | None = 5.0,
    console: Console | None = None,
    raw_stream: RawFrameStreamProtocol | None = None,
    stop_event: asyncio.Event | None = None,
) -> dict[str, int]:
    """Run the live multi-pattern tailer and return observed pattern counts."""
    out = console or Console()
    counts = {"on": 0, "sub": 0, "wait_for": 0, "control": 0}

    config = StreamConfig(
        base_url=base_url,
        endpoint=endpoint,
        topic=topic,
        filter_historical=filter_historical,
        api_key=api_key,
    )
    client = create_event_client(
        config=config,
        callback_timeout=callback_timeout,
        raw_stream=raw_stream,
    )

    # Pattern 1: Declarative Decorator (@client.on) on all JournalEvents (pure gameplay)
    @client.on(JournalEvent)
    async def on_journal(event: JournalEvent) -> None:
        counts["on"] += 1
        out.print(
            f"[dim]{_utc_now()}[/dim] [bold cyan][ON][/bold cyan] "
            f"[bold]{type(event).__name__}[/bold] {format_event_summary(event)}"
        )

    # Optional Control-Plane Observers (ADR-0005: never leak into @on(JournalEvent))
    if show_control:

        @client.on(StreamConnectedEvent)
        async def on_connected(event: StreamConnectedEvent) -> None:
            counts["control"] += 1
            out.print(
                f"[dim]{_utc_now()}[/dim] [bold blue][CTRL][/bold blue] "
                f"[bold]StreamConnectedEvent[/bold] {format_event_summary(event)}"
            )

        @client.on(FileDeltaEvent)
        async def on_file_delta(event: FileDeltaEvent) -> None:
            counts["control"] += 1
            out.print(
                f"[dim]{_utc_now()}[/dim] [bold blue][CTRL][/bold blue] "
                f"[bold]FileDeltaEvent[/bold] {format_event_summary(event)}"
            )

        @client.on(TelemetryAuditEvent)
        async def on_audit(event: TelemetryAuditEvent) -> None:
            counts["control"] += 1
            out.print(
                f"[dim]{_utc_now()}[/dim] [bold yellow][CTRL][/bold yellow] "
                f"[bold]TelemetryAuditEvent[/bold] {format_event_summary(event)}"
            )

    # Pattern 2: Dynamic Subscription (client.subscribe / handle.unsubscribe) on StatusTelemetry
    status_handle_box: list[SubscriptionHandle] = []

    async def on_status(status: StatusTelemetry) -> None:
        counts["sub"] += 1
        out.print(
            f"[dim]{_utc_now()}[/dim] [bold green][SUB][/bold green] "
            f"[bold]StatusTelemetry[/bold] {format_event_summary(status)}"
        )
        if max_status is not None and counts["sub"] >= max_status and status_handle_box:
            status_handle_box[0].unsubscribe()
            out.print(
                f"[dim]{_utc_now()}[/dim] [bold yellow][SUB][/bold yellow] "
                f"Auto-unsubscribed StatusTelemetry after {max_status} frames "
                "(handle.is_active=False)"
            )

    status_handle_box.append(client.subscribe(StatusTelemetry, on_status))

    # Pattern 3: Optional One-Shot Await (client.wait_for)
    wait_target = resolve_event_class(wait_event) if wait_event else None

    out.print(
        Panel.fit(
            f"[bold]URL:[/bold] {config.build_stream_url()}\n"
            f"[bold]Filter Historical:[/bold] {filter_historical} | "
            f"[bold]Control Plane:[/bold] {show_control} | "
            f"[bold]API Key:[/bold] {'set' if api_key else 'none'}\n"
            f"[bold]Patterns Active:[/bold] [cyan]@on(JournalEvent)[/cyan], "
            f"[green]subscribe(StatusTelemetry)[/green]"
            + (
                f", [magenta]wait_for({wait_event}, timeout={wait_timeout}s)[/magenta]"
                if wait_event
                else ""
            ),
            title="ed-event-client Live Pattern Tailer",
            border_style="cyan",
        )
    )

    waiter_task: asyncio.Task[Any] | None = None

    async def _run_waiter(target: TailEventTarget) -> None:
        try:
            matched = await client.wait_for(target, timeout=wait_timeout)
            counts["wait_for"] += 1
            out.print(
                f"[dim]{_utc_now()}[/dim] [bold magenta][WAIT_FOR][/bold magenta] "
                f"Resolved [bold]{type(matched).__name__}[/bold] {format_event_summary(matched)}"
            )
        except TimeoutError:
            out.print(
                f"[dim]{_utc_now()}[/dim] [bold red][WAIT_FOR][/bold red] "
                f"Timed out after {wait_timeout}s waiting for {target.__name__}"
            )

    async with client:
        if wait_target is not None:
            waiter_task = asyncio.create_task(_run_waiter(wait_target))
        if stop_event is not None:
            await stop_event.wait()
        else:
            await asyncio.Event().wait()

        if waiter_task is not None and not waiter_task.done():
            waiter_task.cancel()
            try:
                await waiter_task
            except asyncio.CancelledError:
                pass
        await client.drain(timeout=2.0)

    return counts


@app.command()
def tail(
    base_url: Annotated[
        str,
        typer.Option("--base-url", "-u", help="Base URL of running ed-telemetry host"),
    ] = "http://localhost:8080",
    endpoint: Annotated[
        str,
        typer.Option("--endpoint", "-e", help="SSE stream endpoint path"),
    ] = "/api/v1/stream",
    topic: Annotated[
        str | None,
        typer.Option("--topic", "-t", help="Optional server-side topic filter"),
    ] = None,
    api_key: Annotated[
        str | None,
        typer.Option("--api-key", "-k", envvar="ED_TELEMETRY_API_KEY", help="Optional API key"),
    ] = None,
    include_historical: Annotated[
        bool,
        typer.Option("--include-historical", help="Include historical replay frames on connect"),
    ] = False,
    show_control: Annotated[
        bool,
        typer.Option(
            "--show-control/--no-show-control",
            help="Show opt-in control-plane DTOs (StreamConnectedEvent, FileDeltaEvent, Audit)",
        ),
    ] = True,
    max_status: Annotated[
        int | None,
        typer.Option(
            "--max-status",
            help="Auto-unsubscribe dynamic StatusTelemetry listener after N frames",
        ),
    ] = None,
    wait_event: Annotated[
        str | None,
        typer.Option(
            "--wait-event",
            help="One-shot wait_for() target (e.g. FSDJump, StatusTelemetry, StreamConnectedEvent)",
        ),
    ] = None,
    wait_timeout: Annotated[
        float,
        typer.Option("--wait-timeout", help="Timeout in seconds for --wait-event"),
    ] = 30.0,
    callback_timeout: Annotated[
        float | None,
        typer.Option("--callback-timeout", help="Per-callback timeout guard in seconds"),
    ] = 5.0,
    log_level: Annotated[
        str,
        typer.Option("--log-level", help="Logging level for ed_event_client (DEBUG/WARNING/ERROR)"),
    ] = "WARNING",
) -> None:
    """Connect to ed-telemetry and observe @on, subscribe, wait_for, and control DTOs live."""
    logging.basicConfig(
        level=getattr(logging, log_level.upper(), logging.WARNING),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    try:
        asyncio.run(
            run_tail(
                base_url=base_url,
                endpoint=endpoint,
                topic=topic,
                api_key=api_key,
                filter_historical=not include_historical,
                show_control=show_control,
                max_status=max_status,
                wait_event=wait_event,
                wait_timeout=wait_timeout,
                callback_timeout=callback_timeout,
            )
        )
    except KeyboardInterrupt:
        Console().print("\n[dim]Stopped tailing cleanly.[/dim]")


if __name__ == "__main__":
    app()
