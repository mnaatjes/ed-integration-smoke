"""Frontier Scout prototype package."""

from __future__ import annotations

import tomllib
from pathlib import Path


def _read_version() -> str:
    pyproject = Path(__file__).resolve().parents[2] / "pyproject.toml"
    if pyproject.exists():
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        return str(data.get("project", {}).get("version", "0.1.0"))
    return "0.1.0"


__version__ = _read_version()
