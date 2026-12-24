---
name: ui-refined-matrix
description: Quiet tool theme for index.html — plain sans chrome, sentence case, status by text colour only; Matrix scan widget stays the single loud element. Lists the "AI-looking" tells to avoid.
---

# ui-refined-matrix

**Goal:** non-generic UI. Follows anthropics/skills `frontend-design`: spend boldness in one place (Matrix scan widget), keep the rest quiet.

**Rejected by user (do NOT bring back)**
- Inset/left accent stripes (active case, confidence stripe on cards).
- Outlined coloured pills/badges (`ERROR`, `FOUND`, `H/M/L`).
- Bordered icon buttons (☆ ×), ALL-CAPS tracked button labels.
- Status dots (status bar, job list, layers).
- Also avoided: glass/blur, `#` eyebrows, glyph prefixes, mono for UI chrome.

**Implementation**
- One override block at end of `<style>` ("Quiet tool theme").
- Sans for chrome, mono only for data (node values, chips, raw, job target, scan).
- Buttons ghost by default, hover bg; `.active` = slightly lighter bg; `.primary` = filled light.
- Status = text colour: neutral ok, amber warn, red error. `.badge` lowercased + `::first-letter` upper.
- Confidence: word `high`/`low` as text, `medium` hidden.
- Row actions (☆ ×) hidden until hover; delete turns red only on hover.
- Blue accent replaced with neutral light grey everywhere (CSS + canvas + minimap).
- Dynamic dot grid on `#viewport` (`updateGrid()`): tracks `vx`/`vy`/`vz` 1:1 with fixed world spacing `32 * vz` (NO power-of-2 doubling, which looked like dots multiplying), centers dot via `radial-gradient(circle, ...)` shifted by `-step/2`, clamps dot radius `[0.84, 2.1]px`, and smoothly fades alpha from `0.09` at `0.6x` down to `0` at `0.25x` (`backgroundImage: none` below `0.25x`).
- Zoomed-out graph legibility: `renderEdges()` compensates `lineWidth` for zoom (`w / vz` capped at `10x`) and boosts alpha below `0.45x`. Removed `will-change: transform`, `content-visibility: auto`, and `#world.lod-low` so text/images stay visible continuously at all zoom levels (no pop-in) and re-rasterize sharply when zoomed in.
- Zoom range `0.08–3.0`, keyboard zoom `=`/`+` and `-` (1.25× step around viewport center).
