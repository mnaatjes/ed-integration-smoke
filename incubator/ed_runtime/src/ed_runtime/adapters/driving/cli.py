"""RFC 0031-compliant Typer CLI driving adapter for ed-runtime."""

from __future__ import annotations

import asyncio
import json
import os
import signal
import sys
import traceback
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any

import click
import typer
from rich.console import Console
from rich.table import Table
from rich.theme import Theme

from ed_runtime import __version__
from ed_runtime.bootstrap import RuntimeContext, build_runtime_context
from ed_runtime.core.ports import (
    ConnectorRoutingConfig,
    RuntimeConfig,
    RuntimeEventDelta,
    SidecarStartupError,
    TelemetryAuthError,
    TelemetryControlError,
    TelemetryRuntimeError,
    TelemetryStatusSnapshot,
)

ISSUES_URL = "https://github.com/mnaatjes/ed-integration-smoke/issues"
DOCS_PATH = "incubator/ed_runtime/README.md"

CLI_THEME = Theme(
    {
        "ok": "bold green",
        "warn": "yellow",
        "err": "bold red",
        "info": "cyan",
        "muted": "dim",
        "label": "bold white",
    }
)

ROOT_EPILOG = (
    "\b\n"
    "Examples:\n"
    "  ed-runtime run\n"
    "  ed-runtime run --telemetry-url http://michael-desktop:8080\n"
    "  ed-runtime status --telemetry-url http://michael-desktop:8080 --json\n\n"
    "\b\n"
    "Docs & Support:\n"
    f"  Docs: {DOCS_PATH}\n"
    f"  Issues: {ISSUES_URL}"
)


class OutputMode(StrEnum):
    """Deterministic CLI output modes (RFC 0031 CLI-04)."""

    JSON = "json"
    PLAIN = "plain"
    QUIET = "quiet"
    RICH = "rich"


class WatchAction(StrEnum):
    """Supported watcher control actions."""

    START = "start"
    STOP = "stop"


@dataclass(frozen=True, slots=True)
class CliSettings:
    """Resolved global CLI output and diagnostics flags."""

    mode: OutputMode
    verbose: bool
    no_color: bool


def _resolve_output_mode(
    *,
    json_out: bool,
    plain: bool,
    quiet: bool,
) -> OutputMode:
    if json_out:
        return OutputMode.JSON
    if plain:
        return OutputMode.PLAIN
    if quiet:
        return OutputMode.QUIET
    return OutputMode.RICH


def _create_console(*, stderr: bool, no_color: bool, mode: OutputMode) -> Console:
    env_no_color = bool(os.environ.get("NO_COLOR", ""))
    term_dumb = os.environ.get("TERM") == "dumb"
    disable_color = no_color or env_no_color or term_dumb or mode in (
        OutputMode.JSON,
        OutputMode.PLAIN,
    )
    return Console(
        stderr=stderr,
        theme=CLI_THEME,
        no_color=disable_color,
        highlight=False,
    )


def _kv_table(rows: list[tuple[str, str]]) -> Table:
    table = Table(box=None, pad_edge=False, padding=(0, 2, 0, 0), show_header=False)
    table.add_column("Field", style="label", no_wrap=True)
    table.add_column("Value")
    for key, val in rows:
        table.add_row(key, val)
    return table


def _get_settings(ctx: typer.Context) -> CliSettings:
    obj = ctx.obj
    if isinstance(obj, CliSettings):
        return obj
    return CliSettings(mode=OutputMode.RICH, verbose=False, no_color=False)


def _parse_connector_targets(connectors: list[str] | None) -> tuple[tuple[str, str], ...]:
    if not connectors:
        return (("eddn", "journal"),)
    parsed: list[tuple[str, str]] = []
    for item in connectors:
        if ":" in item:
            provider, endpoint = item.split(":", 1)
            parsed.append((provider.strip(), endpoint.strip()))
        else:
            parsed.append((item.strip(), "journal"))
    return tuple(parsed)


