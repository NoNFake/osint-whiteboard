---
name: export-zip-manifest
description: Stdlib zipfile export (?format=zip) bundling report.md, non-restricted evidence files, and manifest.sha256 in api.py.
---

# export-zip-manifest

- **Goal**: Export a verifiable evidence bundle without adding dependencies.
- **Implementation**: `api.py` `GET /api/cases/{case_id}/export?format=zip` builds an in-memory zip with `report.md`, `evidence/<name>` (restricted nodes stripped, paths verified via `is_relative_to(vault_root | snap_root)`), and `manifest.sha256`.
- **Gotchas**: Deduplicated by `evidence/<filename>`; verify with `sha256sum -c manifest.sha256`.
