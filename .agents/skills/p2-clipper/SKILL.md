---
name: p2-clipper
description: 1-click browser clipper (/api/clip + bookmarklet.js) archiving snapshots to vault/ and extracting IOCs via core/ioc.py.
---

# p2-clipper

- `api.py`: `POST /api/clip` saves page HTML/text to `vault/<sha256>.bin`, extracts IOCs via `core/ioc.py`. With `commit: true`, creates page `url` node + IOC nodes linked by `MENTIONED_IN`.
- `clipper/bookmarklet.js`: 1-click bookmarklet posting current DOM/text to `http://127.0.0.1:8000/api/clip`.
- Note: CORS not enabled yet — add `CORSMiddleware` only if browser blocks cross-origin bookmarklet requests.
