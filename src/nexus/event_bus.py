"""Async event bus for real-time agent coordination and TUI updates."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from datetime import datetime
from typing import Any, Callable, Coroutine

from nexus.models import Event

Handler = Callable[..., Coroutine[Any, Any, None]]


class EventBus:
    """Central event bus with pub/sub, history, and wildcard support."""

    def __init__(self) -> None:
        self._handlers: dict[str, list[Handler]] = defaultdict(list)
        self._history: list[Event] = []
        self._max_history = 1000

    def on(self, event_type: str, handler: Handler) -> None:
        """Subscribe to an event type. Supports wildcards: 'agent.*'"""
        self._handlers[event_type].append(handler)

    def off(self, event_type: str, handler: Handler) -> None:
        self._handlers[event_type] = [
            h for h in self._handlers[event_type] if h is not handler
        ]

    async def emit(self, event_type: str, source: str = "system", **data: Any) -> None:
        """Emit an event to all matching subscribers."""
        event = Event(event_type=event_type, source=source, data=data)
        self._history.append(event)
        if len(self._history) > self._max_history:
            self._history = self._history[-self._max_history:]

        # Collect matching handlers: exact match + wildcard
        handlers: list[Handler] = []
        handlers.extend(self._handlers.get(event_type, []))
        handlers.extend(self._handlers.get("*", []))

        # Check prefix wildcards like "agent.*"
        for pattern, pattern_handlers in self._handlers.items():
            if pattern.endswith(".*") and event_type.startswith(pattern[:-2]):
                handlers.extend(pattern_handlers)

        if handlers:
            tasks = [h(event) for h in handlers]
            await asyncio.gather(*tasks, return_exceptions=True)

    @property
    def history(self) -> list[Event]:
        return list(self._history)

    def recent(self, n: int = 20, source: str | None = None) -> list[Event]:
        events = self._history
        if source:
            events = [e for e in events if e.source == source]
        return events[-n:]

    def clear(self) -> None:
        self._history.clear()


# Global singleton
bus = EventBus()
