---
name: fix-check-ux-and-name-pivot
description: Uncheck already-done/unconfigured BYOK tools in Check menu and add Search as username pivot for display_name/person nodes.
---

# fix-check-ux-and-name-pivot

Problem 1: `Check` auto-checked unconfigured BYOK tools (`LEAKS_API_KEY`, `TGSTAT_TOKEN`) and already-`done` tools on the same node, spamming cached/error jobs.
Fix: `core/runner.py:list_tools()` exposes `configured: bool`; `index.html` disables/unchecks `!configured` (`(no key)`) and unchecks already-`done` tools (`(done)`).

Problem 2: `display_name` nodes like `"Restored [.-.] · GitLab"` only matched `registries_open`, offering no username pivot.
Fix: added `Search as username` quick action for `display_name`/`person` nodes in `index.html` (prefills first cleaned token, creates `username` node + `REGISTERED_WITH` edge).
