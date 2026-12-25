# Changelog

All notable changes to `osint-whiteboard` are documented in this file.

## [Unreleased] - 2026-12-25

### Added
- **Quiet tool UI & design polish** (`feat/ui-refined-matrix`, `feat/gemini-design-polish`):
  - 3-size typography scale (`11px` / `12.5px` / `14px`) with `tabular-nums`, sentence case throughout, WCAG AA muted contrast (`#9a9a9a`).
  - Removed nested card borders, decorative pills, status dots, left accent stripes, and uppercase tracking; Matrix scan widget stays the single loud element.
  - Explicit `160ms` transitions honoring `prefers-reduced-motion`.
- **Dynamic dot grid & sharp zoom**:
  - Camera-locked dot grid on `#viewport` with continuous fade-out below `0.6x` (no power-of-2 doubling or moire).
  - Zoom-compensated edge width so graphs remain readable when zoomed out.
  - Removed `will-change: transform`, `content-visibility: auto`, and `#world.lod-low` so text and images stay visible and vector-sharp across zoom levels (`0.08x` to `3.0x`).
  - Keyboard zoom shortcuts (`=`/`+` and `-`, `1.25x` step around viewport center).
- **Keyboard shortcut `Ctrl+G`** (`feat/ctrl-g-cluster`): opens the **Make a cluster** modal for selected nodes.
- **Similar nick matching** (`feat/similar-nick-match`): normalizes handles across `username`, `display_name`, `person`, and `profile_url` nodes; displays a `match` indicator on card headers and lists matches in the Inspector with one-click focus and `SAME_AS` linking.
- **FACEIT public API extractor** (`feat/faceit-extractor`): added to `tools/page_extract/run.py` to pull games, Elo, skill level, region, country, Steam64 link (`SAME_AS`), friends (up to 15), and avatar `pHash`.
- **Nick variants generator & batch Matrix scan** (`feat/nick-variants-batch-scan`): right-click a `username` node to generate permutations and batch-scan selected handles (`concurrency = 3`).
- **Instagram & LinkedIn tools**:
  - `tools/instagram` audience tool (`feat/instagram-audience-tool`, `feat/instagram-mirror`).
  - `tools/linkedin` profile lookup tool with inline rendering and passive fallback links.
- **Loading tool cards**: instant loading card with drag support, reveal animation, and stop via `AbortController`.
- **Groups / Clusters**: inline name and color editing in group headers, drag entire group via frame background, clipboard screenshot paste (`Ctrl+V`).
- **Documentation & repo hygiene**:
  - Rewrote `README.md` in ASD-STE100 style with working `docs/preview.jpeg` screenshot.
  - Added MIT `LICENSE`, updated `pyproject.toml` description and license, added `OSINT_PLAN.md` to `.gitignore`, removed obsolete `README` and leftover empty tool dirs.

### Fixed
- **Undefined username scans** (`fix/undefined-scan-and-nick-variants`): fixed `Add & scan` passing `{ id, created }` without `value` to `startMatrixScanBatch`, added guard in `startMatrixScan`, and expanded `generate_handle_variants` (`max_variants = 48`, added wrap/echo patterns like `207art207`, `art207art`, double separators, and short alpha roots).
- **Matrix scan on `display_name`** (`fix/matrix-scan-display-name`): enabled **Matrix scan (curl_cffi)** and **Generate nick variants** for handle-like `display_name` nodes.
- **Inspector overlap**: shifted `#inspectorPanel` to `right: 88px` so it no longer overlaps `#rightRail`, and raised Provenance `sha256` / `Copy` / `Vault` row font size to `11px`.
- **Reverted** manual Instagram paste importer (`feat/instagram-passive-import`) in favor of automatic tools.
