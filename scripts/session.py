"""Control-plane session launcher for ed-integration-smoke (ADR 0038, SDD-015)."""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import signal
import socket
import subprocess
import sys
import time
import traceback
import urllib.error
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml  # type: ignore[import-untyped]
from ed_harness import BundleCalculatorPort, export_corpus_bundle
from ed_harness.core.calculators import (
    CoOccurrenceCalculator,
    FrequencyCalculator,
    HydrationCoverageCalculator,
    PayloadSizeAndDedupCalculator,
    PropertyInventoryCalculator,
    RuleOutcomeSummaryCalculator,
    SessionProgressionCalculator,
    StatusFlagCoOccurrenceCalculator,
)
from rich.console import Console
from rich.live import Live
from rich.table import Table

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from scripts.lib.ingress_runners import INGRESS_KEYS, parse_ingress_arg  # noqa: E402
from scripts.lib.tailers import TailConfig, TailView, run_tail  # noqa: E402
from scripts.lib.ui import (  # noqa: E402
    OutputMode,
    create_console,
    format_logfmt,
    kv_table,
    resolve_output_mode,
    status_badge,
)

BUILTIN_CALCULATORS: dict[str, type[Any]] = {
    "CoOccurrenceCalculator": CoOccurrenceCalculator,
    "FrequencyCalculator": FrequencyCalculator,
}

EXTENDED_CALCULATORS: dict[str, type[Any]] = {
    "HydrationCoverageCalculator": HydrationCoverageCalculator,
    "PayloadSizeAndDedupCalculator": PayloadSizeAndDedupCalculator,
    "PropertyInventoryCalculator": PropertyInventoryCalculator,
    "RuleOutcomeSummaryCalculator": RuleOutcomeSummaryCalculator,
    "SessionProgressionCalculator": SessionProgressionCalculator,
    "StatusFlagCoOccurrenceCalculator": StatusFlagCoOccurrenceCalculator,
}

ALL_CALCULATORS: dict[str, type[Any]] = {**BUILTIN_CALCULATORS, **EXTENDED_CALCULATORS}
VALID_CATEGORIES = frozenset(
    {"raw_telemetry", "hydrated_model", "rule_outcome", "observability_metric"}
)


@dataclass(frozen=True)
class SessionConfig:
    """Resolved session configuration following CLI > Env > YAML > Defaults."""

    telemetry_url: str = "http://localhost:8080"
    api_key: str | None = None
    otel_enabled: bool = True
    otel_endpoint: str = "http://localhost:4317"
    compose_file: Path = Path("observability/docker-compose.yml")
    grafana_port: int = 3000
    out_dir: Path = Path(".local/captures")
    jsonl_enabled: bool = True
    sqlite_enabled: bool = True
    enabled_ingresses: tuple[str, ...] = INGRESS_KEYS


@dataclass(frozen=True)
class BundleProfile:
    """Resolved Stage 2 export profile from bundles.yaml."""

    name: str
    source_dir: Path = Path(".local/captures")
    calculators: str | list[str] = "all"
    categories: list[str] = field(default_factory=list)
    compress: bool = False


@dataclass(frozen=True)
class SessionStatus:
    """Pure status snapshot rendered by SessionPresenter."""

    mode: str
    pid: int | None
    uptime_s: float
    telemetry_url: str
    jsonl_path: Path | None
    sqlite_path: Path | None
    otel_enabled: bool
    grafana_url: str
    remote_grafana_url: str | None = None
    bytes_written: int = 0
    ingresses: tuple[str, ...] = INGRESS_KEYS


