---
name: clean-edges-and-spacing
description: Replace heavy braided S-curve dashed edges and top/bottom horzOverlap jumps with thin low-opacity fan lines and wider branch spacing in index.html.
---

# clean-edges-and-spacing

Problem: `edgeEndpoints()` drew thick cubic S-curves (`k` up to 180px) plus `horzOverlap` vertical top/bottom jumps; unselected `strokeBatch` used heavy `1.2px` solid and `1.15px` dashed lines that braided into visual noise on dense fans.
Fix (`index.html`):
- Removed `horzOverlap` top/bottom detour; always connect facing left/right midpoints with a gentle fan curve (`k = clamp(dx * 0.28, 24, 72)`).
- Lowered unselected edge weight/opacity (`0.9px`, `rgba(..., 0.22 / 0.28)`, solid); bright `#6c8cd5` only on selection/`same_avatar`.
- Widened tidy tree gaps (`GAP_X_TREE = 180`, `BRANCH_GAP = 72`, `ROOT_GAP = 120`, `LEAF_GAP = 14`).
