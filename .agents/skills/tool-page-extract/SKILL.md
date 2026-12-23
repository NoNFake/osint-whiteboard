---
name: tool-page-extract
description: Universal passive HTML pivot extractor (tools/page_extract/) using httpx, html.parser, core/ioc.py, and avatar pHash.
---

# tool-page-extract

- `tools/page_extract/`: PEP 723 script (`httpx`, `pillow`, `imagehash`), accepts `profile_url` and `url`.
- Passive GET via `OSINT_PROXY`, archives raw HTML to `vault/<sha256>.bin`.
- Structured public API fast-paths for **GitHub** (`api.github.com/users/{u}` + `/social_accounts` + profile README `/repos/{login}/{login}/readme`) and **GitLab** (`gitlab.com/api/v4/users?username={u}`): extracts `display_name`, `location` (GEO), `company`, `email`, `blog`/`website_url`, `twitter`, `social_accounts`, README links (LinkedIn, Telegram, LeetCode, etc.), `avatar_phash`, and runs `core.ioc.extract_iocs(bio/readme)`.
- Generic HTML extraction also classifies plain-text URLs (social hosts -> `profile_url`, others -> `url`), parses `mailto:`, `tel:`, `itemprop`, `application/ld+json`, and filters CSS/JSON-LD `@` noise (`@property`, `@author`, `@context`, `@media`, etc.).
- Emits pivots with `edge_type: "MENTIONED_IN"` and `auto_expand: false`.