class SessionPresenter:
    """Rich presenter backed by scripts/lib/ui/ (ADR 0039, SDD-016)."""

    def __init__(
        self,
        console: Console | None = None,
        *,
        no_color: bool = False,
        mode: OutputMode = OutputMode.RICH,
    ) -> None:
        self.console = console or create_console(no_color=no_color)
        self.mode = mode

    def render(self, status: SessionStatus) -> Table:
        rows: list[tuple[str, str]] = [
            ("Mode", status.mode),
            ("ed-harness PID", str(status.pid) if status.pid else "not running"),
            ("Uptime", f"{status.uptime_s:.1f}s"),
        ]
        if status.mode == "live":
            rows.append(("Telemetry", status.telemetry_url))
            rows.append(("Ingresses", ", ".join(status.ingresses)))
        if status.jsonl_path is not None:
            rows.append(("JSONL Sink", f"{status.jsonl_path} ({status.bytes_written} bytes)"))
        if status.sqlite_path is not None:
            rows.append(("SQLite Sink", str(status.sqlite_path)))
        if status.otel_enabled:
            urls = status.grafana_url
            if status.remote_grafana_url and status.remote_grafana_url != status.grafana_url:
                urls = f"{urls} | {status.remote_grafana_url}"
            rows.append(("Observability", f"enabled -> {urls}"))
        else:
            rows.append(("Observability", "disabled"))
        return kv_table(rows)

    def print_status(self, status: SessionStatus) -> None:
        if self.mode == OutputMode.QUIET:
            return
        self.console.print(self.render(status))


