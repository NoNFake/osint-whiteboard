---
name: tool-page-extract
description: Universal passive HTML pivot extractor (tools/page_extract/) using httpx, html.parser, core/ioc.py, and avatar pHash.
---

# tool-page-extract

- `tools/page_extract/`: PEP 723 script (`httpx`, `pillow`, `imagehash`), accepts `profile_url` and `url`.
- Passive GET via `OSINT_PROXY`, archives raw HTML to `vault/<sha256>.bin`.
- Structured public API fast-paths for **GitHub** (`api.github.com/users/{u}` + `/social_accounts` + profile README `/repos/{login}/{login}/readme`), **GitLab** (`gitlab.com/api/v4/users?username={u}`), and **LeetCode** (`leetcode.com/graphql` `matchedUser`).
- **LinkedIn** (login/anti-bot gated): never bypasses auth/anti-bot; returns `status: "unknown"`, `reason: "login_wall"`, plus manual Wayback & Google search links (pair with `Open URL` + browser clipper).
- Generic HTML extraction also classifies plain-text URLs (social hosts -> `profile_url`, others -> `url`), parses `mailto:`, `tel:`, `itemprop`, `application/ld+json`, and filters CSS/JSON-LD `@` noise (`@property`, `@author`, `@context`, `@media`, etc.).
- Emits pivots with `edge_type: "MENTIONED_IN"` and `auto_expand: false`.
