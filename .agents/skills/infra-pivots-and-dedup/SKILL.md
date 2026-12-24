---
name: infra-pivots-and-dedup
description: Remove duplicate tools/maigret/ (superseded by core/username_scan.py) and add stdlib PEP 723 tools/crt_sh/ and tools/trackers/ plugins.
---

# infra-pivots-and-dedup

- **Decision**: Removed `tools/maigret/` (`index.html` already marked it `(dup)` next to `core/username_scan.py`). Historical `maigret` rows remain untouched in `osint.db`.
- **Added**:
  - `tools/crt_sh/`: passive Certificate Transparency subdomain pivot via `crt.sh` JSON API (stdlib only, capped at 100 hosts).
  - `tools/trackers/`: passive HTML regex pivot for GA4, UA, GTM, AdSense, and Yandex Metrika IDs (stdlib only).
- **Gotchas**: Both tools run self-checks when called with zero CLI args (`uv run tools/crt_sh/run.py`).
