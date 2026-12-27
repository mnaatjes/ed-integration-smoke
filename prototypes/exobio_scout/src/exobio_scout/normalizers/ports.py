"""Port interface for external catalog normalizers (ADR 0029)."""

from __future__ import annotations

from typing import Any, Protocol


class PropertyNormalizerPort(Protocol):
    """Pure-functional port for normalizing external catalog records to ed-models dicts."""

    source_name: str

    def normalize_system(self, raw: dict[str, Any]) -> dict[str, Any]: ...

    def normalize_body(self, raw: dict[str, Any]) -> dict[str, Any]: ...

    def normalize_station(self, raw: dict[str, Any]) -> dict[str, Any]: ...
