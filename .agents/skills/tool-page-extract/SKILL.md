---
name: tool-page-extract
description: Universal passive HTML pivot extractor (tools/page_extract/) using httpx, html.parser, core/ioc.py, and avatar pHash.
---

# tool-page-extract

- `tools/page_extract/`: PEP 723 script (`httpx`, `pillow`, `imagehash`), accepts `profile_url` and `url`.
- Passive GET via `OSINT_PROXY`, archives raw HTML to `vault/<sha256>.bin`.
- Returns `status: "unknown"` on `403`/`429`/`5xx`, captcha markers, or empty JS/SPA shells (suggest `Open URL` + clipper).
- Extracts `og:title`, `og:description`, `rel="me"` (`profile_url`), external links (capped at 15), IOCs via `core.ioc.extract_iocs` (skips `domain` noise), and downloads `og:image` locally to compute `sha256` + `pHash` (no external hotlinking).
- Emits pivots with `edge_type: "MENTIONED_IN"` and `auto_expand: false`.
