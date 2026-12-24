---
name: ui-refined-matrix
description: Refined x Matrix-scan theme for index.html — monospace, monochrome white accent, glass panels, confidence as left stripe, type glyphs via data-type.
---

# ui-refined-matrix

**Goal:** apply the Matrix-scan look (mono, uppercase micro-labels, white = found, amber = unknown) across the whole UI, plus "Refined" polish.

**Implementation**
- One override block at the end of `<style>` ("Refined x Matrix-scan theme"); old rules untouched -> easy revert.
- Blue accent `#6c8cd5` / `108,140,213` globally replaced with white (CSS + canvas edges + minimap).
- Confidence = 2px left stripe (high white, medium gray, low amber), no background tint.
- `el.dataset.type = n.type` on node cards -> per-type glyph via `.node-card[data-type=..] .node-type::before`.
- Glass panels: `backdrop-filter: blur(12px)` on panels, dock, menus, modal.
- Fonts are local stack only (JetBrains Mono -> ui-monospace), no CDN (OPSEC/offline).

**Gotchas**
- Keep `--muted` >= `#9a9aa1`; darker made type headers, chevrons, delete icons unreadable.
- Notes keep sans font for longer free text.
