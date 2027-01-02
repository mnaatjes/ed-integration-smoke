"""Event stream and state reduction adapters (UC-04)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ed_event_client import EliteEventClient, StreamConfig, create_event_client
from ed_models import JournalEvent
from ed_state_client import EdStateClient, GameState, create_state_client


class EventClientStreamAdapter:
    """Streams typed JournalEvent instances from ed-telemetry via ed-event-client."""

    def __init__(
        self,
        base_url: str,
        *,
        api_key: str | None = None,
        filter_historical: bool = True,
        client: EliteEventClient | None = None,
    ) -> None:
        self._client = client or create_event_client(
            StreamConfig(
                base_url=base_url,
                api_key=api_key,
                filter_historical=filter_historical,
            )
        )
        self._callbacks: list[Callable[[Any], None]] = []
        self._handle: Any = None

    def subscribe(self, callback: Callable[[Any], None]) -> Callable[[], None]:
        """Register an inbound event callback and return an unsubscribe handle."""
        self._callbacks.append(callback)

        def _unsubscribe() -> None:
            if callback in self._callbacks:
                self._callbacks.remove(callback)

        return _unsubscribe

    async def _dispatch_event(self, event: Any) -> None:
        for cb in list(self._callbacks):
            cb(event)

    async def start(self) -> None:
        """Subscribe to JournalEvent and start the underlying EliteEventClient."""
        if self._handle is None:
            self._handle = self._client.subscribe(JournalEvent, self._dispatch_event)
        await self._client.start()

    async def stop(self) -> None:
        """Unsubscribe and close the underlying EliteEventClient cleanly."""
        if self._handle is not None:
            self._handle.unsubscribe()
            self._handle = None
        await self._client.aclose()


class StateReducer:
    """In-process Commander state reducer backed by ed-state-client."""

    def __init__(self, client: EdStateClient | None = None) -> None:
        self._client = client or create_state_client()

    @property
    def state(self) -> GameState:
        """Return current reduced Commander GameState."""
        return self._client.state

    def apply(self, event: Any) -> GameState:
        """Apply a single event to ed-state-client and return updated GameState."""
        return self._client.apply(event)
