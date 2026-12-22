---
name: p1-api-endpoints
description: P1 REST endpoints for node editing, clusters, comments, manual SAME_AS merge/split, vault preview, and serving index.html.
---

# p1-api-endpoints

- `core/db.py`: added `update_node`, `create_cluster`, `add_comment`, `delete_edge`, `list_cases`; `get_graph()` now returns `comments`.
- `api.py`: added `GET /`, `GET /api/cases`, `PATCH /api/nodes/{id}`, `POST /api/cases/{id}/clusters`, `POST /api/nodes/{id}/comments`, `POST /api/cases/{id}/merge` (`SAME_AS`), `DELETE /api/edges/{id}` (split), `GET /api/vault/{sha256}` (validates 64-char hex, caps preview at 200 KB).
- Verify: `uv run python -m core.db` + import check on `api`.
