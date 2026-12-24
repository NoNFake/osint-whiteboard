---
name: proxy-rotation-and-contract
description: Round-robin PROXY_POOL rotation in core/username_scan.py, unified SAME_AVATAR/CONTRADICTS edge types and high/medium/low confidence in core/db.py and index.html.
---

# proxy-rotation-and-contract

- **Problem**: `core/username_scan.py` always used `PROXY_POOL[0]` instead of rotating; `core/db.py` mixed lowercase `same_avatar` and float confidence `"0.85"` with `UPPERCASE` edge types and `high/medium/low` confidence.
- **Fix**:
  - `core/username_scan.py`: `_proxy_kw()` now cycles `PROXY_POOL` via `itertools.cycle` (rebuilt when env string changes).
  - `core/db.py`: `SAME_AVATAR` + `"high"`, added `CONTRADICTS` to `EDGE_TYPES`, idempotent SQL migration in `connect()`.
  - `index.html`: updated `EDGE_TYPES`, highlight check, and status label.
- **Gotchas**: Keep `max_depth` / `scope_note` documented as informational until scope enforcement is actually requested.
