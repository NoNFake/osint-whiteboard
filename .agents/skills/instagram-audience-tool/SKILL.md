---
name: instagram-audience-tool
description: tools/instagram fetches followers/following without an account via the Picuki viewer in headless Chrome (JSON pages), or directly via INSTAGRAM_SESSIONID when set; saves vault lists, emits FOLLOWED_BY/FOLLOWS username pivots and in-board list modals.
---

# instagram-audience-tool

- **Goal**: from an Instagram profile URL or username, fetch public profile counts plus followers and following automatically, with no Instagram account by default, and put everything on the board.
- **Two data paths**:
  1. **No-account mirror (default)**: Playwright + system Chrome (`/usr/bin/google-chrome-stable` or `CHROME_PATH`) opens `https://picuki.site/instagram-{followers,following}-viewer`, fills `.main-form__input`, clicks `.main-form__field-download` (or `button.follow-list__button--more` for pagination), and a `page.on("response")` listener captures JSON from `api-wh.picuki.site/api/v1/instagram/followers` / `/followings`. Response shape: `result.users[]` (`pk`, `username`, `full_name`, `is_private`, `is_verified`), `has_more`, `next_max_id`, `should_limit_list_of_followers|followings`. Private target → `{"success":false,"message":"This page is private"}`. Huge accounts get `should_limit_list_of_followers:true` (e.g. NASA → 48 users, `mirror_limit`). Wait ~1.5 s after page load for Vue hydration before filling; listen to response events rather than `page.expect_response` (it timed out in this flow). Picuki asks ~30 s pause when hit repeatedly; wait for button enabled and map cooldown to `mirror_cooldown`.
  2. **Direct API (optional `INSTAGRAM_SESSIONID`)**: public profile HTML from `xig_user_by_username` (works anonymously; an invalid sessionid cookie makes IG redirect to homepage, so fetch that HTML anonymously). Logged-in calls warm up `instagram.com` for `csrftoken`, set cookie `sessionid`, send `X-IG-App-ID: 936619743392459`, `X-CSRFToken`; page `friendships/<pk>/followers|following/?count=50&max_id=…` (2–5 s delay). Logged-out calls return `401 {"require_login": true}`. If direct returns non-found or auth/rate error, `lookup()` falls back to Picuki and records `primary_failure`.
- **Implementation**:
  - `tools/instagram/manifest.json`: accepts `profile_url`, `url`, `username`; `mode: pure_osint`; serial; cache 86400; timeout 1800. Dependencies in run.py: `curl-cffi`, `playwright`.
  - `tools/instagram/run.py`: `lookup()` → direct if `INSTAGRAM_SESSIONID` set and found → `lookup_mirror()` otherwise. `finalize_result()` saves each non-empty list as JSON to `vault/<sha>.bin`, emits `username` pivots (`FOLLOWED_BY` for followers, `FOLLOWS` for following), evidence includes `via`, `source`, counts, `*_fetched`, `*_complete`, `*_error`, `*_stopped_reason`, `*_mirror_limited`, `*_pages`, vault sha/path, `primary_failure`.
  - `index.html`: `EDGE_TYPES` includes `FOLLOWS`/`FOLLOWED_BY`; `igQuick` context menu → **Fetch IG followers + following**; Tool Card `.ig-card` uses `igSummaryHtml()` (source label, counts, **Followers (N)** / **Following (M)** → `openIgListModal()` reading `/api/vault/<sha>?raw=1`) and `igErrorHtml()` + Retry.
- **Gotchas**:
  - Default `INSTAGRAM_MAX_ACCOUNTS=1000` per list (0 = unlimited, hard 500-page guard). Mirror follower pages are ~12/page (`followings` ~50), so large pulls are slow.
  - Mirror caps very large accounts (`mirror_limit` → partial, `*_complete=false`); state this in the card.
  - Headless Chrome popups from Picuki ads: `ctx.add_init_script("window.open = () => null;")` + `page.on("popup", close)`.
  - If Chrome is not at a known path, set `CHROME_PATH`; otherwise error `mirror_browser_unavailable`.
- **Verify**:
  ```bash
  uv run tools/instagram/run.py          # self-check, no network/browser
  env -u INSTAGRAM_SESSIONID uv run tools/instagram/run.py https://www.instagram.com/om_agrawal11/ --vault-dir /tmp/vault
  ```
  Live no-account check on 2026-12-25: found 15 followers + 42 following in ~14 s (Picuki); NASA gave 48 followers (`mirror_limit`) + 67 following. With `INSTAGRAM_SESSIONID=dummy`: direct fails `login_required`, mirror still returns found with `primary_failure`.
