---
name: api-security-and-cleanup
description: Host check, optional OSINT_TOKEN auth middleware, OSINT_DEBUG gate on GET /api/perf/log, vault ?raw=1 download, untrack OSINT_PLAN.md, and real CLI entrypoint.
---

# api-security-and-cleanup

- **Problem**: Local API accepted any `Host` (DNS rebinding), had no optional token auth, leaked `GET /api/perf/log` without `OSINT_DEBUG`, truncated/mangled binary `vault/` downloads, still tracked `OSINT_PLAN.md` despite `.gitignore`, and had a stub `main()`.
- **Fix**:
  - `api.py`: `security_middleware` checks `Host` against `ALLOWED_HOSTS` (`127.0.0.1`, `localhost`, `::1`, `testserver`) and enforces `OSINT_TOKEN` via `hmac.compare_digest` (`Authorization: Bearer` or `?token=`) on `/api/*`.
  - `api.py`: `read_perf_log` returns `[]` when `_debug_enabled()` is false.
  - `api.py`: `GET /api/vault/{sha256}?raw=1` returns `FileResponse` (`application/octet-stream`) without the 200 KB UTF-8 preview cap.
  - `git rm --cached OSINT_PLAN.md` aligns git index with `.gitignore`.
  - `src/osint_whiteboard/__init__.py`: `main()` starts `uvicorn.run("api:app", host="127.0.0.1", port=8000, reload=False)`.
- **Gotchas**:
  - `OSINT_TOKEN` is opt-in (unset = open local mode for backward compatibility with `index.html`). When set, browser requests need `?token=` or a header.
  - `osint_whiteboard:main` imports `"api:app"`, so run it from the repo root.