def _load_yaml_dict(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    return loaded if isinstance(loaded, dict) else {}


def load_session_config(
    *,
    config_path: Path | None = None,
    local_path: Path = Path("session.local.yaml"),
    default_path: Path = Path("session.yaml"),
    cli_url: str | None = None,
    cli_api_key: str | None = None,
    cli_otel: bool | None = None,
    cli_sqlite: bool | None = None,
    cli_out_dir: Path | None = None,
    cli_ingress: str | None = None,
) -> SessionConfig:
    """Resolve SessionConfig using CLI > Env > YAML > Defaults."""
    yaml_data = _load_yaml_dict(default_path)
    local_data = _load_yaml_dict(local_path)
    explicit_data = _load_yaml_dict(config_path) if config_path is not None else {}

    merged: dict[str, dict[str, Any]] = {
        "telemetry": {},
        "otel": {},
        "capture": {},
        "ingress": dict.fromkeys(INGRESS_KEYS, True),
    }
    for layer in (yaml_data, local_data, explicit_data):
        for section in ("telemetry", "otel", "capture", "ingress"):
            sec_val = layer.get(section)
            if isinstance(sec_val, dict):
                merged[section].update(sec_val)

    url = (
        cli_url
        or os.environ.get("ED_TELEMETRY_URL")
        or merged["telemetry"].get("url")
        or "http://localhost:8080"
    )
    api_key = (
        cli_api_key or os.environ.get("ED_TELEMETRY_API_KEY") or merged["telemetry"].get("api_key")
    )
    otel_enabled = cli_otel if cli_otel is not None else bool(merged["otel"].get("enabled", True))
    sqlite_enabled = (
        cli_sqlite if cli_sqlite is not None else bool(merged["capture"].get("sqlite", True))
    )
    out_dir = cli_out_dir or Path(str(merged["capture"].get("out_dir", ".local/captures")))
    if cli_ingress is not None:
        enabled_ingresses = parse_ingress_arg(cli_ingress)
    else:
        enabled = tuple(k for k in INGRESS_KEYS if bool(merged["ingress"].get(k, False)))
        enabled_ingresses = enabled or INGRESS_KEYS

    return SessionConfig(
        telemetry_url=str(url),
        api_key=str(api_key) if api_key else None,
        otel_enabled=otel_enabled,
        otel_endpoint=str(merged["otel"].get("endpoint", "http://localhost:4317")),
        compose_file=Path(
            str(merged["otel"].get("compose_file", "observability/docker-compose.yml"))
        ),
        grafana_port=int(merged["otel"].get("grafana_port", 3000)),
        out_dir=out_dir,
        jsonl_enabled=bool(merged["capture"].get("jsonl", True)),
        sqlite_enabled=sqlite_enabled,
        enabled_ingresses=enabled_ingresses,
    )


def load_bundle_profile(bundles_path: Path, profile_name: str) -> BundleProfile:
    """Load a named export profile from bundles.yaml."""
    data = _load_yaml_dict(bundles_path)
    profiles = data.get("profiles") or {}
    if not isinstance(profiles, dict) or profile_name not in profiles:
        raise ValueError(f"Unknown bundle profile '{profile_name}' in {bundles_path}")
    raw = profiles[profile_name]
    if not isinstance(raw, dict):
        raise ValueError(f"Invalid profile '{profile_name}' in {bundles_path}")
    return BundleProfile(
        name=profile_name,
        source_dir=Path(str(raw.get("source_dir", ".local/captures"))),
        calculators=raw.get("calculators", "all"),
        categories=[str(c) for c in (raw.get("categories") or [])],
        compress=bool(raw.get("compress", False)),
    )


def resolve_calculators(spec: str | Sequence[str]) -> list[BundleCalculatorPort]:
    """Resolve 'all', 'builtin', 'extended', or calculator names into instances."""
    if isinstance(spec, str):
        token = spec.strip()
        if token == "all":
            return [cls() for cls in ALL_CALCULATORS.values()]
        if token == "builtin":
            return [cls() for cls in BUILTIN_CALCULATORS.values()]
        if token == "extended":
            return [cls() for cls in EXTENDED_CALCULATORS.values()]
        names = [part.strip() for part in token.split(",") if part.strip()]
    else:
        names = [str(part).strip() for part in spec if str(part).strip()]

    instances: list[BundleCalculatorPort] = []
    for name in names:
        if name not in ALL_CALCULATORS:
            raise ValueError(f"Unknown calculator '{name}'. Valid: {sorted(ALL_CALCULATORS)}")
        instances.append(ALL_CALCULATORS[name]())
    return instances


def check_telemetry_health(url: str, api_key: str | None = None, timeout: float = 2.0) -> None:
    """Verify ed-telemetry /api/v1/health responds HTTP 200."""
    health_url = f"{url.rstrip('/')}/api/v1/health"
    headers = {"User-Agent": "ed-integration-smoke-session/0.1"}
    if api_key:
        headers["X-API-Key"] = api_key
    req = urllib.request.Request(health_url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status < 200 or resp.status >= 300:
                raise RuntimeError(f"ed-telemetry health returned HTTP {resp.status}")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(f"ed-telemetry unreachable at {health_url}: {exc}") from exc


def get_lan_ip() -> str | None:
    """Return the primary non-loopback LAN IPv4 address if available."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("192.0.2.1", 80))
            ip = str(sock.getsockname()[0])
            return None if ip.startswith("127.") else ip
    except OSError:
        return None


def check_port_available(port: int, host: str = "0.0.0.0") -> bool:
    """Return True if a TCP port is unbound and available."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind((host, port))
            return True
        except OSError:
            return False


def is_otel_container_running(compose_file: Path) -> bool:
    """Return True if the otel-lgtm compose service is already running."""
    res = subprocess.run(
        ["docker", "compose", "-f", str(compose_file), "ps", "--status", "running", "-q"],
        capture_output=True,
        text=True,
        check=False,
    )
    return res.returncode == 0 and bool(res.stdout.strip())


def ensure_otel_stack(
    compose_file: Path,
    *,
    grafana_port: int = 3000,
    otlp_port: int = 4317,
) -> None:
    """Verify ports are free (if stopped) and start or resume the observability stack."""
    if not is_otel_container_running(compose_file):
        for port in (grafana_port, otlp_port):
            if not check_port_available(port):
                raise RuntimeError(
                    f"Port {port} is already in use; stop the conflicting process before starting "
                    f"observability ({compose_file})."
                )
    subprocess.run(
        ["docker", "compose", "-f", str(compose_file), "up", "-d"],
        check=True,
    )


def stop_otel_stack(compose_file: Path) -> None:
    """Stop the observability Docker Compose stack."""
    subprocess.run(
        ["docker", "compose", "-f", str(compose_file), "down"],
        check=True,
    )


def build_capture_cmd(
    cfg: SessionConfig,
    *,
    jsonl_path: Path | None,
    sqlite_path: Path | None,
    analyzers: Sequence[str] = (),
    report_dir: Path | None = None,
) -> list[str]:
    """Build the capture CLI command (ed-harness CLI or multi-ingress runner)."""
    if cfg.enabled_ingresses != ("telemetry",) or analyzers:
        cmd = [
            sys.executable,
            "-m",
            "scripts.lib.ingress_runners",
            "--url",
            cfg.telemetry_url,
            "--ingress",
            ",".join(cfg.enabled_ingresses),
        ]
    else:
        cmd = [
            sys.executable,
            "-m",
            "ed_harness.bootstrap.cli",
            "capture",
            "--url",
            cfg.telemetry_url,
        ]
    if cfg.api_key:
        cmd.extend(["--api-key", cfg.api_key])
    if jsonl_path is not None:
        cmd.extend(["--out", str(jsonl_path)])
    if sqlite_path is not None:
        cmd.extend(["--sqlite", str(sqlite_path)])
    if cfg.otel_enabled:
        cmd.extend(["--otlp", cfg.otel_endpoint])
    for name in analyzers:
        cmd.extend(["--analyzer", name])
    if analyzers and report_dir is not None:
        cmd.extend(["--report-dir", str(report_dir)])
    return cmd


def parse_replay_speed(raw: str | None) -> float | None:
    """Parse --speed value ('max'/'fast' -> None, 'realtime' -> 1.0, or positive float)."""
    if raw is None:
        return None
    token = raw.strip().lower()
    if token in ("", "max", "fast"):
        return None
    if token == "realtime":
        return 1.0
    try:
        val = float(token)
    except ValueError as exc:
        raise ValueError(
            f"Invalid --speed {raw!r}; expected 'max', 'realtime', or a positive number."
        ) from exc
    if val <= 0:
        raise ValueError(f"Invalid --speed {raw!r}; multiplier must be > 0.")
    return val


def build_replay_cmd(
    file_path: Path,
    *,
    otlp_endpoint: str | None = None,
    max_events: int | None = None,
    analyzers: Sequence[str] = (),
    report_dir: Path | None = None,
    speed: float | None = None,
    max_gap_s: float | None = None,
) -> list[str]:
    """Build the ed-harness replay CLI command (or ingress_runners when analyzers are enabled)."""
    if analyzers:
        cmd = [
            sys.executable,
            "-m",
            "scripts.lib.ingress_runners",
            "--replay-file",
            str(file_path),
        ]
        for name in analyzers:
            cmd.extend(["--analyzer", name])
        if report_dir is not None:
            cmd.extend(["--report-dir", str(report_dir)])
    else:
        cmd = [sys.executable, "-m", "ed_harness.bootstrap.cli", "replay", "--file", str(file_path)]
    if otlp_endpoint:
        cmd.extend(["--otlp", otlp_endpoint])
    if max_events is not None:
        cmd.extend(["--max-events", str(max_events)])
    if speed is not None:
        cmd.extend(["--speed", str(speed)])
    if max_gap_s is not None:
        cmd.extend(["--max-gap", str(max_gap_s)])
    return cmd


def _run_managed_subprocess(
    cmd: list[str],
    *,
    mode: str,
    cfg: SessionConfig,
    jsonl_path: Path | None,
    sqlite_path: Path | None,
    presenter: SessionPresenter,
) -> int:
    proc = subprocess.Popen(cmd)
    started = time.monotonic()
    grafana_url = f"http://localhost:{cfg.grafana_port}"
    lan_ip = get_lan_ip()
    remote_grafana_url = f"http://{lan_ip}:{cfg.grafana_port}" if lan_ip else None

    def _handle_signal(_signum: int, _frame: Any) -> None:
        if proc.poll() is None:
            proc.terminate()

    prev_int = signal.signal(signal.SIGINT, _handle_signal)
    prev_term = signal.signal(signal.SIGTERM, _handle_signal)
    try:
        with Live(
            presenter.render(
                SessionStatus(
                    mode=mode,
                    pid=proc.pid,
                    uptime_s=0.0,
                    telemetry_url=cfg.telemetry_url,
                    jsonl_path=jsonl_path,
                    sqlite_path=sqlite_path,
                    otel_enabled=cfg.otel_enabled,
                    grafana_url=grafana_url,
                    remote_grafana_url=remote_grafana_url,
                    ingresses=cfg.enabled_ingresses,
                )
            ),
            console=presenter.console,
            refresh_per_second=2,
        ) as live:
            while proc.poll() is None:
                size = jsonl_path.stat().st_size if jsonl_path and jsonl_path.exists() else 0
                live.update(
                    presenter.render(
                        SessionStatus(
                            mode=mode,
                            pid=proc.pid,
                            uptime_s=time.monotonic() - started,
                            telemetry_url=cfg.telemetry_url,
                            jsonl_path=jsonl_path,
                            sqlite_path=sqlite_path,
                            otel_enabled=cfg.otel_enabled,
                            grafana_url=grafana_url,
                            remote_grafana_url=remote_grafana_url,
                            bytes_written=size,
                            ingresses=cfg.enabled_ingresses,
                        )
                    )
                )
                time.sleep(0.5)
    finally:
        signal.signal(signal.SIGINT, prev_int)
        signal.signal(signal.SIGTERM, prev_term)
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=5)
    return int(proc.returncode or 0)


_ROOT_EPILOG = """Examples:
  .venv/bin/python scripts/session.py live
  .venv/bin/python scripts/session.py replay .local/sample_events.jsonl
  .venv/bin/python scripts/session.py tail --view events
  .venv/bin/python scripts/session.py down

Docs & Support:
  How-to:    docs/how-to/run_workbench_sessions.md
  Reference: docs/reference/session_cli_and_config.md
  Issues:    https://github.com/mnaatjes/ed-integration-smoke/issues"""


def _build_parser() -> tuple[argparse.ArgumentParser, dict[str, argparse.ArgumentParser]]:
    global_parent = argparse.ArgumentParser(add_help=False)
    global_parent.add_argument(
        "--config", type=Path, default=None, help="Explicit session YAML config"
    )
    global_parent.add_argument(
        "--json", action="store_true", help="Emit machine-readable JSON output"
    )
    global_parent.add_argument(
        "--plain", action="store_true", help="Emit unstyled line-oriented text"
    )
    global_parent.add_argument(
        "-q", "--quiet", action="store_true", help="Suppress non-essential output"
    )
    global_parent.add_argument(
        "-v", "--verbose", action="store_true", help="Show developer diagnostics"
    )
    global_parent.add_argument("--no-color", action="store_true", help="Disable ANSI color output")

    parser = argparse.ArgumentParser(
        prog="session.py",
        parents=[global_parent],
        description=(
            "Workbench control-plane launcher and observer for live, replay, and export regimes."
        ),
        epilog=_ROOT_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    try:
        pkg_version = importlib.metadata.version("ed-integration-smoke")
    except importlib.metadata.PackageNotFoundError:
        pkg_version = "unknown"
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"ed-integration-smoke {pkg_version}",
        help="Show package version and exit",
    )
    sub = parser.add_subparsers(dest="command", required=False)

    p_live = sub.add_parser(
        "live",
        parents=[global_parent],
        help="Start live ed-harness capture + observability",
        epilog="Examples:\n  session.py live\n  session.py live --no-otel --no-sqlite",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p_live.add_argument("--url", default=None, help="Override ed-telemetry URL")
    p_live.add_argument("--api-key", default=None, help="Override ed-telemetry API key")
    p_live.add_argument("--no-otel", action="store_true", help="Disable Docker OTel/Grafana")
    p_live.add_argument("--no-sqlite", action="store_true", help="Disable SQLite sink")
    p_live.add_argument("--out", type=Path, default=None, help="Explicit JSONL output path")
    p_live.add_argument(
        "--ingress",
        default=None,
        help="Comma-separated ingresses or 'all' (telemetry,events,state,rules,monitor)",
    )
    p_live.add_argument(
        "--analyzer",
        action="append",
        default=[],
        help="Enable domain analyzer(s) (timing-skew, value-divergence, or 'all')",
    )
    p_live.add_argument(
        "--report-dir",
        type=Path,
        default=Path(".local/reports"),
        help="Directory for analyzer findings and JSON summary snapshots",
    )

    p_replay = sub.add_parser(
        "replay",
        parents=[global_parent],
        help="Replay a saved .jsonl/.jsonl.gz file",
        epilog=(
            "Examples:\n  session.py replay .local/sample_events.jsonl\n"
            "  session.py replay corpus.jsonl --analyzer timing-skew --no-otel"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p_replay.add_argument("file", type=Path, help="Path to .jsonl or .jsonl.gz corpus")
    p_replay.add_argument("--otel", action="store_true", help="Enable OTLP emission during replay")
    p_replay.add_argument(
        "--no-otel", action="store_true", help="Suppress OTLP emission during replay"
    )
    p_replay.add_argument("--max-events", type=int, default=None, help="Optional event cap")
    p_replay.add_argument("--ingress", default=None, help="Optional source/ingress filter")
    p_replay.add_argument(
        "--analyzer",
        action="append",
        default=[],
        help="Enable domain analyzer(s) (timing-skew, value-divergence, or 'all')",
    )
    p_replay.add_argument(
        "--report-dir",
        type=Path,
        default=Path(".local/reports"),
        help="Directory for analyzer findings and JSON summary snapshots",
    )
    p_replay.add_argument(
        "--speed",
        default="max",
        help="Playback speed ('max'/'fast'=instant, 'realtime'=1.0, or float multiplier like 10.0)",
    )
    p_replay.add_argument(
        "--max-gap",
        type=float,
        default=None,
        help="Optional max sleep gap in seconds when --speed is paced",
    )

    p_export = sub.add_parser(
        "export",
        parents=[global_parent],
        help="Run Stage 2 bundle export from bundles.yaml",
        epilog="Examples:\n  session.py export\n  session.py export --profile default --json",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p_export.add_argument("--profile", default="default", help="Profile name in bundles.yaml")
    p_export.add_argument("--bundles-config", type=Path, default=Path("bundles.yaml"))
    p_export.add_argument("--source-dir", type=Path, default=None)
    p_export.add_argument("--out", type=Path, default=None)
    p_export.add_argument(
        "--calculators", default=None, help="Override calculators (all|builtin|extended|csv)"
    )
    p_export.add_argument("--compress", action="store_true", help="Write .jsonl.gz facsimiles")

    p_down = sub.add_parser(
        "down",
        parents=[global_parent],
        help="Stop observability Docker Compose stack",
        epilog="Example:\n  session.py down",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    p_tail = sub.add_parser(
        "tail",
        parents=[global_parent],
        help="Tail capture sink, harness sidecar, capture metrics, or OTel logs",
        epilog=(
            "Examples:\n  session.py tail --view sink\n"
            "  session.py tail --view harness\n"
            "  session.py tail --view metrics\n"
            "  session.py tail --view sink --limit 20 --plain"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p_tail.add_argument(
        "--view",
        choices=[v.value for v in TailView],
        default=TailView.SINK.value,
        help=(
            "Observer view to stream (default: sink; sink|harness|metrics|otel; "
            "events/models/state deprecated)"
        ),
    )
    p_tail.add_argument("--url", default=None, help="Override ed-telemetry URL")
    p_tail.add_argument("--topic", default=None, help="Optional SSE topic filter")
    p_tail.add_argument("--event", default=None, help="Filter by event/model name")
    p_tail.add_argument("--category", default=None, help="Filter sink by envelope category")
    p_tail.add_argument("--source", default=None, help="Filter sink by ingress source")
    p_tail.add_argument(
        "--file", type=Path, default=None, help="Explicit JSONL file for --view sink"
    )
    p_tail.add_argument(
        "--include-historical", action="store_true", help="Replay buffered SSE history"
    )
    p_tail.add_argument("--limit", type=int, default=None, help="Stop after N frames")

    p_status = sub.add_parser(
        "status",
        parents=[global_parent],
        help="Show read-only status of ed-harness, ed-telemetry, OTel, and captures",
        epilog="Examples:\n  session.py status\n  session.py status --json",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    p_help = sub.add_parser(
        "help", parents=[global_parent], help="Show help for session.py or a subcommand"
    )
    p_help.add_argument("topic", nargs="?", default=None, help="Subcommand name")

    subparsers: dict[str, argparse.ArgumentParser] = {
        "live": p_live,
        "replay": p_replay,
        "export": p_export,
        "down": p_down,
        "tail": p_tail,
        "status": p_status,
        "help": p_help,
    }
    return parser, subparsers


def _write_error_log(exc: Exception) -> Path:
    log_dir = Path(".local/logs")
    log_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    log_path = log_dir / f"session_error_{stamp}.log"
    content = f"argv: {sys.argv!r}\nerror: {type(exc).__name__}: {exc}\n\n{traceback.format_exc()}"
    log_path.write_text(content, encoding="utf-8")
    return log_path


def _collect_status_snapshot(cfg: SessionConfig) -> dict[str, Any]:
    pgrep = subprocess.run(
        ["pgrep", "-f", r"ed_harness\.bootstrap\.cli|scripts\.lib\.ingress_runners|ed-harness"],
        capture_output=True,
        text=True,
        check=False,
    )
    pids = [p for p in pgrep.stdout.strip().splitlines() if p.strip()]
    harness_state = f"running (PID {', '.join(pids)})" if pids else "not running"

    telemetry_state = "unreachable"
    try:
        req = urllib.request.Request(f"{cfg.telemetry_url.rstrip('/')}/api/v1/health")
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            if resp.status == 200:
                telemetry_state = f"ok ({cfg.telemetry_url})"
    except Exception:
        telemetry_state = f"unreachable ({cfg.telemetry_url})"

    docker_res = subprocess.run(
        ["docker", "ps", "--filter", "name=ed-harness-otel-lgtm", "--format", "{{.State}}"],
        capture_output=True,
        text=True,
        check=False,
    )
    otel_raw = docker_res.stdout.strip()
    otel_state = otel_raw if (docker_res.returncode == 0 and otel_raw) else "stopped"

    latest_capture = "none"
    if cfg.out_dir.exists():
        captures = sorted(
            cfg.out_dir.glob("session_*.jsonl"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        if captures:
            latest = captures[0]
            latest_capture = f"{latest} ({latest.stat().st_size} bytes)"

    return {
        "ed_harness": harness_state,
        "ed_telemetry": telemetry_state,
        "otel_lgtm": otel_state,
        "latest_capture": latest_capture,
    }


def _dispatch(
    args: argparse.Namespace,
    parser: argparse.ArgumentParser,
    subparsers: dict[str, argparse.ArgumentParser],
    presenter: SessionPresenter,
    mode: OutputMode,
) -> int:
    if args.command is None:
        presenter.console.print(
            "Workbench control-plane launcher and observer.\n\n"
            "Examples:\n"
            "  .venv/bin/python scripts/session.py live\n"
            "  .venv/bin/python scripts/session.py replay .local/sample_events.jsonl\n"
            "  .venv/bin/python scripts/session.py tail --view events\n\n"
            "Run 'session.py --help' for all options."
        )
        return 0

    if args.command == "status":
        cfg = load_session_config(config_path=args.config)
        snap = _collect_status_snapshot(cfg)
        if mode == OutputMode.JSON:
            print(json.dumps(snap))
        elif mode == OutputMode.PLAIN:
            print(format_logfmt(snap))
        elif mode != OutputMode.QUIET:
            rows = [
                ("ed-harness", snap["ed_harness"]),
                ("ed-telemetry", snap["ed_telemetry"]),
                ("otel-lgtm", snap["otel_lgtm"]),
                ("Latest Capture", snap["latest_capture"]),
            ]
            presenter.console.print(kv_table(rows))
        return 0

    if args.command == "help":
        if args.topic is None:
            parser.print_help()
            return 0
        target = subparsers.get(args.topic)
        if target is None:
            err_console = create_console(no_color=args.no_color, stderr=True)
            err_console.print(status_badge("err", f"Unknown command: {args.topic}"))
            return 2
        target.print_help()
        return 0

    if args.command == "down":
        cfg = load_session_config(config_path=args.config)
        if mode == OutputMode.RICH:
            presenter.console.print("Stopping observability stack...")
        stop_otel_stack(cfg.compose_file)
        if mode == OutputMode.JSON:
            presenter.console.print(
                json.dumps({"status": "stopped", "stack": "ed-harness-otel-lgtm"})
            )
        elif mode != OutputMode.QUIET:
            presenter.console.print(
                status_badge("ok", "Stopped observability stack (ed-harness-otel-lgtm).")
            )
        return 0

    if args.command == "tail":
        cfg = load_session_config(config_path=args.config, cli_url=args.url)
        tail_cfg = TailConfig(
            view=TailView(args.view),
            base_url=cfg.telemetry_url,
            api_key=cfg.api_key,
            topic=args.topic,
            event_filter=args.event,
            category=args.category,
            source=args.source,
            file_path=args.file,
            out_dir=cfg.out_dir,
            include_historical=bool(args.include_historical),
            limit=args.limit,
            mode=mode,
            verbose=bool(args.verbose),
        )
        return run_tail(tail_cfg, presenter.console)

    if args.command == "live":
        cfg = load_session_config(
            config_path=args.config,
            cli_url=args.url,
            cli_api_key=args.api_key,
            cli_otel=False if args.no_otel else None,
            cli_sqlite=False if args.no_sqlite else None,
            cli_ingress=args.ingress,
        )
        check_telemetry_health(cfg.telemetry_url, cfg.api_key)
        if cfg.otel_enabled:
            ensure_otel_stack(cfg.compose_file)
        cfg.out_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
        jsonl_path = args.out or (cfg.out_dir / f"session_{stamp}.jsonl")
        sqlite_path = (cfg.out_dir / f"session_{stamp}.db") if cfg.sqlite_enabled else None
        cmd = build_capture_cmd(
            cfg,
            jsonl_path=jsonl_path,
            sqlite_path=sqlite_path,
            analyzers=args.analyzer,
            report_dir=args.report_dir,
        )
        rc = _run_managed_subprocess(
            cmd,
            mode="live",
            cfg=cfg,
            jsonl_path=jsonl_path,
            sqlite_path=sqlite_path,
            presenter=presenter,
        )
        if rc == 0 and mode not in (OutputMode.QUIET, OutputMode.JSON):
            presenter.console.print(
                status_badge(
                    "ok",
                    f"Captured live session to {jsonl_path}. "
                    "Next: session.py export or session.py down",
                )
            )
        return rc

    if args.command == "replay":
        if not args.file.exists():
            raise FileNotFoundError(
                f"Replay file not found: {args.file}. Pass a valid .jsonl or .jsonl.gz file."
            )
        cfg = load_session_config(
            config_path=args.config,
            cli_otel=False if args.no_otel else bool(args.otel),
        )
        if cfg.otel_enabled:
            ensure_otel_stack(cfg.compose_file)
        cmd = build_replay_cmd(
            args.file,
            otlp_endpoint=cfg.otel_endpoint if cfg.otel_enabled else None,
            max_events=args.max_events,
            analyzers=args.analyzer,
            report_dir=args.report_dir,
            speed=parse_replay_speed(args.speed),
            max_gap_s=args.max_gap,
        )
        rc = _run_managed_subprocess(
            cmd,
            mode="replay",
            cfg=cfg,
            jsonl_path=args.file,
            sqlite_path=None,
            presenter=presenter,
        )
        if rc == 0 and mode not in (OutputMode.QUIET, OutputMode.JSON):
            presenter.console.print(status_badge("ok", f"Replayed corpus {args.file}."))
        return rc

    if args.command == "export":
        profile = load_bundle_profile(args.bundles_config, args.profile)
        calcs = resolve_calculators(args.calculators or profile.calculators)
        out_dir = export_corpus_bundle(
            args.source_dir or profile.source_dir,
            args.out,
            compress=bool(args.compress or profile.compress),
            calculators=calcs,
        )
        if mode == OutputMode.JSON:
            presenter.console.print(json.dumps({"status": "exported", "out_dir": str(out_dir)}))
        elif mode != OutputMode.QUIET:
            presenter.console.print(status_badge("ok", f"Exported bundle to {out_dir}."))
        return 0

    return 1


def main(argv: Sequence[str] | None = None) -> int:
    parser, subparsers = _build_parser()
    args = parser.parse_args(argv)
    mode = resolve_output_mode(
        json_flag=bool(args.json),
        plain_flag=bool(args.plain),
        quiet_flag=bool(args.quiet),
    )
    console = create_console(no_color=bool(args.no_color))
    presenter = SessionPresenter(console=console, no_color=bool(args.no_color), mode=mode)
    err_console = create_console(no_color=bool(args.no_color), stderr=True)

    try:
        return _dispatch(args, parser, subparsers, presenter, mode)
    except KeyboardInterrupt:
        err_console.print(status_badge("warn", "Interrupted."))
        return 130
    except (FileNotFoundError, RuntimeError, yaml.YAMLError, OSError, ValueError) as exc:
        err_console.print(status_badge("err", str(exc)))
        if args.verbose:
            err_console.print_exception()
        return 1
    except Exception as exc:
        log_path = _write_error_log(exc)
        err_console.print(status_badge("err", f"Unexpected failure ({type(exc).__name__}: {exc})."))
        err_console.print(f"Debug traceback saved to: {log_path}")
        err_console.print(
            "Report issues at: https://github.com/mnaatjes/ed-integration-smoke/issues"
        )
        if args.verbose:
            err_console.print_exception()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
