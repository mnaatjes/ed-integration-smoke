"""Shared observer/tailer primitives for events, state, models, sink, and OTel."""

from __future__ import annotations

import asyncio
import dataclasses
import json
import subprocess
import time
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from rich.console import Console

from scripts.lib.ui import status_badge
from scripts.lib.ui.console import OutputMode
from scripts.lib.ui.formatters import format_event_line


def _extract_fields(obj: Any) -> dict[str, Any]:
    """Extract non-None fields from Pydantic models, dataclasses, or plain objects."""
    if hasattr(obj, "model_dump"):
        return {k: v for k, v in obj.model_dump(exclude_none=True).items()}
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return {k: v for k, v in dataclasses.asdict(obj).items() if v is not None}
    if hasattr(obj, "__dict__"):
        return {k: v for k, v in vars(obj).items() if not k.startswith("_") and v is not None}
    return {"value": str(obj)}


def _probe_telemetry(base_url: str, api_key: str | None) -> str:
    """Quick <2s health check to confirm ed-telemetry connectivity."""
    url = f"{base_url.rstrip('/')}/api/v1/health"
    headers = {"X-API-Key": api_key} if api_key else {}
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            if resp.status == 200:
                return f"Connected to {base_url}"
    except Exception as exc:  # noqa: BLE001
        return f"Waiting for {base_url} ({type(exc).__name__})"
    return f"Connected to {base_url}"


def _print_waiting(console: Console, message: str, *, mode: OutputMode) -> None:
    if mode in (OutputMode.JSON, OutputMode.QUIET):
        return
    if mode == OutputMode.PLAIN:
        console.print(f"[INFO] {message}", markup=False, highlight=False)
    else:
        console.print(status_badge("info", message))


class TailView(StrEnum):
    """Supported observer views for session tailing."""

    EVENTS = "events"
    STATE = "state"
    MODELS = "models"
    SINK = "sink"
    OTEL = "otel"
    HARNESS = "harness"
    METRICS = "metrics"


@dataclass(frozen=True)
class TailConfig:
    """Configuration for a tailer session."""

    view: TailView
    base_url: str = "http://michael-desktop:8080"
    api_key: str | None = None
    topic: str | None = None
    event_filter: str | None = None
    category: str | None = None
    source: str | None = None
    file_path: Path | None = None
    out_dir: Path = Path(".local/captures")
    harness_log_path: Path = Path(".local/logs/harness_events.jsonl")
    prometheus_url: str = "http://localhost:3000/api/datasources/proxy/uid/prometheus"
    container_name: str = "ed-harness-otel-lgtm"
    include_historical: bool = False
    limit: int | None = None
    mode: OutputMode = OutputMode.RICH
    verbose: bool = False


