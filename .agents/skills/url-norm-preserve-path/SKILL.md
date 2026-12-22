---
name: url-norm-preserve-path
description: Case-preserving URL normalization (core/norm.py) and profile_url support in wayback and urlscan tools.
---

# url-norm-preserve-path

- `core/norm.py`: `normalize_url()` lowercases only scheme and host, strips trailing `/` and tracking query params (`utm_*`, `fbclid`, `gclid`, `yclid`, `_ga`, `ref_src`, `igshid`), and preserves path case (avoids false 404s on case-sensitive profile URLs). Applied to both `url` and `profile_url`.
- `tools/wayback/`: accepts `profile_url`, queries CDX API with `collapse=digest&limit=20`.
- `tools/urlscan/`: accepts `profile_url`, uses passive `page.url:"..."` query when a path is present (keeps `domain:` for bare domains).
