---
name: p0-setup
description: P0 dependency and gitignore setup for osint-whiteboard, including fixing uv_build readme mismatch.
---

# p0-setup

- Deps: `uv add fastapi uvicorn aiosqlite` (Python >=3.13, `uv`).
- `.gitignore`: ignores `*.db*`, `vault/`, `.env`.
- Gotcha: `uv init` generated `readme = "README.md"` in `pyproject.toml`, but repo keeps plain `README` (no extension). Fix: set `readme = { file = "README", content-type = "text/plain" }` so `uv_build` can infer content type without renaming `README`.