def _build_context_from_flags(
    *,
    telemetry_url: str | None,
    host: str,
    port: int,
    api_key: str | None,
    journal_dir: Path | None,
    timeout: float,
    dry_run: bool = True,
    connectors: list[str] | None = None,
    enable_event_stream: bool = False,
) -> RuntimeContext:
    routing = ConnectorRoutingConfig(
        enabled_targets=_parse_connector_targets(connectors),
        dry_run=dry_run,
    )
    cfg = RuntimeConfig(
        telemetry_url=telemetry_url,
        sidecar_host=host,
        sidecar_port=port,
        api_key=api_key,
        journal_dir=journal_dir,
        startup_timeout_s=timeout,
        routing=routing,
    )
    return build_runtime_context(cfg, enable_event_stream=enable_event_stream)


def _remediation_for(exc: BaseException, *, is_remote: bool = False) -> str:
    if isinstance(exc, TelemetryAuthError):
        return "Verify --api-key or ED_API_KEY matches the target ed-telemetry server."
    if isinstance(exc, SidecarStartupError):
        if is_remote:
            return (
                "Verify ed-telemetry is running on the remote host (--host 0.0.0.0), "
                "the port is open, and --telemetry-url is reachable."
            )
        return "Verify ed-telemetry is installed, the port is free, and journals are readable."
    if isinstance(exc, TelemetryControlError):
        return "Verify ed-telemetry is reachable and accepts /api/v1/system/control."
    return "Check target URL/host, network reachability, and --verbose logs."


def _write_unexpected_log(exc: BaseException) -> Path:
    log_dir = Path(".local/logs")
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        log_dir = Path("/tmp")
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    log_path = log_dir / f"ed_runtime_error_{stamp}.log"
    content = (
        f"argv={sys.argv!r}\n"
        f"version={__version__}\n"
        f"error={exc!r}\n\n"
        f"{traceback.format_exc()}"
    )
    log_path.write_text(content, encoding="utf-8")
    return log_path


def _render_status(
    snapshot: TelemetryStatusSnapshot,
    settings: CliSettings,
    out: Console,
) -> None:
    if settings.mode is OutputMode.JSON:
        sys.stdout.write(json.dumps(asdict(snapshot)) + "\n")
        return

    if settings.mode is OutputMode.PLAIN:
        lines = [
            f"endpoint_url={snapshot.endpoint_url}",
            f"reachable={str(snapshot.reachable).lower()}",
            f"health_status={snapshot.health_status}",
            f"watcher_active={snapshot.watcher_active}",
            f"journal_dir={snapshot.journal_dir}",
            f"game_running={snapshot.game_running}",
        ]
        if snapshot.error:
            lines.append(f"error={snapshot.error}")
        sys.stdout.write("\n".join(lines) + "\n")
        return

    if settings.mode is OutputMode.QUIET:
        return

    badge = "[ok][OK][/ok]" if snapshot.reachable else "[err][ERR][/err]"
    out.rule("[info]ed-runtime telemetry status[/info]", style="info", characters="-")
    rows = [
        ("Status", f"{badge} {snapshot.health_status}"),
        ("Endpoint", snapshot.endpoint_url),
        ("Watcher Active", str(snapshot.watcher_active)),
        ("Journal Dir", str(snapshot.journal_dir)),
        ("Game Running", str(snapshot.game_running)),
    ]
    if snapshot.error:
        rows.append(("Error", snapshot.error))
    out.print(_kv_table(rows))


def _version_callback(value: bool) -> None:
    if value:
        sys.stdout.write(f"ed-runtime {__version__}\n")
        raise typer.Exit(0)


app = typer.Typer(
    name="ed-runtime",
    help="Headless runtime orchestrator and managed sidecar supervisor for the ed-* fleet.",
    epilog=ROOT_EPILOG,
    add_completion=False,
    rich_markup_mode=None,
)


