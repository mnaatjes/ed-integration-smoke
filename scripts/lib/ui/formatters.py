"""Zero-dependency logfmt and dual-mode event-line formatters."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from scripts.lib.ui.console import OutputMode

_PRIORITY_KEYS = ("level", "msg", "tag")


def _encode_logfmt_value(value: Any) -> str:
    if value is None:
        return '""'
    text = str(value)
    if text == "" or any(ch.isspace() or ch in ('"', "=") for ch in text):
        escaped = text.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return text


def format_logfmt(fields: Mapping[str, Any]) -> str:
    """Format a mapping as a single logfmt line (level, msg, tag first)."""
    ordered_keys = [k for k in _PRIORITY_KEYS if k in fields]
    ordered_keys.extend(k for k in fields if k not in _PRIORITY_KEYS)
    return " ".join(f"{key}={_encode_logfmt_value(fields[key])}" for key in ordered_keys)


def format_event_line(
    ts: str,
    tag: str,
    event_name: str,
    fields: Mapping[str, Any],
    *,
    mode: OutputMode,
    tag_style: str = "info",
) -> str:
    """Format an event record for RICH, PLAIN (logfmt), or JSON output."""
    if mode == OutputMode.JSON:
        return json.dumps({"ts": ts, "tag": tag, "event": event_name, **fields})
    if mode == OutputMode.PLAIN:
        return format_logfmt({"ts": ts, "tag": tag, "event": event_name, **fields})

    kv_part = format_logfmt(fields)
    if kv_part:
        return (
            f"[ts]{ts}[/ts] [{tag_style}][{tag}][/{tag_style}] "
            f"[label]{event_name}[/label] [muted]{kv_part}[/muted]"
        )
    return f"[ts]{ts}[/ts] [{tag_style}][{tag}][/{tag_style}] [label]{event_name}[/label]"