def find_latest_capture(out_dir: Path) -> Path:
    """Return the most recently modified session_*.jsonl file in out_dir."""
    if not out_dir.exists():
        raise FileNotFoundError(
            f"Capture directory not found: {out_dir}. Run 'session.py live' first or pass --file."
        )
    candidates = sorted(
        out_dir.glob("session_*.jsonl"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if not candidates:
        raise FileNotFoundError(
            f"No session_*.jsonl files found in {out_dir}. "
            "Run 'session.py live' first or pass --file."
        )
    return candidates[0]


def _emit_line(
    console: Console,
    ts: str,
    tag: str,
    event_name: str,
    fields: dict[str, Any],
    *,
    mode: OutputMode,
    tag_style: str = "info",
) -> None:
    if mode == OutputMode.QUIET:
        return
    rendered = format_event_line(
        ts, tag, event_name, fields, mode=mode, tag_style=tag_style
    )
    if mode in (OutputMode.JSON, OutputMode.PLAIN):
        console.print(rendered, markup=False, highlight=False)
    else:
        console.print(rendered)


_CATEGORY_STYLES: dict[str, tuple[str, str]] = {
    "raw_telemetry": ("RAW", "info"),
    "hydrated_model": ("MODEL", "ok"),
    "rule_outcome": ("RULE", "warn"),
    "observability_metric": ("METRIC", "muted"),
}


def _resolve_sink_tag(payload: dict[str, Any], *, parse_error: bool) -> tuple[str, str]:
    """Map a HarnessEnvelope dict to (TAG, rich_style_token)."""
    if parse_error or "error" in payload:
        return ("ERR", "err")
    category = str(payload.get("category") or "")
    source = str(payload.get("source") or "")
    topic = str(payload.get("topic") or "")
    if category == "hydrated_model" and (source == "ed-state-client" or topic == "game_state"):
        return ("STATE", "accent")
    return _CATEGORY_STYLES.get(category, ("SINK", "info"))


def _format_envelope_ts(payload: dict[str, Any]) -> str:
    """Extract HH:MM:SS UTC from timestamp_ns or timestamp."""
    ts_ns = payload.get("timestamp_ns")
    if isinstance(ts_ns, (int, float)) and ts_ns > 0:
        return datetime.fromtimestamp(ts_ns / 1_000_000_000, tz=UTC).strftime("%H:%M:%S")
    ts = str(payload.get("timestamp") or datetime.now(UTC).strftime("%H:%M:%S"))
    if "T" in ts:
        return ts.split("T", 1)[1][:8]
    return ts[:8]


def _extract_sink_event_and_fields(
    payload: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Surface the real event name and flatten envelope payload into key=value fields."""
    category = str(payload.get("category") or "")
    source = str(payload.get("source") or "")
    topic = str(payload.get("topic") or "Record")
    inner = payload.get("payload")
    fields: dict[str, Any] = {}
    if source:
        fields["source"] = source

    if not isinstance(inner, dict):
        if inner is not None:
            fields["payload"] = inner
            return (topic, fields)
        event_name = str(payload.get("event") or topic)
        for k, v in payload.items():
            if k not in ("timestamp", "timestamp_ns", "event", "category", "source", "topic"):
                fields[k] = v
        return (event_name, fields)

    # Unwrap ed-telemetry's nested {"payload": "{...json...}", "topic": "..."}
    raw_nested = inner.get("payload")
    if category == "raw_telemetry" and isinstance(raw_nested, str):
        try:
            decoded = json.loads(raw_nested)
        except json.JSONDecodeError:
            decoded = None
        if isinstance(decoded, dict):
            event_name = str(decoded.get("event") or topic)
            for k, v in decoded.items():
                if k not in ("timestamp", "event"):
                    fields[k] = v
            return (event_name, fields)

    if category == "observability_metric":
        event_name = str(inner.get("name") or inner.get("kind") or topic)
        for k in ("kind", "value", "labels"):
            if k in inner and inner[k] is not None:
                fields[k] = inner[k]
        return (event_name, fields)

    event_name = str(inner.get("event") or topic)
    for k, v in inner.items():
        if k not in ("timestamp", "event"):
            fields[k] = v
    return (event_name, fields)


def _tail_sink(cfg: TailConfig, console: Console) -> int:
    target = cfg.file_path or find_latest_capture(cfg.out_dir)
    if not target.exists():
        raise FileNotFoundError(f"Capture file not found: {target}")

    _print_waiting(
        console,
        f"Tailing {target} | Waiting for new records... (Ctrl+C to stop)",
        mode=cfg.mode,
    )
    count = 0
    with target.open("r", encoding="utf-8") as fh:
        while True:
            line = fh.readline()
            if not line:
                if cfg.limit is not None and count >= cfg.limit:
                    break
                time.sleep(0.2)
                continue
            raw = line.strip()
            if not raw:
                continue
            parse_error = False
            try:
                payload = json.loads(raw)
                if not isinstance(payload, dict):
                    payload = {"raw": raw}
                    parse_error = True
            except json.JSONDecodeError:
                payload = {"raw": raw}
                parse_error = True

            if cfg.category and str(payload.get("category") or "") != cfg.category:
                continue
            if cfg.source and str(payload.get("source") or "") != cfg.source:
                continue

            event_name, fields = _extract_sink_event_and_fields(payload)
            if cfg.event_filter and event_name != cfg.event_filter:
                continue

            if cfg.mode == OutputMode.JSON:
                console.print(raw, markup=False, highlight=False)
            else:
                ts = _format_envelope_ts(payload)
                tag, tag_style = _resolve_sink_tag(payload, parse_error=parse_error)
                _emit_line(
                    console,
                    ts,
                    tag,
                    event_name,
                    fields,
                    mode=cfg.mode,
                    tag_style=tag_style,
                )
            count += 1
            if cfg.limit is not None and count >= cfg.limit:
                break
    return 0


def _tail_otel(cfg: TailConfig, console: Console) -> int:
    _print_waiting(
        console,
        f"Tailing container {cfg.container_name} | Waiting for logs... (Ctrl+C to stop)",
        mode=cfg.mode,
    )
    cmd = ["docker", "logs", "-f"]
    if cfg.limit is not None:
        cmd.extend(["--tail", str(cfg.limit)])
    cmd.append(cfg.container_name)

    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    count = 0
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            text = line.rstrip("\n")
            if not text:
                continue
            ts = datetime.now(UTC).strftime("%H:%M:%S")
            _emit_line(console, ts, "OTEL", "ContainerLog", {"msg": text}, mode=cfg.mode)
            count += 1
            if cfg.limit is not None and count >= cfg.limit:
                break
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=5)
    return 0


async def _tail_raw_events(cfg: TailConfig, console: Console) -> int:
    from ed_harness.adapters.driving.ed_telemetry_ingress import stream_telemetry_sse

    conn_status = _probe_telemetry(cfg.base_url, cfg.api_key)
    _print_waiting(
        console,
        f"{conn_status} | Waiting for raw events stream... (Ctrl+C to stop)",
        mode=cfg.mode,
    )
    count = 0
    async for raw in stream_telemetry_sse(cfg.base_url, api_key=cfg.api_key):
        if cfg.limit is not None and count >= cfg.limit:
            break
        topic = str(raw.get("topic") or "")
        if cfg.topic and topic != cfg.topic:
            continue
        name = str(raw.get("event") or topic or "RawFrame")
        if cfg.event_filter and name != cfg.event_filter:
            continue
        ts = str(raw.get("timestamp") or datetime.now(UTC).strftime("%H:%M:%S"))
        if "T" in ts:
            ts = ts.split("T", 1)[1][:8]
        fields = {k: v for k, v in raw.items() if k not in ("timestamp", "event")}
        _emit_line(console, ts, "EVENT", name, fields, mode=cfg.mode)
        count += 1
    return 0


async def _tail_models(cfg: TailConfig, console: Console) -> int:
    from ed_client_core import hydrate_frame
    from ed_harness.adapters.driving.ed_telemetry_ingress import stream_telemetry_sse

    conn_status = _probe_telemetry(cfg.base_url, cfg.api_key)
    _print_waiting(
        console,
        f"{conn_status} | Waiting for models stream... (Ctrl+C to stop)",
        mode=cfg.mode,
    )
    count = 0
    async for raw in stream_telemetry_sse(cfg.base_url, api_key=cfg.api_key):
        if cfg.limit is not None and count >= cfg.limit:
            break
        topic = str(raw.get("topic") or "")
        if cfg.topic and topic != cfg.topic:
            continue
        ts = str(raw.get("timestamp") or datetime.now(UTC).strftime("%H:%M:%S"))
        if "T" in ts:
            ts = ts.split("T", 1)[1][:8]
        try:
            model = hydrate_frame(dict(raw))
        except Exception as exc:  # noqa: BLE001
            name = str(raw.get("event") or topic or "UnknownFrame")
            if cfg.event_filter and name != cfg.event_filter:
                continue
            _emit_line(
                console,
                ts,
                "WARN",
                f"HydrationError:{name}",
                {"error": str(exc), "raw": dict(raw)},
                mode=cfg.mode,
            )
            count += 1
            continue
        name = type(model).__name__
        if cfg.event_filter and name != cfg.event_filter:
            continue
        _emit_line(console, ts, "MODEL", name, _extract_fields(model), mode=cfg.mode)
        count += 1
    return 0


def _tail_state(cfg: TailConfig, console: Console) -> int:
    from ed_event_client import StreamConfig, create_event_client
    from ed_models import JournalEvent
    from ed_state_client import create_state_client

    conn_status = _probe_telemetry(cfg.base_url, cfg.api_key)
    _print_waiting(
        console,
        f"{conn_status} | Waiting for state updates... (Ctrl+C to stop)",
        mode=cfg.mode,
    )

    async def _run() -> int:
        count = 0
        state_client = create_state_client()
        stream_cfg = StreamConfig(
            base_url=cfg.base_url,
            endpoint="/api/v1/stream",
            filter_historical=not cfg.include_historical,
            api_key=cfg.api_key,
        )
        event_client = create_event_client(config=stream_cfg)

        @event_client.on(JournalEvent)
        async def _on_event(ev: JournalEvent) -> None:
            nonlocal count
            if cfg.limit is not None and count >= cfg.limit:
                return
            state_client.apply(ev)
            state = state_client.state
            ts = datetime.now(UTC).strftime("%H:%M:%S")
            fields = _extract_fields(state)
            _emit_line(console, ts, "STATE", "GameState", fields, mode=cfg.mode)
            count += 1

        async with event_client:
            while cfg.limit is None or count < cfg.limit:
                await asyncio.sleep(0.2)
        return 0

    return asyncio.run(_run())


def _tail_harness(cfg: TailConfig, console: Console) -> int:
    target = cfg.harness_log_path
    _print_waiting(
        console,
        f"Tailing {target} | Waiting for harness events... (Ctrl+C to stop)",
        mode=cfg.mode,
    )
    while not target.exists():
        if cfg.limit == 0:
            return 0
        time.sleep(0.2)

    count = 0
    with target.open("r", encoding="utf-8") as fh:
        while True:
            line = fh.readline()
            if not line:
                if cfg.limit is not None and count >= cfg.limit:
                    break
                time.sleep(0.2)
                continue
            raw = line.strip()
            if not raw:
                continue
            if cfg.mode == OutputMode.JSON:
                console.print(raw, markup=False, highlight=False)
            else:
                try:
                    payload = json.loads(raw)
                except json.JSONDecodeError:
                    payload = {"event": "parse_error", "level": "err", "raw": raw}
                ts = _format_envelope_ts(payload)
                level = str(payload.get("level") or "info")
                tag, tag_style = (
                    ("ERR", "err") if level in ("err", "error", "warn") else ("HARNESS", "info")
                )
                event_name = str(payload.get("event") or "harness_event")
                fields = {
                    k: v
                    for k, v in payload.items()
                    if k not in ("timestamp", "event", "level")
                }
                _emit_line(
                    console,
                    ts,
                    tag,
                    event_name,
                    fields,
                    mode=cfg.mode,
                    tag_style=tag_style,
                )
            count += 1
            if cfg.limit is not None and count >= cfg.limit:
                break
    return 0


def _query_prometheus_scalar(base_url: str, metric: str) -> float | None:
    import base64
    import urllib.error
    import urllib.parse
    import urllib.request

    url = f"{base_url.rstrip('/')}/api/v1/query?{urllib.parse.urlencode({'query': metric})}"
    token = base64.b64encode(b"admin:admin").decode("ascii")
    req = urllib.request.Request(url, headers={"Authorization": f"Basic {token}"})
    try:
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return None
    results = data.get("data", {}).get("result", [])
    if not results:
        return 0.0
    total = 0.0
    for item in results:
        val = item.get("value")
        if isinstance(val, list) and len(val) == 2:
            try:
                total += float(val[1])
            except (TypeError, ValueError):
                continue
    return total


def _tail_metrics(cfg: TailConfig, console: Console) -> int:
    _print_waiting(
        console,
        f"Polling {cfg.prometheus_url} for ed-harness capture metrics... (Ctrl+C to stop)",
        mode=cfg.mode,
    )
    metrics = (
        "ed_harness_capture_envelopes_total",
        "ed_harness_capture_errors_total",
        "ed_harness_capture_latency_ms_milliseconds_sum",
    )
    prev: dict[str, float] = {}
    count = 0
    while True:
        values: dict[str, float] = {}
        unreachable = False
        for name in metrics:
            val = _query_prometheus_scalar(cfg.prometheus_url, name)
            if val is None:
                unreachable = True
                break
            values[name] = val

        ts = datetime.now(UTC).strftime("%H:%M:%S")
        if unreachable:
            if cfg.mode not in (OutputMode.JSON, OutputMode.QUIET):
                msg = f"Prometheus unreachable at {cfg.prometheus_url}; is otel-lgtm running?"
                console.print(
                    f"[WARN] {msg}" if cfg.mode == OutputMode.PLAIN else status_badge("warn", msg)
                )
        else:
            envelopes = values["ed_harness_capture_envelopes_total"]
            errors = values["ed_harness_capture_errors_total"]
            latency_sum = values["ed_harness_capture_latency_ms_milliseconds_sum"]
            delta_env = envelopes - prev.get("envelopes", envelopes)
            prev["envelopes"] = envelopes
            fields: dict[str, Any] = {
                "envelopes": int(envelopes),
                "delta": int(delta_env),
                "errors": int(errors),
                "latency_sum_ms": round(latency_sum, 2),
            }
            _emit_line(
                console,
                ts,
                "METRIC",
                "ed_harness_capture",
                fields,
                mode=cfg.mode,
                tag_style="muted",
            )
        count += 1
        if cfg.limit is not None and count >= cfg.limit:
            break
        time.sleep(2.0)
    return 0


_DEPRECATED_VIEWS: dict[TailView, str] = {
    TailView.EVENTS: "raw_telemetry",
    TailView.MODELS: "hydrated_model",
    TailView.STATE: "hydrated_model --source ed-state-client",
}


def run_tail(cfg: TailConfig, console: Console) -> int:
    """Execute the requested tailer view and handle KeyboardInterrupt cleanly."""
    if cfg.view in _DEPRECATED_VIEWS and cfg.mode not in (OutputMode.JSON, OutputMode.QUIET):
        cat = _DEPRECATED_VIEWS[cfg.view]
        msg = (
            f"--view {cfg.view.value} is deprecated; "
            f"use '--view sink --category {cat}' instead."
        )
        if cfg.mode == OutputMode.PLAIN:
            console.print(f"[WARN] {msg}", markup=False, highlight=False)
        else:
            console.print(status_badge("warn", msg))
    try:
        if cfg.view == TailView.SINK:
            return _tail_sink(cfg, console)
        if cfg.view == TailView.OTEL:
            return _tail_otel(cfg, console)
        if cfg.view == TailView.HARNESS:
            return _tail_harness(cfg, console)
        if cfg.view == TailView.METRICS:
            return _tail_metrics(cfg, console)
        if cfg.view == TailView.STATE:
            return _tail_state(cfg, console)
        if cfg.view == TailView.MODELS:
            return asyncio.run(_tail_models(cfg, console))
        return asyncio.run(_tail_raw_events(cfg, console))
    except KeyboardInterrupt:
        return 0