@app.callback(invoke_without_command=True)
def root_callback(
    ctx: typer.Context,
    version: Annotated[
        bool,
        typer.Option(
            "-V",
            "--version",
            callback=_version_callback,
            is_eager=True,
            help="Print version and exit.",
        ),
    ] = False,
    json_out: Annotated[
        bool,
        typer.Option("--json", help="Emit machine-readable JSON to stdout."),
    ] = False,
    plain: Annotated[
        bool,
        typer.Option("--plain", help="Emit unstyled line-oriented plain text."),
    ] = False,
    quiet: Annotated[
        bool,
        typer.Option("-q", "--quiet", help="Suppress non-essential stdout output."),
    ] = False,
    verbose: Annotated[
        bool,
        typer.Option("-v", "--verbose", help="Enable diagnostic details and tracebacks."),
    ] = False,
    no_color: Annotated[
        bool,
        typer.Option("--no-color", help="Disable ANSI color sequences."),
    ] = False,
) -> None:
    """Configure global output options and show orientation on bare invocation."""
    del version
    mode = _resolve_output_mode(json_out=json_out, plain=plain, quiet=quiet)
    ctx.obj = CliSettings(mode=mode, verbose=verbose, no_color=no_color)

    if ctx.invoked_subcommand is None:
        if mode is OutputMode.JSON:
            sys.stdout.write(json.dumps({"name": "ed-runtime", "version": __version__}) + "\n")
            raise typer.Exit(0)
        if mode is not OutputMode.QUIET:
            out = _create_console(stderr=False, no_color=no_color, mode=mode)
            out.print("ed-runtime: headless composition root and ed-telemetry sidecar supervisor.")
            out.print("Examples:")
            out.print("  ed-runtime run")
            out.print("  ed-runtime status --telemetry-url http://michael-desktop:8080")
            out.print("Run 'ed-runtime --help' for all commands and options.")
        raise typer.Exit(0)


@app.command("help")
def help_command(
    ctx: typer.Context,
    subcommand: Annotated[
        str | None,
        typer.Argument(help="Optional subcommand name to inspect."),
    ] = None,
) -> None:
    """Show root or subcommand help and exit 0."""
    parent = ctx.parent
    if parent is None:
        sys.stdout.write(ctx.get_help() + "\n")
        raise typer.Exit(0)

    if subcommand is None:
        sys.stdout.write(parent.get_help() + "\n")
        raise typer.Exit(0)

    commands = getattr(parent.command, "commands", {})
    target = commands.get(subcommand) if isinstance(commands, dict) else None
    if target is not None:
        with type(parent)(target, info_name=subcommand, parent=parent) as sub_ctx:
            sys.stdout.write(target.get_help(sub_ctx) + "\n")
        raise typer.Exit(0)

    err = _create_console(stderr=True, no_color=False, mode=OutputMode.PLAIN)
    err.print(f"[ERR] Unknown subcommand '{subcommand}'. Run 'ed-runtime --help'.")
    raise typer.Exit(2)


async def _run_until_stopped(
    ctx_runtime: RuntimeContext,
    settings: CliSettings,
    out: Console,
    *,
    wait_for_signal: Callable[[], Awaitable[None]] | None = None,
) -> None:
    await ctx_runtime.orchestrator.start()
    endpoint = ctx_runtime.telemetry_source.endpoint_url
    if settings.mode is OutputMode.JSON:
        sys.stdout.write(json.dumps({"status": "running", "endpoint_url": endpoint}) + "\n")
        sys.stdout.flush()
    elif settings.mode is OutputMode.PLAIN:
        sys.stdout.write(f"status=running endpoint_url={endpoint}\n")
        sys.stdout.flush()
    elif settings.mode is OutputMode.RICH:
        out.print(f"[ok][OK][/ok] Connected ed-runtime to {endpoint}. Press Ctrl+C to stop.")

    try:
        if wait_for_signal is not None:
            await wait_for_signal()
        else:
            stop_event = asyncio.Event()
            loop = asyncio.get_running_loop()
            for sig in (signal.SIGINT, signal.SIGTERM):
                try:
                    loop.add_signal_handler(sig, stop_event.set)
                except NotImplementedError:
                    pass
            await stop_event.wait()
    finally:
        await ctx_runtime.orchestrator.stop()
        if settings.mode is OutputMode.RICH:
            out.print("[ok][OK][/ok] Stopped ed-runtime cleanly.")


