---
name: ui-redesign-v2
description: Interactive 3-layer HTML/SVG/JS whiteboard UI (branch feat/ui-redesign-v2) replacing Sigma.js with draggable cards, Tool Cards, left-to-right tree layout, and Pencil strokes.
---

# ui-redesign-v2

Branch: `feat/ui-redesign-v2` (do NOT merge into `main` until user explicitly approves).

- **D1 (`core/db.py`, `api.py`)**: idempotent `ALTER TABLE` adds `x`, `y`, `pinned` to `nodes`/`jobs`; new `drawings` table; endpoints `PATCH /api/nodes/positions`, `PATCH /api/nodes/{id}/type`, `DELETE /api/nodes/{id}`, `POST /api/drawings`, `DELETE /api/drawings/{id}`.
- **D2–D4 (`index.html`)**: zero external CDN deps, 3-layer infinite canvas (`#edgesLayer` SVG Bezier curves, `#nodesLayer` DOM cards/Tool Cards/notes, `#drawingsLayer` SVG Pencil strokes), GPU `translate3d`/`scale`, left-to-right auto-layout respecting `pinned`, drag & debounced position save, Tool Cards (`Structured | Raw JSON` + collapsible fan), empty-canvas & node context menus (`Wrong type?`, `Remove from cluster`, `Delete`, `Search as username`, `Open URL`/`Extract domain`/`Copy URL`), collapsible left sidebar, right mini-rail, bottom dock with 6-color `Pencil` + `Eraser` + `Ctrl+Z`.
