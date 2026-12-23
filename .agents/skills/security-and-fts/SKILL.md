---
name: security-and-fts
description: Global HTML escaping (esc()) against stored XSS in index.html, snapshots/ path containment in image_meta_ocr, and quoted FTS5 search queries in core/db.py.
---

# security-and-fts

Problem 1: `index.html` interpolated untrusted scraped node values, labels, cluster names, job JSON/errors, bulk IOC previews, and case names directly into `innerHTML` (`esc()` only lived locally inside `imgMetaOcrBtn`).
Fix: hoisted `esc()` to global scope and wrapped all untrusted `innerHTML` interpolations.

Problem 2: `api.py` `image_meta_ocr()` passed `meta.local_path || row.value` straight to `exiftool`/`tesseract` without boundary checks.
Fix: resolve path and enforce `local_path.is_relative_to(Path("snapshots").resolve())`.

Problem 3: `core/db.py` `search_nodes()` passed raw user query to FTS5 `MATCH ?`, failing on emails/domains/handles containing `@`, `.`, `-`, `"`.
Fix: split whitespace tokens, escape double quotes, wrap each token in `"..."`.
