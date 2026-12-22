---
name: p0-runner-sse-api
description: Plugin runner (core/runner.py), batched SSE bus (core/sse.py), and FastAPI backend (api.py) for osint-whiteboard P0.
---

# p0-runner-sse-api

- `core/sse.py`: `EventBus` buffers events and flushes every `0.35s` to reduce WebGL redraw thrashing.
- `core/runner.py`: reads `tools/<name>/manifest.json`, checks `byok` env key and `cache_ttl`, enforces `parallel` (4) / `serial` (1) semaphores, rotates `PROXY_POOL` via `OSINT_PROXY`, runs `uv run tools/<name>/run.py <norm> --vault-dir <vault>`, kills subprocess on timeout, ingests JSON stdout into `core/db.py`.
- `api.py`: FastAPI endpoints for health, tools, cases, graph, FTS search, nodes, IOC preview/commit, jobs, rollback, and SSE `/api/events`.
- Gotcha: tool names reject `/`, `\\`, `..` to prevent manifest path traversal.
