---
name: figma-group-frames
description: Figma-style translucent background group frames rendered behind nodesLayer for existing clusters, with clickable/draggable headers that select and move all member nodes together.
---

# figma-group-frames

- **Goal**: Visually wrap selected nodes into a Figma-like background frame with a title header without adding new DB tables or API endpoints.
- **Decision**: Reused existing `clusters` + `nodes.cluster_id` + `PATCH /api/nodes/positions`. Added `#groupsLayer` (`z-index: 0`) behind `#nodesLayer` (`z-index: 1`) and `renderGroups()` in `index.html`.
- **Behavior**:
  - Frame bounds auto-fit visible member nodes with uniform padding (`18px`) and resize live during node drag.
  - `.group-header` sits cleanly above the frame (`top: -26px; left: 0;`) and per-card `.cluster-pill` badges were removed from `node-card` so nothing overlaps or blocks pointer events on the header.
  - Both `.group-frame` background and `.group-header` share `startGroupDrag()` (`pointer-events: auto; cursor: grab;`) to drag all member nodes **without** selecting them.
  - Inline editing directly in `.group-header` (no modal): click the color dot (`<input type="color">`) for live tint + `PATCH /api/clusters/{id}`, double-click the title to rename inline (`Enter`/blur saves, `Esc` cancels).
- **Gotchas**: Never call `renderGroups()` inside `startGroupDrag`'s `onpointermove` — clearing `#groupsLayer.innerHTML` destroys the dragged handle and breaks pointer capture. Update `frame.style.left`/`top` directly using `parseFloat(frame.style.left`/`top)` (NOT stale closure `minX`/`minY`) and call `renderGroups()` once on `onpointerup`. Color tint uses native CSS `color-mix(in srgb, ...)`.
