---
name: p3-export
description: Case report export endpoint (GET /api/cases/{id}/export?format=md|json) stripping sensitivity=restricted nodes.
---

# p3-export

- `api.py`: `GET /api/cases/{case_id}/export?format=md|json` includes confidence levels (`HIGH`/`MEDIUM`/`LOW`), `origin_source`, and evidence `sha256`.
- OPSEC: automatically strips any node with `sensitivity == "restricted"` plus its incident edges and comments.
- `index.html`: `Export` button opens Markdown report in a new tab (use browser Print → PDF instead of adding a PDF dependency).
