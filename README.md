# osint-whiteboard

Local-first interactive OSINT graph board. FastAPI + SQLite (WAL/FTS5) + single-file HTML/Canvas UI with no build step and no `node_modules`.

<p align="center">
  <!-- Replace with your screenshot path, e.g. docs/preview.png -->
  <img src="docs/preview.png" alt="osint-whiteboard preview" width="880" />
</p>

## Features

- **Interactive whiteboard (`index.html`)**
  - Strict left-to-right BFS column layout (`root node → tool job → discovered nodes`) with collision-free free-space placement and pinned-node preservation
  - Viewport `<canvas>` for batched edge rendering, static minimap `<canvas>` with GPU `transform` frame, smooth inertia zoom, `Shift`/MMB/Space pan, edge auto-pan while dragging
  - **Layers** tree in the left sidebar (Figma-style): expand/collapse, click to focus, multi-select, right-click menu, drag-and-drop onto the board
  - Marquee selection, bulk context-menu actions (`Confidence level`, `Check`, `Cluster`, `Wrong type?`, `Delete`), `Ctrl+Z` undo for deletes and moves/auto-layout
  - Built-in Pencil/Eraser annotations, Timeline histogram, Unknown review queue, Google Dorks builder, case pinning & deletion
- **Async username scanner (`core/username_scan.py`)**
  - `curl_cffi` (`impersonate="chrome"`) with WhatsMyName (`wmn-data.json`) database and tri-state (`found` / `not_found` / `unknown`) checks
  - JSON/GraphQL profile extractors for GitHub, Chess.com, Hugging Face, Roblox, and LeetCode
  - Live `<canvas>` scan matrix streamed over SSE inside the `username_scan` tool card
- **Passive pivoting & local OPSEC**
  - `tools/page_extract`: GitHub REST + `/social_accounts` + profile README, GitLab API, LeetCode GraphQL, Twitch (`api.ivr.fi` + analytics links), generic HTML (`og:*`, JSON-LD, `itemprop`, `mailto:`, `tel:`, `rel=me`, IOCs)
  - `display_name` pivoting: UA/RU transliteration, username pattern generator, context-anchored Google Dorks, `local_dumps` & `github_commits` support
  - Local `image` nodes saved to `snapshots/<sha256>.<ext>` (0 external image requests on board load), perceptual hash (`pHash`) auto-linking (`same_avatar`, Hamming ≤ 6), reverse image search links, and `exiftool` + `tesseract` modal output
  - Browser clipper (`clipper/bookmarklet.js`) archiving snapshots to `vault/`
  - Deterministic regex IOC extraction (`core/ioc.py`) with date-timestamp filtering
- **Export & Perf Debug**
  - Case export: `GET /api/cases/{id}/export?format=md|json` (strips `sensitivity="restricted"` nodes)
  - Live Perf HUD: start with `OSINT_DEBUG=1` or open `?debug=1`, toggle with `F2` / `Ctrl+Shift+D`

## Quick Start

Requires Python 3.13+ and [`uv`](https://docs.astral.sh/uv/).

```bash
uv sync
uv run uvicorn api:app --reload --timeout-graceful-shutdown 1
```

Open `http://127.0.0.1:8000`.

Optional debug HUD:

```bash
OSINT_DEBUG=1 uv run uvicorn api:app --reload --timeout-graceful-shutdown 1
```

## Optional System Tools & BYOK Keys

- **CLI tools:** `exiftool`, `tesseract` (used by `Metadata & OCR` on `image` nodes), `rg` (for `local_dumps`), `uvx` (for `maigret`)
- **BYOK env vars** (in `.env`, ignored by git): `SHODAN_API_KEY`, `CENSYS_API_ID`, `CENSYS_API_SECRET`, `LEAKS_API_KEY`, `TGSTAT_TOKEN`

## Project Layout

```text
api.py                 FastAPI backend (REST + SSE + snapshots/vault/export)
index.html             Single-file monochrome whiteboard UI
core/
  db.py                SQLite WAL + FTS5 schema, ingest, cache, rollback, pHash linking
  ioc.py               Deterministic regex IOC extractor
  norm.py              Entity normalization, UA/RU transliteration, username patterns
  runner.py            Sandboxed tool plugin runner
  sse.py               Batched SSE event bus with graceful shutdown
  username_scan.py     curl_cffi + WhatsMyName async scanner
tools/                 22 OSINT plugins (manifest.json + run.py)
clipper/bookmarklet.js 1-click browser page clipper
tests/stress_1000.py   1,200-node / 1,500-edge SQLite & SSE stress test
```

## Included Tools (`tools/`)

- **Pure OSINT / Passive:** `page_extract`, `whois_dns`, `urlscan`, `wayback`, `tg_web`, `vk_open`, `github_commits`, `ghunt_gravatar`, `holehe`, `maigret`, `phone_offline`, `email_headers`, `exif_docs`, `media_local`, `face_links`, `local_dumps`, `crypto_trace`, `registries_open`
- **BYOK:** `shodan`, `censys`, `leaks_byok`, `tgstat`

## Tests & Checks

```bash
uv run python -m core.ioc
uv run python -m tests.stress_1000
```

## Privacy & Policy

- Local artifacts (`osint.db*`, `vault/`, `snapshots/`, `perf.log`, `.env`) are excluded from git via `.gitignore`.
- Sites gated by login walls or anti-bot challenges (e.g., LinkedIn) return `unknown` (`login_wall`) with manual archive/search links instead of attempting bypasses.
