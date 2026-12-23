---
name: trim-url-stub-tools
description: Replace static URL-template subprocess plugins (registries_open, face_links) with instant JS context-menu links in index.html.
---

# trim-url-stub-tools

Problem: `tools/registries_open` and `tools/face_links` spawned `uv run` subprocesses just to format 3–4 static search URLs, adding cold-start latency and fake `found` job cards.
Fix: removed both tool folders; added `Open registries` (`display_name`/`person`/`company`) and merged PimEyes/FaceCheck/Search4Faces into the `Reverse image & face search` modal in `index.html`.
Gotcha: also escaped `node.value` and pattern strings inside the `Username patterns` modal.
