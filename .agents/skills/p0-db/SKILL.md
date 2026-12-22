---
name: p0-db
description: SQLite WAL+FTS5 schema, ingest(), cache lookup, and rollback_job() in core/db.py for osint-whiteboard.
---

# p0-db

- `core/db.py`: async `aiosqlite` wrapper with `WAL`, `synchronous=NORMAL`, `busy_timeout=5000`, `foreign_keys=ON`.
- Tables: `cases`, `clusters`, `jobs`, `nodes`, `edges`, `comments`, plus `nodes_fts` (FTS5 with AI/AD/AU triggers).
- `ingest(case_id, source_node_id, result, job_id)`: inserts only missing nodes/edges (`INSERT OR IGNORE`) tagged with `created_by_job_id`.
- `rollback_job(job_id)`: deletes edges and nodes created by that job, marks job `rolled_back`. Existing nodes touched by the job survive because `INSERT OR IGNORE` never overwrites their `created_by_job_id`.
- Self-check: `uv run python -m core.db`.
