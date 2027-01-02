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
    RuntimeConfig,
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
    "Examples:\n"
    "  ed-runtime run\n"
    "  ed-runtime run --telemetry-url http://michael-desktop:8080\n"
    "  ed-runtime status --telemetry-url http://michael-desktop:8080 --json\n\n"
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


def _build_context_from_flags(
    *,
    telemetry_url: str | None,
    host: str,
    port: int,
    api_key: str | None,
    journal_dir: Path | None,
    timeout: float,
) -> RuntimeContext:
    cfg = RuntimeConfig(
        telemetry_url=telemetry_url,
        sidecar_host=host,
        sidecar_port=port,
        api_key=api_key,
        journal_dir=journal_dir,
        startup_timeout_s=timeout,
    )
    return build_runtime_context(cfg)


def _remediation_for(exc: BaseException) -> str:
    if isinstance(exc, TelemetryAuthError):
        return "Verify --api-key or ED_API_KEY matches the target ed-telemetry server."
    if isinstance(exc, SidecarStartupError):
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


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint with RFC 0031 CLI-09/CLI-10 error boundary."""
    verbose = "-v" in (argv or sys.argv[1:]) or "--verbose" in (argv or sys.argv[1:])
    no_color = "--no-color" in (argv or sys.argv[1:])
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
        err_console.print(f"Remediation: {_remediation_for(exc)}")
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
