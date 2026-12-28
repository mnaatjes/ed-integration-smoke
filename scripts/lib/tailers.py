"""Shared observer/tailer primitives for events, state, models, sink, and OTel."""

from __future__ import annotations

import asyncio
import json
import subprocess
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from rich.console import Console

from scripts.lib.ui.console import OutputMode
from scripts.lib.ui.formatters import format_event_line


class TailView(StrEnum):
    """Supported observer views for session tailing."""

    EVENTS = "events"
    STATE = "state"
    MODELS = "models"
    SINK = "sink"
    OTEL = "otel"


@dataclass(frozen=True)
class TailConfig:
    """Configuration for a tailer session."""

    view: TailView
    base_url: str = "http://michael-desktop:8080"
    api_key: str | None = None
    topic: str | None = None
    event_filter: str | None = None
    file_path: Path | None = None
    out_dir: Path = Path(".local/captures")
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
) -> None:
    if mode == OutputMode.QUIET:
        return
    rendered = format_event_line(ts, tag, event_name, fields, mode=mode)
    if mode in (OutputMode.JSON, OutputMode.PLAIN):
        console.print(rendered, markup=False, highlight=False)
    else:
        console.print(rendered)


def _tail_sink(cfg: TailConfig, console: Console) -> int:
    target = cfg.file_path or find_latest_capture(cfg.out_dir)
    if not target.exists():
        raise FileNotFoundError(f"Capture file not found: {target}")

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
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                payload = {"raw": raw}
            ts = str(payload.get("timestamp", datetime.now(UTC).strftime("%H:%M:%S")))
            if "T" in ts:
                ts = ts.split("T", 1)[1][:8]
            event_name = str(payload.get("event") or payload.get("topic") or "Record")
            if cfg.event_filter and event_name != cfg.event_filter:
                continue
            fields = {k: v for k, v in payload.items() if k not in ("timestamp", "event")}
            _emit_line(console, ts, "SINK", event_name, fields, mode=cfg.mode)
            count += 1
            if cfg.limit is not None and count >= cfg.limit:
                break
    return 0


def _tail_otel(cfg: TailConfig, console: Console) -> int:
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


async def _tail_sse(cfg: TailConfig, console: Console) -> int:
    from ed_event_client import StreamConfig, create_event_client
    from ed_models import JournalEvent

    count = 0
    stream_cfg = StreamConfig(
        base_url=cfg.base_url,
        endpoint="/api/v1/stream",
        topic=cfg.topic,
        filter_historical=not cfg.include_historical,
        api_key=cfg.api_key,
    )
    client = create_event_client(config=stream_cfg)

    @client.on(JournalEvent)
    async def _on_journal(event: JournalEvent) -> None:
        nonlocal count
        if cfg.limit is not None and count >= cfg.limit:
            return
        name = type(event).__name__
        if cfg.event_filter and name != cfg.event_filter:
            return
        ts = datetime.now(UTC).strftime("%H:%M:%S")
        tag = "MODEL" if cfg.view == TailView.MODELS else "EVENT"
        fields = event.model_dump(exclude_none=True) if hasattr(event, "model_dump") else {}
        _emit_line(console, ts, tag, name, fields, mode=cfg.mode)
        count += 1

    async with client:
        while cfg.limit is None or count < cfg.limit:
            await asyncio.sleep(0.2)
    return 0


def _tail_state(cfg: TailConfig, console: Console) -> int:
    from ed_event_client import StreamConfig, create_event_client
    from ed_models import JournalEvent
    from ed_state_client import create_state_client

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
            fields = (
                state.model_dump(exclude_none=True)
                if hasattr(state, "model_dump")
                else {"state": str(state)}
            )
            _emit_line(console, ts, "STATE", "GameState", fields, mode=cfg.mode)
            count += 1

        async with event_client:
            while cfg.limit is None or count < cfg.limit:
                await asyncio.sleep(0.2)
        return 0

    return asyncio.run(_run())


def run_tail(cfg: TailConfig, console: Console) -> int:
    """Execute the requested tailer view and handle KeyboardInterrupt cleanly."""
    try:
        if cfg.view == TailView.SINK:
            return _tail_sink(cfg, console)
        if cfg.view == TailView.OTEL:
            return _tail_otel(cfg, console)
        if cfg.view == TailView.STATE:
            return _tail_state(cfg, console)
        return asyncio.run(_tail_sse(cfg, console))
    except KeyboardInterrupt:
        return 0
