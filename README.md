# osint-whiteboard

Local OSINT graph board. It uses FastAPI, SQLite (WAL/FTS5), and one HTML/Canvas file (`index.html`). It does not use a build step or `node_modules`.

<p align="center">
  <img src="docs/preview.jpeg" alt="osint-whiteboard screenshot" />
</p>

## Features

- **Whiteboard UI (`index.html`)**
  - Quiet dark interface. Status shows as text color. The Matrix scan widget is the main visual accent.
  - Camera-locked dot grid. The dots move and scale with the board. They fade out when you zoom below `0.6x` to prevent noise.
  - Zoom range is `0.08x` to `3.0x`. Edge width adjusts to zoom so graphs stay visible from far away.
  - Pan with middle mouse button, `Shift` + drag, or `Space` + drag. Zoom with the mouse wheel, `=`/`+`, or `-`.
  - Left-to-right tree auto-layout (`root -> tool job -> found nodes`). It keeps manually moved (pinned) cards in place. `Shift` + click resets all positions.
  - **Layers** tree in the left sidebar: expand, collapse, click to focus, multi-select, right-click menu, and drag-and-drop.
  - **Inspector** panel on the right: source details, local `vault/` preview, confidence level, `restricted` toggle, edges, and comments.
  - Box selection, bulk context-menu actions (`Confidence level`, `Check`, `Cluster`, `Wrong type?`, `Delete`), and `Ctrl+Z` undo for deletes, moves, and layout.
  - Pencil and Eraser tools, Timeline chart, Unknown review queue, Google Dorks builder, and case pinning/deletion.
  - Minimap in the bottom-right corner. Click or drag it to move the camera.

- **Username scanner (`core/username_scan.py`)**
  - Async scanner with `curl_cffi` (`impersonate="chrome"`) and the WhatsMyName database (`wmn-data.json`).
  - Each check returns one of three states: `found`, `not_found`, or `unknown`.
  - Profile extractors for GitHub, Chess.com, Hugging Face, Roblox, and LeetCode.
  - Live `<canvas>` scan matrix streamed over SSE inside the `username_scan` tool card.
  - Batch scan for multiple selected `username` nodes (3 concurrent scans).

- **Passive pivoting and local data**
  - `tools/page_extract`: reads GitHub REST, `/social_accounts`, profile README, GitLab API, LeetCode GraphQL, Twitch (`api.ivr.fi`), and generic HTML (`og:*`, JSON-LD, `itemprop`, `mailto:`, `tel:`, `rel=me`, IOCs).
  - `tools/linkedin`: reads a public LinkedIn profile via the `scrapier.io` guest-view endpoint, and falls back to the same guest view through Google Translate's web proxy (`www-linkedin-com.translate.goog`, JSON-LD `Person`) when Scrapier returns 429/fails. Emits name, location, company/school, About IOCs, and a local avatar snapshot with pHash; keeps experience, education, posts, and viewer metadata in evidence. No login, no direct LinkedIn request. Right-click a LinkedIn URL node → **Fetch LinkedIn profile**; the Tool Card renders the profile inline and **Full profile** opens the complete dossier modal on the board (no browser tabs). If both sources fail, the card shows the reason/reset time and a **Retry** button.
  - `tools/instagram`: resolves the public profile from `xig_user_by_username` HTML data, then fetches followers + following. Without an account it drives the Picuki followers/following viewer (`picuki.site`, no login) in headless Chrome via Playwright and captures the `api-wh.picuki.site` JSON pages (`maxId` Show more loop). With `INSTAGRAM_SESSIONID` set it first tries the direct logged-in web API (`friendships/<pk>/followers|following`, `count=50`, `max_id`, 2–5 s delay) and falls back to the mirror on 401/429/checkpoint. Full lists go to `vault/`; `username` nodes are emitted with `FOLLOWED_BY` / `FOLLOWS` edges. Right-click an Instagram URL node → **Fetch IG followers + following**; the card shows counts, source (`Picuki mirror` / `Instagram API`) and **Followers (N)** / **Following (M)** open searchable in-board modals. Picuki caps huge accounts (`followers_mirror_limited`, `stopped_reason=mirror_limit`), normal profiles paginate fully. Default cap `INSTAGRAM_MAX_ACCOUNTS=1000` per list (`0` = unlimited, 500-page guard).
  - `display_name` pivoting: UA/RU transliteration, username pattern generator, context Google Dorks, `local_dumps`, and `github_commits`.
  - Nick variants generator (`core/norm.py`): right-click a `username` node and select **Generate nick variants** to add and scan similar handles.
  - Local `image` nodes save to `snapshots/<sha256>.<ext>`. The board sends zero external image requests on load.
  - Perceptual hash (`pHash`) links matching avatars with `same_avatar` edges (Hamming distance `<= 6`). Includes reverse image search links and `exiftool` + `tesseract` output.
  - Bulk IOC paste modal extracts entities via `core/ioc.py`. (`POST /api/clip` remains available for local scripts.)
  - Regex IOC extractor (`core/ioc.py`) ignores date timestamps.