@app.command("run")
def run_command(
    ctx: typer.Context,
    telemetry_url: Annotated[
        str | None,
        typer.Option("--telemetry-url", envvar="ED_TELEMETRY_URL", help="Remote ed-telemetry URL."),
    ] = None,
    host: Annotated[
        str,
        typer.Option("--host", help="Local sidecar bind host."),
    ] = "127.0.0.1",
    port: Annotated[
        int,
        typer.Option("--port", help="Local sidecar bind port."),
    ] = 8080,
    api_key: Annotated[
        str | None,
        typer.Option("--api-key", envvar="ED_API_KEY", help="Pre-shared ed-telemetry API key."),
    ] = None,
    journal_dir: Annotated[
        Path | None,
        typer.Option("--journal-dir", help="Local sidecar journal directory override."),
    ] = None,
    timeout: Annotated[
        float,
        typer.Option("--timeout", help="Telemetry health readiness timeout in seconds."),
    ] = 10.0,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run/--no-dry-run", help="Record connector payloads without HTTP send."),
    ] = True,
    connectors: Annotated[
        list[str] | None,
        typer.Option("--connector", help="Connector target (provider or provider:endpoint)."),
    ] = None,
    stream: Annotated[
        bool,
        typer.Option("--stream/--no-stream", help="Enable live SSE event ingestion pipeline."),
    ] = False,
) -> None:
    """Start ed-runtime with a local sidecar (UC-01) or remote telemetry host (UC-02)."""
    settings = _get_settings(ctx)
    out = _create_console(stderr=False, no_color=settings.no_color, mode=settings.mode)
    runtime_ctx = _build_context_from_flags(
        telemetry_url=telemetry_url,
        host=host,
        port=port,
        api_key=api_key,
        journal_dir=journal_dir,
        timeout=timeout,
        dry_run=dry_run,
        connectors=connectors,
        enable_event_stream=stream,
    )
    asyncio.run(_run_until_stopped(runtime_ctx, settings, out))


@app.command("status")
def status_command(
    ctx: typer.Context,
    telemetry_url: Annotated[
        str | None,
        typer.Option("--telemetry-url", envvar="ED_TELEMETRY_URL", help="Remote ed-telemetry URL."),
    ] = None,
    host: Annotated[
        str,
        typer.Option("--host", help="Local sidecar host."),
    ] = "127.0.0.1",
    port: Annotated[
        int,
        typer.Option("--port", help="Local sidecar port."),
    ] = 8080,
    api_key: Annotated[
        str | None,
        typer.Option("--api-key", envvar="ED_API_KEY", help="Pre-shared ed-telemetry API key."),
    ] = None,
) -> None:
    """Inspect ed-telemetry health, watcher state, and game process status (UC-03)."""
    settings = _get_settings(ctx)
    out = _create_console(stderr=False, no_color=settings.no_color, mode=settings.mode)
    target_url = telemetry_url or f"http://{host}:{port}"
    runtime_ctx = _build_context_from_flags(
        telemetry_url=target_url,
        host=host,
        port=port,
        api_key=api_key,
        journal_dir=None,
        timeout=2.0,
    )

    async def _query() -> TelemetryStatusSnapshot:
        try:
            return await runtime_ctx.orchestrator.get_status()
        finally:
            await runtime_ctx.orchestrator.stop()

    snapshot = asyncio.run(_query())
    _render_status(snapshot, settings, out)
    if not snapshot.reachable:
        raise typer.Exit(1)


