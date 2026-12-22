"""Minimal P4 stress test: 1,200 nodes + 1,500 edges in SQLite WAL/FTS5."""

from __future__ import annotations

import asyncio
import tempfile
import time
from pathlib import Path

from core.db import Database
from core.sse import EventBus


async def main() -> None:
    node_count = 1200
    edge_count = 1500
    with tempfile.TemporaryDirectory() as tmp:
        db = Database(Path(tmp) / "stress.db")
        await db.connect()
        cid = await db.create_case("stress-1200")
        jid = await db.create_job(cid, "stress", "seed")

        t0 = time.perf_counter()
        ids: list[int] = []
        for i in range(node_count):
            nid, _ = await db.upsert_node(cid, "username", f"user_{i}", label=f"Target User {i}", created_by_job_id=jid)
            ids.append(nid)
        for i in range(edge_count):
            s = ids[i % node_count]
            t = ids[(i + 1 + (i // node_count)) % node_count]
            if s != t:
                await db.add_edge(cid, s, t, "MENTIONED_IN", created_by_job_id=jid)
        t_insert = time.perf_counter() - t0

        t0 = time.perf_counter()
        g = await db.get_graph(cid)
        t_graph = time.perf_counter() - t0
        assert len(g["nodes"]) == node_count
        assert len(g["edges"]) >= 1400

        t0 = time.perf_counter()
        hits = await db.search_nodes(cid, "user_999")
        t_fts = time.perf_counter() - t0
        assert len(hits) == 1

        t0 = time.perf_counter()
        rb = await db.rollback_job(jid)
        t_rb = time.perf_counter() - t0
        assert rb["deleted_nodes"] == node_count

        # Verify SSE EventBus leaves no dangling subscribers
        bus = EventBus(flush_interval=0.01)
        gen = bus.stream()
        waiter = asyncio.create_task(anext(gen))
        await asyncio.sleep(0)
        bus.publish({"type": "ping"})
        chunk = await asyncio.wait_for(waiter, timeout=2)
        assert "ping" in chunk
        await gen.aclose()
        assert len(bus._subscribers) == 0

        await db.close()
        print(
            f"stress ok | insert {node_count}n/{edge_count}e: {t_insert:.3f}s | "
            f"get_graph: {t_graph*1000:.1f}ms | fts: {t_fts*1000:.1f}ms | rollback: {t_rb*1000:.1f}ms"
        )


if __name__ == "__main__":
    asyncio.run(main())
