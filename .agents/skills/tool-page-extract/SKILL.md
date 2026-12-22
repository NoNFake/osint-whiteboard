---
name: tool-page-extract
description: Universal passive HTML pivot extractor (tools/page_extract/) using httpx, html.parser, core/ioc.py, and avatar pHash.
---

# tool-page-extract

- `tools/page_extract/`: PEP 723 script (`httpx`, `pillow`, `imagehash`), accepts `profile_url` and `url`.
- Passive GET via `OSINT_PROXY`, archives raw HTML to `vault/<sha256>.bin`.
- Structured public API fast-paths for **GitHub** (`api.github.com/users/{u}` + `/social_accounts`) and **GitLab** (`gitlab.com/api/v4/users?username={u}`): extracts `display_name`, `location` (GEO), `company`, `email`, `blog`/`website_url`, `twitter`, `social_accounts`, `avatar_phash`, and runs `core.ioc.extract_iocs(bio)`.
- Gotcha: never put bare `"captcha"` in `BOT_MARKERS` — normal GitHub/web HTML includes `"captcha"` in JS/templates, falsely triggering `challenge_or_spa`. Match strict interstitial phrases only.
- Generic HTML extraction also parses `mailto:`, `tel:`, `itemprop` (`homeLocation`, `address`, `email`, `telephone`, `url`, `sameAs`), and `application/ld+json` (`Person`/`ProfilePage`).
- Emits pivots with `edge_type: "MENTIONED_IN"` and `auto_expand: false`.
