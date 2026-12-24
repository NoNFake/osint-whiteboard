---
name: figma-group-frames
description: Figma-style translucent background group frames rendered behind nodesLayer for existing clusters, with clickable/draggable headers that select and move all member nodes together.
---

# figma-group-frames

- **Goal**: Visually wrap selected nodes into a Figma-like background frame with a title header without adding new DB tables or API endpoints.
- **Decision**: Reused existing `clusters` + `nodes.cluster_id` + `PATCH /api/nodes/positions`. Added `#groupsLayer` (`z-index: 0`) behind `#nodesLayer` (`z-index: 1`) and `renderGroups()` in `index.html`.
- **Behavior**:
  - Frame bounds auto-fit visible member nodes with padding (`PAD_X: 20`, `PAD_TOP: 40`, `PAD_BOT: 20`) and resize live during node drag.
  - Frame body uses `pointer-events: none` so normal canvas panning/box-selection keeps working; `.group-header` handles click (select group) and drag (move group + undo entry).
- **Gotchas**: Color tint uses native CSS `color-mix(in srgb, ...)`.
