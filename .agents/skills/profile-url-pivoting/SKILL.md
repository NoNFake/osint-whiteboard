---
name: profile-url-pivoting
description: Context-menu quick actions (Open URL, Extract domain, Copy URL) for profile_url and url nodes in osint-whiteboard.
---

# profile-url-pivoting

- `index.html`: for `profile_url` and `url` nodes, `#urlQuick` exposes:
  - `Open URL`: opens with `noopener,noreferrer` (no `Referer` leak).
  - `Extract domain`: manual-only pivot creating a `domain` node + `MENTIONED_IN` edge via `POST /api/cases/{id}/edges` (prevents polluting the graph with platform domains like `gitlab.com`/`tiktok.com`).
  - `Copy URL`: copies URL to clipboard via `navigator.clipboard.writeText`.
- `api.py`: added `POST /api/cases/{case_id}/edges`.
