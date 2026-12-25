---
name: linkedin-passive-pivots
description: Passive LinkedIn OSINT pivots in index.html context menu for linkedin.com/in/<slug> URLs (slug extraction + search engine and archive links, zero login-wall bypass).
---

# linkedin-passive-pivots

- **Goal**: Gather passive intelligence around public LinkedIn profile URLs without hitting LinkedIn directly or bypassing login/anti-bot gates.
- **Implementation (`index.html`)**:
  - Detects `linkedin.com/in/<slug>` inside `#urlQuick` for `profile_url` / `url` nodes.
  - `Extract LinkedIn slug`: strips trailing random hex/digit suffix (`-[0-9a-f]{6,}$`), creates a `username` node linked via `SAME_AS` next to the URL card.
  - `LinkedIn passive ▸`: instant links to Google (profile/posts), Bing, DuckDuckGo, Yandex, Wayback, and `archive.today`.
- **Status**: Test branch `feat/linkedin-passive-pivots` (not merged to `main` yet until user tests it).
