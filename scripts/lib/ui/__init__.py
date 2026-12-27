"""Shared Rich UI primitives, NO_COLOR console factory, and logfmt formatters."""

from scripts.lib.ui.components import create_progress, kv_table, section_rule, status_badge
from scripts.lib.ui.console import OutputMode, create_console, resolve_output_mode
from scripts.lib.ui.formatters import format_event_line, format_logfmt
from scripts.lib.ui.theme import STATUS_TOKENS, WORKBENCH_THEME

__all__ = [
    "OutputMode",
    "STATUS_TOKENS",
    "WORKBENCH_THEME",
    "create_console",
    "create_progress",
    "format_event_line",
    "format_logfmt",
    "kv_table",
    "resolve_output_mode",
    "section_rule",
    "status_badge",
]