@app.command("watch")
def watch_command(
    ctx: typer.Context,
    action: Annotated[
        WatchAction,
        typer.Argument(help="Watcher control action: start or stop."),
    ],
    telemetry_url: Annotated[
        str | None,
        typer.Option("--telemetry-url", envvar="ED_TELEMETRY_URL", help="Remote ed-telemetry URL."),
    ] = None,
    host: Annotated[
        str,
        typer.Option("--host", help="Local sidecar host."),
    ] = "127.0.0.1",
    port: Annotated[
        int,
        typer.Option("--port", help="Local sidecar port."),
    ] = 8080,
    api_key: Annotated[
        str | None,
        typer.Option("--api-key", envvar="ED_API_KEY", help="Pre-shared ed-telemetry API key."),
    ] = None,
) -> None:
    """Start or stop journal watching on the active ed-telemetry endpoint (UC-03)."""
    settings = _get_settings(ctx)
    out = _create_console(stderr=False, no_color=settings.no_color, mode=settings.mode)
    target_url = telemetry_url or f"http://{host}:{port}"
    runtime_ctx = _build_context_from_flags(
        telemetry_url=target_url,
        host=host,
        port=port,
        api_key=api_key,
        journal_dir=None,
        timeout=2.0,
    )

    async def _dispatch() -> Any:
        try:
            if action is WatchAction.START:
                return await runtime_ctx.orchestrator.start_watching()
            return await runtime_ctx.orchestrator.stop_watching()
        finally:
            await runtime_ctx.orchestrator.stop()

    result = asyncio.run(_dispatch())
    if settings.mode is OutputMode.JSON:
        sys.stdout.write(json.dumps(asdict(result)) + "\n")
    elif settings.mode is OutputMode.PLAIN:
        sys.stdout.write(
            f"action={result.action} result={result.result} endpoint_url={result.endpoint_url}\n"
        )
    elif settings.mode is OutputMode.RICH:
        past = "Started" if action is WatchAction.START else "Stopped"
        out.print(f"[ok][OK][/ok] {past} telemetry watcher at {result.endpoint_url}.")
        out.print("Next: Run 'ed-runtime status' to confirm watcher state.")


def _serialize_game_state(state: Any) -> dict[str, Any]:
    loc = getattr(state, "location", None)
    ship = getattr(state, "ship", None)
    proc = getattr(state, "process", None)
    seq = getattr(state, "sequence", None)
    return {
        "system": getattr(loc, "star_system", None),
        "station": getattr(loc, "station_name", None),
        "docked": getattr(loc, "docked", None),
        "ship_type": getattr(ship, "ship_type", None),
        "ship_name": getattr(ship, "ship_name", None),
        "game_running": getattr(proc, "is_running", None),
        "sequence": getattr(seq, "last_seq", None),
    }


