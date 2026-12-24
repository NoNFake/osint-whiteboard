---
name: viewport-culling-lod
description: Viewport culling and zoom < 0.35 LOD in index.html renderNodesAndTools() to cut DOM nodes from ~14 per card to 1 when zoomed out and skip off-screen cards.
---

# viewport-culling-lod

- **Evidence (`perf.log`)**: At 68–164 nodes (38–50 jobs), `renderNodesAndTools()` created 1,824–3,033 DOM nodes (`rn_ms` 9.2–23.4 ms, FPS 24–40), while Canvas2D edges (`re_ms`) took ≤ 0.4 ms.
- **Fix (`index.html`)**:
  - Viewport culling with world-space margin `Math.max(260, 200 / Math.max(0.08, vz))`; always keeps `selected` items and live `username_scan` cards.
  - At `vz < 0.35`, renders unselected node/tool cards as a single text `<div>` (no nested badges, images, or chip lists).
  - `applyTransform()` schedules a debounced 120 ms `renderNodesAndTools()` refresh only when cards were culled or LOD crossed `0.35`.
- **Gotchas**: Did not re-introduce CSS `will-change`/`content-visibility` (previously removed for sharp zoom). `getNodeBox()`/`getJobBox()` already fall back to default card sizes when off-screen.
