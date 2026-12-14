"""Structured Logfmt telemetry reporter facade with strict output guardrails for workers."""

from __future__ import annotations

import re
import sys
from datetime import UTC, datetime
from typing import TextIO

ScalarValue = int | float | bool | str | None

DEFAULT_MAX_FIELDS = 6
DEFAULT_MAX_VALUE_LEN = 48
_IDENT_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9_-]*$")
_EVENT_RE = re.compile(r"^[a-z][a-z0-9_]*$")
_WHITESPACE_RE = re.compile(r"\s+")


class WorkerReporter:
    """Bounded Logfmt output facade enforcing scannable, scalar-only worker status lines."""

    def __init__(
        self,
        worker_name: str,
        *,
        max_fields: int = DEFAULT_MAX_FIELDS,
        max_value_len: int = DEFAULT_MAX_VALUE_LEN,
        stream: TextIO | None = None,
    ) -> None:
        if not _IDENT_RE.match(worker_name):
            raise ValueError(
                f"Invalid worker_name {worker_name!r}: must match ^[a-zA-Z][a-zA-Z0-9_-]*$"
            )
        if max_fields < 1:
            raise ValueError("max_fields must be >= 1")
        if max_value_len < 4:
            raise ValueError("max_value_len must be >= 4")

        self.worker_name = worker_name
        self.max_fields = max_fields
        self.max_value_len = max_value_len
        self._stream = stream or sys.stdout

    def format_line(
        self,
        level: str,
        event: str,
        **fields: ScalarValue,
    ) -> str:
        """Validate and format a single bounded Logfmt line."""
        norm_level = level.upper()
        if norm_level not in ("DEBUG", "INFO", "WARN", "ERROR"):
            raise ValueError(f"Unsupported level {level!r}")
        if not _EVENT_RE.match(event):
            raise ValueError(f"Invalid event verb {event!r}: must be snake_case")
        if len(fields) > self.max_fields:
            raise ValueError(
                f"Too many fields ({len(fields)} > {self.max_fields}) for event {event!r}"
            )

        ts = datetime.now(UTC).strftime("%H:%M:%S")
        parts = [ts, norm_level, f"[{self.worker_name}]", event]
        for key, value in fields.items():
            if not _IDENT_RE.match(key):
                raise ValueError(f"Invalid field key {key!r}")
            parts.append(f"{key}={self._format_value(value)}")
        return " ".join(parts)

    def _format_value(self, value: ScalarValue) -> str:
        if value is None:
            return "null"
        if isinstance(value, bool):
            return "true" if value else "false"
        if isinstance(value, int):
            return str(value)
        if isinstance(value, float):
            return f"{value:.3f}".rstrip("0").rstrip(".")
        if isinstance(value, str):
            clean = _WHITESPACE_RE.sub(" ", value).strip()
            if len(clean) > self.max_value_len:
                clean = f"{clean[: self.max_value_len - 3]}..."
            if not clean or " " in clean or "=" in clean or '"' in clean:
                escaped = clean.replace('"', '\\"')
                return f'"{escaped}"'
            return clean
        raise TypeError(
            f"WorkerReporter only accepts scalar values (int|float|bool|str|None), "
            f"got {type(value).__name__}. Persist complex payloads via DiagnosticsStore."
        )

    def emit(self, level: str, event: str, **fields: ScalarValue) -> str:
        """Format, write, and flush a structured Logfmt line."""
        line = self.format_line(level, event, **fields)
        self._stream.write(f"{line}\n")
        self._stream.flush()
        return line

    def info(self, event: str, **fields: ScalarValue) -> str:
        """Emit an INFO-level structured worker event."""
        return self.emit("INFO", event, **fields)

    def warn(self, event: str, **fields: ScalarValue) -> str:
        """Emit a WARN-level structured worker event."""
        return self.emit("WARN", event, **fields)

    def error(self, event: str, **fields: ScalarValue) -> str:
        """Emit an ERROR-level structured worker event."""
        return self.emit("ERROR", event, **fields)
