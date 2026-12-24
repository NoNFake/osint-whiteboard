---
name: clipper-removal-and-ui-bench
description: Remove dead clipper/bookmarklet.js in favor of Bulk IOC paste modal; keep POST /api/clip local-only with no CORS.
---

# clipper-removal-and-ui-bench

- **Decision**: Removed `clipper/bookmarklet.js` (broken on HTTPS due to Mixed Content/CSP and missing CORS). Kept `POST /api/clip` for local CLI/script use without opening CORS.
- **Updated**: `README.md` and `tools/page_extract/run.py` now point to Bulk IOC paste.
- **Bench status**: No Chromium/Playwright binary available in this shell; only `tests/stress_1000.py` (SQLite + SSE) was run. Real browser pan/zoom FPS on 1,000 DOM nodes still needs a manual DevTools check before considering Canvas/WebGL.
