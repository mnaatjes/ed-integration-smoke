"""Outbound translation and connector routing adapter (UC-05)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ed_connector import AsyncEdConnector, create_async_connector
from ed_translator import EdTranslator, TranslationError, create_translator

from ed_runtime.core.ports.telemetry_source import (
    ConnectorDeliveryStatus,
    ConnectorRoutingConfig,
)


@dataclass
class _TargetStats:
    enabled: bool = True
    delivered_count: int = 0
    dry_run_count: int = 0
    filtered_count: int = 0
    failed_count: int = 0
    last_error: str | None = None


class ConnectorRouterAdapter:
    """Translates eligible events (ed-translator) and routes to ed-connector or dry-run sink."""

    def __init__(
        self,
        routing: ConnectorRoutingConfig | None = None,
        *,
        translator: EdTranslator | None = None,
        connector: AsyncEdConnector | None = None,
    ) -> None:
        self._routing = routing or ConnectorRoutingConfig()
        self._translator = translator or create_translator()
        self._connector = connector
        self._recorded_payloads: list[dict[str, Any]] = []
        self._stats: dict[tuple[str, str], _TargetStats] = {
            target: _TargetStats(enabled=True) for target in self._routing.enabled_targets
        }

    @property
    def recorded_payloads(self) -> list[dict[str, Any]]:
        """Return payloads captured in dry-run mode."""
        return list(self._recorded_payloads)

    def _get_connector(self) -> AsyncEdConnector:
        if self._connector is None:
            self._connector = create_async_connector()
        return self._connector

    def set_target_enabled(self, provider: str, endpoint: str, enabled: bool) -> None:
        """Enable or disable a connector target at runtime."""
        key = (provider, endpoint)
        if key not in self._stats:
            self._stats[key] = _TargetStats(enabled=enabled)
        else:
            self._stats[key].enabled = enabled

    def get_statuses(self) -> list[ConnectorDeliveryStatus]:
        """Return per-target delivery status summaries."""
        return [
            ConnectorDeliveryStatus(
                provider=provider,
                endpoint=endpoint,
                enabled=stats.enabled,
                delivered_count=stats.delivered_count,
                dry_run_count=stats.dry_run_count,
                filtered_count=stats.filtered_count,
                failed_count=stats.failed_count,
                last_error=stats.last_error,
            )
            for (provider, endpoint), stats in self._stats.items()
        ]

    async def dispatch(self, event: Any, state: Any = None) -> None:
        """Translate and route an event to enabled targets without raising on target failure."""
        del state
        for (provider, endpoint), stats in self._stats.items():
            if not stats.enabled:
                continue
            try:
                translated = self._translator.to_vendor(event, provider, endpoint)
            except (TranslationError, KeyError, TypeError, ValueError):
                stats.filtered_count += 1
                continue

            if translated is None:
                stats.filtered_count += 1
                continue

            if self._routing.dry_run:
                self._recorded_payloads.append(
                    {
                        "provider": provider,
                        "endpoint": endpoint,
                        "payload": translated,
                    }
                )
                stats.dry_run_count += 1
                continue

            try:
                await self._get_connector().dispatch_async(event, provider, endpoint)
                stats.delivered_count += 1
            except Exception as exc:
                stats.failed_count += 1
                stats.last_error = f"{type(exc).__name__}: {exc}"
