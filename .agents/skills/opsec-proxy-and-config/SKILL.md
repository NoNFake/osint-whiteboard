---
name: opsec-proxy-and-config
description: Wire PROXY_POOL/OSINT_PROXY into core/username_scan.py, gate perf.log behind OSINT_DEBUG, and align pyproject.toml and README.md env var names.
---

# opsec-proxy-and-config

Problem 1: `core/runner.py` honored `PROXY_POOL` via `OSINT_PROXY`, but `core/username_scan.py` ignored both and leaked the host IP on every scan.
Fix: added `_proxy_kw()` and passed it to both `AsyncSession(...)` calls in `core/username_scan.py`.

Problem 2: `POST /api/perf/log` appended unconditionally, growing `perf.log` without `OSINT_DEBUG=1`.
Fix: return `{"ok": false}` when `OSINT_DEBUG` is not truthy.

Problem 3: `pyproject.toml` pointed at deleted `README` instead of `README.md`, and `README.md` listed `CENSYS_API_ID`/`CENSYS_API_SECRET` while `tools/censys` reads `CENSYS_API_TOKEN`.
Fix: updated both files to match actual repo state (`LEAKS_API_URL` added too).
