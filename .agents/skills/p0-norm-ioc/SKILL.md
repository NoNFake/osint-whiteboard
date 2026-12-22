---
name: p0-norm-ioc
description: Canonical entity normalization (core/norm.py) and deterministic regex IOC extraction (core/ioc.py) for osint-whiteboard.
---

# p0-norm-ioc

- `core/norm.py`: stdlib-only canonicalization for Gmail dots/`+tags`, domain synonyms (`ya.ru` -> `yandex.ru`, `googlemail.com` -> `gmail.com`), social URLs (`vk:`, `tg:`), basic E.164 phone cleanup, eternal numeric IDs, and offline `discord_created_at(snowflake)`.
- `core/ioc.py`: regex extractor for `email`, `btc`, `eth`, `trc20`, `ton`, `ip` (validated via `ipaddress`), `phone`, `username`, `domain` (skips domains already captured inside emails).
- Self-checks: `uv run python -m core.norm && uv run python -m core.ioc`.
- Gotcha: `normalize("trc20", ...)` lowercases crypto addresses — fine for dedup key, preserve `raw` when querying case-sensitive APIs later.
