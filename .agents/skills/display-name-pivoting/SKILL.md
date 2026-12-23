---
name: display-name-pivoting
description: Transliteration (UA+RU), username pattern generation, context-anchored Google Dorks, and display_name support in local_dumps and github_commits.
---

# display-name-pivoting

- `core/norm.py`: stdlib-only `generate_name_variants(name)` (bidirectional Lat <-> Cyr UA+RU, ending variants, `First Last` <-> `Last First`, dedup, max 10) and `generate_username_patterns(name)` (`firstlast`, `first_last`, `first.last`, `flast`, `firstl`, `lastfirst`, `last_first`, `last`).
- `api.py`: `GET /api/name-variants?value=<str>`.
- `tools/local_dumps/`: accepts `display_name`, expands multi-word names via `generate_name_variants` into `rg -i -F -e ...`, deduplicates hits (safe `sys.path` fallback for standalone runs).
- `tools/github_commits/`: accepts `display_name`, searches GitHub commit API by `author:"<variant>"`, extracts `email`, `username` (GitHub login), and `display_name`; maps `403`/`429` to `status: "unknown"`.
- `index.html`:
  - `Dorks with context`: variant checkboxes + auto-collected `location`/`domain`/`username`/non-platform-`hostname` anchors (1–2 hops or same `cluster_id`) + custom anchor input -> Google Dorks (`noopener,noreferrer`).
  - `Search as username`: pattern checkbox modal -> `Add selected` creates `username` nodes (`confidence: low`) with `MENTIONED_IN` edge, no auto-run of `maigret`.
