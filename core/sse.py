"""Batched Server-Sent Events hub."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any


class EventBus:
    def __init__(self, flush_interval: float = 0.35) -> None:
        self.flush_interval = flush_interval
        self._subscribers: set[asyncio.Queue[dict[str, Any] | None]] = set()
        self._closed = False

    def publish(self, event: dict[str, Any]) -> None:
        for q in list(self._subscribers):
            q.put_nowait(event)

    def shutdown(self) -> None:
        self._closed = True
        for q in list(self._subscribers):
            q.put_nowait(None)

    async def stream(self) -> AsyncIterator[str]:
        if self._closed:
            return
        q: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()
        self._subscribers.add(q)
        try:
            while not self._closed:
                try:
                    first = await asyncio.wait_for(q.get(), timeout=15.0)
                except TimeoutError:
                    yield ": ping\n\n"
                    continue
                if first is None:
                    break
                batch = [first]
                await asyncio.sleep(self.flush_interval)
                while not q.empty():
                    item = q.get_nowait()
                    if item is None:
                        break
                    batch.append(item)
                yield f"data: {json.dumps(batch, ensure_ascii=False)}\n\n"
        finally:
            self._subscribers.discard(q)
