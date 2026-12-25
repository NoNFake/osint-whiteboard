---
name: linkedin-profile-tool
description: tools/linkedin fetches a public LinkedIn guest-view profile via scrapier.io, emits pivots, and archives the avatar with pHash.
---

# linkedin-profile-tool

- **Goal**: turn a `profile_url`/`url` node for `linkedin.com/in/<slug>` into structured public profile data without logging in or touching `linkedin.com` directly (this host gets HTTP 999/authwall).
- **Implementation**:
  - `tools/linkedin/manifest.json`: accepts `profile_url`, `url`; `pure_osint`; `serial`; cache TTL 86400; timeout 60.
  - `tools/linkedin/run.py`: POST `{"handle": slug, "hp": ""}` to `https://scrapier.io/api/tools/linkedin-profile/` with `Origin`/`Referer` headers; honours `OSINT_PROXY`; saves raw response to `vault/`; emits `display_name`, `location`, `company` (experience + education), About/headline IOC pivots (`email`, `phone`, `username`, etc.), and `image` via `snapshots/<sha256>.<ext>` with `phash`/`stddev`.
  - Evidence keeps the full profile payload: `headline`, `about`, `experience`, `education`, `skills`, `languages`, `awards`, `badges`, `posts`, `articles`, `similar`, `followers`, `connections`, `scrapedAt`, viewer `rateLimit`.
  - `index.html`: LinkedIn URL node context menu has `Fetch LinkedIn profile` (runs the tool in place); the `linkedin` Tool Card renders `.li-summary` (avatar, name, headline, location, followers/connections, experience, education, skills, About) plus pivot chips and a `Full profile` button that opens `liDetailHtml()` in the existing modal (experience, education, skills, languages, awards, badges, Activity, similar profiles, pivots). Unknown/429 card shows `liErrorHtml()` with reason, `rateLimit.resetAt` and a `Retry` button that re-posts the job for the same node. Nothing opens external tabs.
- **Gotchas**:
  - Scrapier free tier allows only ~1–2 lookups per hour; HTTP 429 body carries `rateLimit.resetAt`. `run.py` returns `unknown` with manual Wayback/archive.today/Google/Bing links instead of failing. `core/db.py::get_cached_job` does not cache `unknown` results, and `index.html` Check menu excludes `unknown` from `(done)` so retries stay checked.
  - `index.html` only shows/runs `linkedin` for nodes matching `/linkedin\.com\/in\//i` (never wastes a job on GitHub/Chess/etc.), and `ENTITY_TYPES` includes `company` and `location`.
  - `archive_avatar` checks `http://`/`https://` scheme and caps reads at 5 MB.
  - Zero-arg `uv run tools/linkedin/run.py` runs `_self_check()`.
  - Scrapier sometimes returns `headline: null` or empty `experience`; SocialFetch free viewer (`socialfetch.dev/tools/linkedin-profile-viewer`) has richer fields but no simple unauthenticated API.
  - No CSRF/auth needed for the endpoint; don't send POST without `Origin`/`Referer`.
- **Verify**:
  ```bash
  uv run tools/linkedin/run.py https://linkedin.com/in/yurii-klymenko-9abb4429a --vault-dir /tmp/vault
  ```
  Offline parser check: feed a saved viewer response to `build_result(slug, parsed, raw, 200, Path(...))`; asserts pivots `display_name`, `location`, `company`, `image`.