@app.command("state")
def state_command(
    ctx: typer.Context,
    telemetry_url: Annotated[
        str | None,
        typer.Option("--telemetry-url", envvar="ED_TELEMETRY_URL", help="Remote ed-telemetry URL."),
    ] = None,
    host: Annotated[str, typer.Option("--host", help="Local sidecar host.")] = "127.0.0.1",
    port: Annotated[int, typer.Option("--port", help="Local sidecar port.")] = 8080,
    api_key: Annotated[
        str | None,
        typer.Option("--api-key", envvar="ED_API_KEY", help="Pre-shared ed-telemetry API key."),
    ] = None,
) -> None:
    """Display current reduced Commander GameState (UC-04)."""
    settings = _get_settings(ctx)
    out = _create_console(stderr=False, no_color=settings.no_color, mode=settings.mode)
    target_url = telemetry_url or f"http://{host}:{port}"
    runtime_ctx = _build_context_from_flags(
        telemetry_url=target_url,
        host=host,
        port=port,
        api_key=api_key,
        journal_dir=None,
        timeout=2.0,
    )
    async def _hydrate() -> dict[str, Any]:
        from ed_models import parse_journal_event

        from ed_runtime.adapters.driven.telemetry_http import TelemetryHttpClient

        http = getattr(runtime_ctx.telemetry_source, "_http", None)
        owns_http = False
        if not isinstance(http, TelemetryHttpClient):
            http = TelemetryHttpClient(target_url, api_key=api_key, timeout_s=2.0)
            owns_http = True
        try:
            for raw_ev in await http.fetch_recent_events(limit=200):
                try:
                    model = parse_journal_event(raw_ev)
                except Exception:
                    continue
                runtime_ctx.orchestrator.ingest_event(model)
            state_obj = runtime_ctx.orchestrator.get_state()
            if settings.mode is OutputMode.JSON:
                return dict(asdict(state_obj))
            return _serialize_game_state(state_obj)
        finally:
            if owns_http:
                await http.aclose()
            await runtime_ctx.orchestrator.stop()

    payload = asyncio.run(_hydrate())
    if settings.mode is OutputMode.JSON:
        sys.stdout.write(json.dumps(payload, default=str) + "\n")
    elif settings.mode is OutputMode.PLAIN:
        sys.stdout.write("\n".join(f"{k}={v}" for k, v in payload.items()) + "\n")
    elif settings.mode is OutputMode.RICH:
        out.rule("[info]ed-runtime commander state[/info]", style="info", characters="-")
        out.print(_kv_table([(k, str(v)) for k, v in payload.items()]))


@app.command("events")
def events_command(
    ctx: typer.Context,
    telemetry_url: Annotated[
        str | None,
        typer.Option("--telemetry-url", envvar="ED_TELEMETRY_URL", help="Remote ed-telemetry URL."),
    ] = None,
    host: Annotated[str, typer.Option("--host", help="Local sidecar host.")] = "127.0.0.1",
    port: Annotated[int, typer.Option("--port", help="Local sidecar port.")] = 8080,
    api_key: Annotated[
        str | None,
        typer.Option("--api-key", envvar="ED_API_KEY", help="Pre-shared ed-telemetry API key."),
    ] = None,
    limit: Annotated[
        int,
        typer.Option("--limit", help="Stop after N events (0 = stream until Ctrl+C)."),
    ] = 0,
) -> None:
    """Stream live telemetry events in logfmt or JSONL format (UC-04)."""
    settings = _get_settings(ctx)
    out = _create_console(stderr=False, no_color=settings.no_color, mode=settings.mode)
    target_url = telemetry_url or f"http://{host}:{port}"
    runtime_ctx = _build_context_from_flags(
        telemetry_url=target_url,
        host=host,
        port=port,
        api_key=api_key,
        journal_dir=None,
        timeout=2.0,
        enable_event_stream=True,
    )

    async def _stream() -> None:
        done = asyncio.Event()
        seen = 0

        def _on_delta(delta: RuntimeEventDelta) -> None:
            nonlocal seen
            seen += 1
            if settings.mode is OutputMode.JSON:
                sys.stdout.write(
                    json.dumps({"event": delta.event_name, "timestamp": delta.timestamp}) + "\n"
                )
                sys.stdout.flush()
            elif settings.mode is OutputMode.PLAIN:
                sys.stdout.write(f"event={delta.event_name} timestamp={delta.timestamp}\n")
                sys.stdout.flush()
            elif settings.mode is OutputMode.RICH:
                hhmmss = datetime.now(UTC).strftime("%H:%M:%S")
                out.print(f"{hhmmss} [info][EVENT][/info] {delta.event_name} ts={delta.timestamp}")
            if limit > 0 and seen >= limit:
                done.set()

        unsub = runtime_ctx.orchestrator.subscribe(_on_delta)
        try:
            await runtime_ctx.orchestrator.start()
            if limit == 0:
                loop = asyncio.get_running_loop()
                for sig in (signal.SIGINT, signal.SIGTERM):
                    try:
                        loop.add_signal_handler(sig, done.set)
                    except NotImplementedError:
                        pass
            await done.wait()
        finally:
            unsub()
            await runtime_ctx.orchestrator.stop()

    asyncio.run(_stream())


