"""Semantic Rich theme and ASCII-only status tokens for workbench CLIs."""

from rich.theme import Theme

WORKBENCH_THEME = Theme(
    {
        "ok": "bold green",
        "pass": "bold green",
        "warn": "yellow",
        "err": "bold red",
        "info": "cyan",
        "accent": "cyan",
        "muted": "dim",
        "ts": "dim",
        "label": "bold white",
    }
)

STATUS_TOKENS: dict[str, str] = {
    "ok": "[OK]",
    "warn": "[WARN]",
    "err": "[ERR]",
    "info": "[INFO]",
}
