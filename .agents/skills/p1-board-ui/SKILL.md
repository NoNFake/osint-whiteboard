---
name: p1-board-ui
description: Single-file monochrome Sigma.js/Graphology board (index.html) with context menu, IOC import, edge filters, merge/split, and SSE updates.
---

# p1-board-ui

- `index.html`: served at `GET /`, no Vite or `node_modules` (uses `graphology@0.25.4` + `sigma@2.4.0` UMD from CDN).
- Monochrome graphite palette (`#0F0F10`, `#18181B`, `#27272A`, `#E4E4E7`, `#71717A`).
- Context menu on node click: `Check`, `Edit text`, `Comment on the canvas`, `Data source` (lazy `/api/vault/{sha256}`), `Confidence level`, `Make a cluster`, `Add to cluster`.
- Sidebar: Add Node, Edge-type filters, Clusters, Jobs with `Rollback`, Edges with `×` (Split).
- Live refresh via `EventSource("/api/events")`.