@app.command("connectors")
def connectors_command(
    ctx: typer.Context,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run/--no-dry-run", help="Show configured dry-run mode."),
    ] = True,
    connectors: Annotated[
        list[str] | None,
        typer.Option("--connector", help="Connector target (provider or provider:endpoint)."),
    ] = None,
) -> None:
    """Inspect configured outbound connector targets and delivery counts (UC-05)."""
    settings = _get_settings(ctx)
    out = _create_console(stderr=False, no_color=settings.no_color, mode=settings.mode)
    runtime_ctx = _build_context_from_flags(
        telemetry_url="http://127.0.0.1:8080",
        host="127.0.0.1",
        port=8080,
        api_key=None,
        journal_dir=None,
        timeout=2.0,
        dry_run=dry_run,
        connectors=connectors,
    )
    statuses = runtime_ctx.orchestrator.get_connector_statuses()
    if settings.mode is OutputMode.JSON:
        sys.stdout.write(
            json.dumps({"dry_run": dry_run, "targets": [asdict(s) for s in statuses]}) + "\n"
        )
        return
    if settings.mode is OutputMode.PLAIN:
        for s in statuses:
            sys.stdout.write(
                f"provider={s.provider} endpoint={s.endpoint} "
                f"enabled={str(s.enabled).lower()} dry_run={str(dry_run).lower()}\n"
            )
        return
    if settings.mode is OutputMode.RICH:
        out.rule("[info]ed-runtime connectors[/info]", style="info", characters="-")
        rows = [
            (
                f"{s.provider}:{s.endpoint}",
                f"enabled={s.enabled} dry_run={dry_run} sent={s.delivered_count}",
            )
            for s in statuses
        ]
        out.print(_kv_table(rows))


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint with RFC 0031 CLI-09/CLI-10 error boundary."""
    args_list = argv if argv is not None else sys.argv[1:]
    verbose = "-v" in args_list or "--verbose" in args_list
    no_color = "--no-color" in args_list
    is_remote = "--telemetry-url" in args_list or bool(os.environ.get("ED_TELEMETRY_URL"))
    err_console = _create_console(stderr=True, no_color=no_color, mode=OutputMode.RICH)
    try:
        result = app(args=argv, standalone_mode=False)
        return result if isinstance(result, int) else 0
    except typer.Exit as exc:
        return int(exc.exit_code)
    except click.exceptions.Exit as exc:
        return int(exc.exit_code)
    except (typer.exceptions.TyperException, click.ClickException) as exc:
        msg_fn = getattr(exc, "format_message", None)
        msg = msg_fn() if callable(msg_fn) else str(exc)
        err_console.print(f"[err][ERR][/err] {msg}")
        return int(getattr(exc, "exit_code", 2))
    except (TelemetryRuntimeError, OSError) as exc:
        err_console.print(f"[err][ERR][/err] {exc}")
        err_console.print(f"Remediation: {_remediation_for(exc, is_remote=is_remote)}")
        if verbose:
            err_console.print(traceback.format_exc())
        return 1
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        log_path = _write_unexpected_log(exc)
        err_console.print(f"[err][ERR][/err] Unexpected error: {exc}")
        err_console.print(f"Log: {log_path}")
        err_console.print(f"Issues: {ISSUES_URL}")
        if verbose:
            err_console.print(traceback.format_exc())
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
