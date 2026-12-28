"""Structured sidecar event logger for session.py and ed-harness diagnostics."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

DEFAULT_HARNESS_LOG = Path(".local/logs/harness_events.jsonl")


def emit_harness_event(
    event: str,
    *,
    level: str = "info",
    source: str = "session",
    log_path: Path = DEFAULT_HARNESS_LOG,
    **fields: Any,
) -> None:
    """Append a structured JSONL event to the harness sidecar log."""
    record = {
        "timestamp": datetime.now(UTC).isoformat(),
        "level": level,
        "source": source,
        "event": event,
        **fields,
    }
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, default=str) + "\n")
    except OSError:
        # Sidecar logging must never crash the active session or runner.
        return


class HarnessLoggingHandler(logging.Handler):
    """Forwards ed_harness logger warnings/errors into the harness sidecar log."""

    def __init__(self, log_path: Path = DEFAULT_HARNESS_LOG) -> None:
        super().__init__(level=logging.WARNING)
        self._log_path = log_path

    def emit(self, record: logging.LogRecord) -> None:
        emit_harness_event(
            "ed_harness_log",
            level="err" if record.levelno >= logging.ERROR else "warn",
            source=record.name,
            message=record.getMessage(),
            log_path=self._log_path,
        )
