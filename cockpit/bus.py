from __future__ import annotations

import asyncio
from collections import deque
from typing import Any


class EventBus:
    """In-memory ring buffer and async fan-out for SSE subscribers."""

    def __init__(self, maxlen: int = 500) -> None:
        self._buffer: deque[dict[str, Any]] = deque(maxlen=maxlen)
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()

    def append(self, event: dict[str, Any]) -> None:
        self._buffer.append(event)

    def recent(self) -> list[dict[str, Any]]:
        return list(self._buffer)

    def publish(self, event: dict[str, Any]) -> None:
        self.append(event)
        for queue in list(self._subscribers):
            queue.put_nowait(event)

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._subscribers.add(queue)
        return queue

    def subscribe_with_replay(self) -> tuple[asyncio.Queue[dict[str, Any]], list[dict[str, Any]]]:
        queue = self.subscribe()
        return queue, self.recent()

    def unsubscribe(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        self._subscribers.discard(queue)


bus = EventBus()
