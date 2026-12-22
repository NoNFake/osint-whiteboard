---
name: p4-polish-stress
description: P4 monochrome UI polish (golden-angle spiral layout, Esc handler, muted accent) and 1200-node SQLite/SSE stress test.
---

# p4-polish-stress

- `index.html`: finalized monochrome graphite palette with single muted accent (`#5E81AC`), 1px borders, truncation for sidebar rows, `Escape` closes modal/context menu/merge mode.
- Layout: switched `drawGraph()` to an `O(n)` golden-angle spiral (`r = 18 * sqrt(idx + 1)`) so 1000+ nodes spread evenly without ForceAtlas2 CPU load.
- Stress test: `uv run python -m tests.stress_1000` benchmarks 1,200 nodes + 1,500 edges (`get_graph`, FTS5 `search_nodes`, `rollback_job`, and SSE subscriber cleanup).
- Gotcha: `EventBus.stream()` is a lazy async generator — it only registers the subscriber queue once `anext(gen)` starts executing. In tests, start `asyncio.create_task(anext(gen))` and `await asyncio.sleep(0)` before calling `bus.publish(...)`.
