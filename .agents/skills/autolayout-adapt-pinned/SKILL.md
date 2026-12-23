---
name: autolayout-adapt-pinned
description: Adapt index.html autoLayout() around manually moved (pinned) cards, anchoring unpinned subtrees to the dragged parent with nearest-free collision avoidance; Shift+click resets all.
---

# autolayout-adapt-pinned

Problem: clicking **Auto-layout** / **Lay** called `autoLayout(true, false)`, snapping manually dragged (`pinned`) cards back to computed positions.

Fix (`index.html`):
- Normal click calls `autoLayout(false, false)`: keeps `pinned` cards where dragged, anchors unpinned subtrees to `parent.x + parent.w + GAP_X_TREE`, centers children vertically on `parent.y + parent.h / 2`.
- Collision avoidance uses `findFreeY()` (checks up vs down against `occupied` rects with `PAD = 12`, picks nearest non-overlapping Y).
- Records `undoStack` when `!onlyMissing` so both normal and Shift auto-layout support `Ctrl+Z`.
- `Shift+click` runs `autoLayout(true, false)` for a full tree reset (unpins all cards).