- **Export and debug HUD**
  - Export a case with `GET /api/cases/{id}/export?format=md|json`. Nodes with `sensitivity="restricted"` are removed.
  - Live Perf HUD: start with `OSINT_DEBUG=1` or open `?debug=1`. Toggle it with `F2` or `Ctrl+Shift+D`.

## Requirements

- Python 3.13 or newer
- [`uv`](https://docs.astral.sh/uv/)

Optional CLI tools:
- `exiftool` and `tesseract` (for image metadata and OCR)
- `rg` (for `local_dumps`)
- `uvx` (for `maigret`)
- Google Chrome or Chromium (for `tools/instagram` Picuki mirror; `CHROME_PATH` overrides auto-detect; Playwright is installed by the tool's inline dependencies)

## Quick Start

1. Install dependencies:
   ```bash
   uv sync
   ```
2. Start the server:
   ```bash
   uv run uvicorn api:app --reload --timeout-graceful-shutdown 1
   ```
3. Open `http://127.0.0.1:8000` in your browser.

To enable the Perf HUD, run:
```bash
OSINT_DEBUG=1 uv run uvicorn api:app --reload --timeout-graceful-shutdown 1
```

## Environment Variables

Set optional variables in `.env` (ignored by git):

- **Proxy (used by `core/username_scan.py`):** `PROXY_POOL` (comma-separated list), `OSINT_PROXY`
- **BYOK tool keys:** `SHODAN_API_KEY`, `CENSYS_API_TOKEN`, `LEAKS_API_KEY`, `LEAKS_API_URL`, `TGSTAT_TOKEN`
- **Instagram audience (optional):** `INSTAGRAM_SESSIONID` (the `sessionid` cookie of a logged-in instagram.com account; if set, the direct web API is tried first and the Picuki mirror is the fallback; if unset, the Picuki mirror is used directly), `INSTAGRAM_MAX_ACCOUNTS` (per list, default `1000`; `0` removes the cap, 500-page guard), `CHROME_PATH` (Chrome/Chromium binary for the headless mirror)
- **Debug:** `OSINT_DEBUG=1`

## Project Files

```text
api.py                 FastAPI backend (REST, SSE, snapshots, vault, export)
index.html             Single-file HTML/Canvas whiteboard UI
core/
  db.py                SQLite WAL/FTS5 schema, ingest, cache, rollback, pHash links
  ioc.py               Regex IOC extractor
  norm.py              Entity normalization, UA/RU transliteration, nick/handle variants
  runner.py            Subprocess tool plugin runner
  sse.py               Batched SSE event bus
  username_scan.py     Async curl_cffi + WhatsMyName scanner
tools/                 23 OSINT plugins (manifest.json + run.py)
tests/stress_1000.py   1,200-node / 1,500-edge SQLite and SSE stress test
docs/preview.jpeg      Board screenshot
```

## Tools (`tools/`)

- **Pure OSINT / passive (19):** `page_extract`, `linkedin`, `instagram`, `whois_dns`, `crt_sh`, `trackers`, `urlscan`, `wayback`, `tg_web`, `vk_open`, `github_commits`, `ghunt_gravatar`, `holehe`, `phone_offline`, `email_headers`, `exif_docs`, `media_local`, `local_dumps`, `crypto_trace`
- **BYOK (4):** `shodan`, `censys`, `leaks_byok`, `tgstat`

## Tests

```bash
uv run python -m core.ioc
uv run python -m tests.stress_1000
```

## Security and Privacy

- `.gitignore` excludes `osint.db*`, `vault/`, `snapshots/`, `perf.log`, and `.env`.
- `api.py` has **no authentication**. Do not expose port `8000` directly to the internet. Put Cloudflare Access or HTTP Basic Auth in front of it if you host it remotely.
- Sites with login walls or anti-bot gates return `unknown` (`login_wall`) with manual links from `page_extract`. For public LinkedIn profiles run the `linkedin` tool: it never logs in and never calls `linkedin.com`; it reads the logged-out guest view through the `scrapier.io` viewer, then falls back to the Google Translate proxy (JSON-LD) when Scrapier rate-limits (HTTP 429). Only when both fail does it return `unknown` with manual links.
- Instagram's own followers/following endpoints are login-gated (`401 require_login`). `tools/instagram` works without an account by loading the public Picuki viewer in headless Chrome and reading its JSON pages; it only sends `INSTAGRAM_SESSIONID` when that env var is set (never a password). Picuki samples very large accounts (`mirror_limit`) and asks for a ~30 s pause between bursts; both paths keep partial pages and record the error in evidence.

## License

MIT. See [LICENSE](LICENSE).
