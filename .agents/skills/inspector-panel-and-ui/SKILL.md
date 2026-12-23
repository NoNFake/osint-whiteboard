---
name: inspector-panel-and-ui
description: Right-side node Inspector drawer (provenance, sha256 vault preview, confidence, sensitivity toggle, edges, comments), RESTRICTED card badge, and clearer right-rail labels.
---

# inspector-panel-and-ui

Problem: analysts had to dig through context menus/modals to see `origin_source`, `evidence_url`, `sha256`, `valid_from/to`, edges, and comments; `sensitivity=restricted` had no visual indicator on cards; right-rail buttons used cryptic 3-letter codes (`FIT LAY TIM UNK DRK EXP`).
Fix:
- `core/db.py` + `api.py`: `update_node` / `NodePatch` now accept `sensitivity` (`normal` | `restricted`).
- `index.html`: added `#inspectorPanel` (auto-opens on single-node selection) with confidence select, `RESTRICTED` toggle, provenance fields, `Copy`/`Vault` buttons for `sha256`, clickable edges, and quick comments; added red dashed border + `RES` badge on restricted cards; renamed right-rail buttons to `Fit`, `Lay`, `Time`, `Queue`, `Dorks`, `Export`.
