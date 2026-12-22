"""Batched Server-Sent Events hub."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any


class EventBus:
    def __init__(self, flush_interval: float = 0.35) -> None:
        self.flush_interval = flush_interval
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()

    def publish(self, event: dict[str, Any]) -> None:
        for q in list(self._subscribers):
            q.put_nowait(event)

    async def stream(self) -> AsyncIterator[str]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._subscribers.add(q)
        try:
            while True:
                batch = [await q.get()]
                await asyncio.sleep(self.flush_interval)
                while not q.empty():
                    batch.append(q.get_nowait())
                yield f"data: {json.dumps(batch, ensure_ascii=False)}\n\n"
        finally:
            self._subscribers.discard(q)
