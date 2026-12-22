---
name: ui-redesign-v2
description: Interactive 3-layer HTML/SVG/JS whiteboard UI (branch feat/ui-redesign-v2) replacing Sigma.js with draggable cards, Tool Cards, left-to-right tree layout, and Pencil strokes.
---

# ui-redesign-v2

Branch: `feat/ui-redesign-v2` (do NOT merge into `main` until user explicitly approves).

- **D1 (`core/db.py`, `api.py`)**: idempotent `ALTER TABLE` adds `x`, `y`, `pinned` to `nodes`/`jobs`; new `drawings` table; endpoints `PATCH /api/nodes/positions`, `PATCH /api/nodes/{id}/type`, `DELETE /api/nodes/{id}`, `POST /api/drawings`, `DELETE /api/drawings/{id}`.
- **Selection & sharp zoom**: marquee box selection (`#marquee`), Shift+click toggle, multi-node drag with single debounced position save, `Ctrl+A`, `Delete`/`Backspace`. Uses CSS `zoom` with `left: vx/vz; top: vy/vz` (no `will-change: transform` / `translate3d`) so zoomed DOM text and borders stay vector-sharp instead of stretching a 1× GPU bitmap. Styled to match `osint-whiteboard-v1` (`#09090b`, `#18181b`, system sans-serif, indigo `#6366f1` selection ring).
