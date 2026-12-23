---
name: tidy-tree-autolayout
description: Replace slot-shifting column packing in index.html autoLayout() with a recursive subtree-height LTR tidy tree so sibling branches never overlap or tangle.
---

# tidy-tree-autolayout

Problem: old `autoLayout()` packed nodes into depth columns and shifted collisions right via `findFreeSlot()`, producing either a tall vertical wall (before layout) or tangled overlapping columns (after layout).
Fix: recursive subtree-height LTR tree layout in `autoLayout()` (`index.html`):
- Each parent is centered only on its own children.
- Non-overlapping vertical bands per subtree (`LEAF_GAP = 16`, `BRANCH_GAP = 56`, `ROOT_GAP = 96`).
- Strict column X coordinates per depth (`GAP_X_TREE = 140`).
- Subtrees with children sorted above bare leaves, then by confidence and id.
- Pinned / existing nodes still honored when `!force`.
