---
name: autolayout-no-overlap
description: Prevent card overlaps in index.html autoLayout() by forcing full tree layout on button click, reserving off-screen min heights for image/cluster/tool cards, and avoiding occupied rects in onlyMissing mode.
---

# autolayout-no-overlap

Root causes:
1. `runRespectLayout` called `autoLayout(false, false)`, leaving `pinned` cards frozen at old coordinates while unpinned cards were placed right on top of them.
2. `.node-card, .tool-card` use `content-visibility:auto`, so off-screen elements report `offsetHeight === 0`. `nodeSize()` fell back to `52px` even for ~174px `image` cards (ignoring `.cluster-pill` at `top:-16px`), and `jobSize()` fell back to `104px` even for ~186px `tool-card`s with `.chips`.
3. In `onlyMissing` mode (`loadCase`), newly placed cards did not avoid rects of already-positioned cards.

Fix (`index.html`):
- `runRespectLayout` now calls `autoLayout(true, false)` (which already pushes `prev` to `undoStack`) and reports `auto-layout (Ctrl+Z to undo)`.
- `nodeSize()` reserves `minH = 176` for `image` nodes (`62` otherwise) plus `18px` when `cluster_id` is set.
- `jobSize()` reserves `minH = 186` when `result_json` contains `"pivots":[{` (`124` otherwise), and `310` for live `username_scan` cards.
- Call `for (const rk of roots) measure(rk)` explicitly before `roots.sort(...)` — with a single root, `Array.prototype.sort` never invokes the comparator, leaving `subH` empty and collapsing sibling branches onto each other.
- In `!force` mode, pre-collect `occupied` rects for kept items and push newly placed cards downward (`PAD = 12`, max 200 steps) past any overlap.
