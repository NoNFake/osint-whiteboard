---
name: instagram-audience-tool
description: tools/instagram automatically pulls followers and following via Instagram's logged-in web API using INSTAGRAM_SESSIONID, saves full lists to vault/, and emits FOLLOWED_BY/FOLLOWS username pivots plus in-board list modals.
---

# instagram-audience-tool

- **Goal**: from an Instagram profile URL or username, fetch the profile counts and paged `followers` + `following` lists automatically, put `username` nodes on the board, and let the Tool Card browse all users without browser tabs.
- **Verified facts (Dec 2026)**:
  - Logged-out `GET /api/v1/friendships/<pk>/followers/` and `/following/` return `401 {"require_login": true}` on both `www.instagram.com` and `i.instagram.com`; public `web_profile_info` also returned `404` HTML from this datacenter IP. The public profile HTML still contains `"xig_user_by_username"` JSON: `pk`, `username`, `full_name`, `biography`, `follower_count`, `following_count`, `is_private`, `is_verified`, `followed_by_viewer` — `parse_profile_html()` regexes within 80k chars after that marker.
  - Logged-in flow: warm up `https://www.instagram.com/` for `csrftoken`, set cookie `sessionid`, send `X-IG-App-ID: 936619743392459`, `X-CSRFToken`, `X-Requested-With: XMLHttpRequest`, referer. App API pages use `count=50` and `max_id`; response has `users[]` (`pk`, `username`, `full_name`, `is_private`, `is_verified`) and `next_max_id`.
- **Implementation**:
  - `tools/instagram/manifest.json`: accepts `profile_url`, `url`, `username`; `mode: byok`, `env_key: INSTAGRAM_SESSIONID`; `serial`; cache 86400; timeout 1800.
  - `tools/instagram/run.py`: `api_get_json()` tries `www.instagram.com` then `i.instagram.com`; maps 401/`require_login` → `login_required`, `/challenge` → `checkpoint_required`, 429 → `rate_limited`; `collect_relationship()` dedupes by pk/username, stops on `next_max_id` missing or `INSTAGRAM_MAX_ACCOUNTS` cap, sleeps `random.uniform(2.0, 5.0)` between pages; `lookup()` saves non-empty lists as JSON to `vault/<sha>.bin`, emits `username` pivots with `FOLLOWED_BY` (followers) and `FOLLOWS` (following), evidence counts/sha/paths/errors.
  - `index.html`: `EDGE_TYPES` includes `FOLLOWS` / `FOLLOWED_BY`; URL context menu has `igQuick` → **Fetch IG followers + following**; `toolAllowedOnNode()` gates `instagram` to username nodes and instagram.com/<user> URLs; Tool Card `.ig-card` renders `igSummaryHtml()` with **Followers (N)** / **Following (M)** buttons that call `openIgListModal()` and read `/api/vault/<sha>?raw=1`; error state uses `igErrorHtml()` + Retry.
- **Gotchas**:
  - Default `INSTAGRAM_MAX_ACCOUNTS=1000` per list (0 = unlimited, hard 500-page guard). Reaching the cap sets `*_complete=false` and `*_stopped_reason=max_accounts`.
  - Private target returns `unknown` + `reason=private_profile` unless `followed_by_viewer` is true.
  - Missing/invalid session: UI shows `(no key)` when env is missing (runner BYOK gate); expired session returns `unknown` reason `login_required`.
  - Followers/following can be huge; the 2–5 s delay and ~200 req/h/IP ceiling mean large lists take a long time and risk checkpoint/ban on the session account. Prefer a throwaway account; never put a password in env.
- **Verify**:
  ```bash
  uv run tools/instagram/run.py          # self-check: parse, pagination, cap, pivots, missing session
  INSTAGRAM_SESSIONID='…' uv run tools/instagram/run.py https://www.instagram.com/nasa/ --vault-dir /tmp/vault
  ```
  UI: temp DB + uvicorn + seed found result; check `.ig-card`, both list modals via `/api/vault/<sha>?raw=1`, and right-click menu button.
