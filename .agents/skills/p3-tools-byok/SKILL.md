---
name: p3-tools-byok
description: BYOK tool plugins (shodan, censys, leaks_byok, tgstat) gated by env_key in manifest.json.
---

# p3-tools-byok

All 4 tools declare `"mode": "byok"` and `"env_key"` in `manifest.json` so `core/runner.py` fails fast with `status: unknown` when the user has not set the key:
- `tools/shodan/`: `SHODAN_API_KEY`
- `tools/censys/`: `CENSYS_API_TOKEN`
- `tools/leaks_byok/`: `LEAKS_API_KEY` (+ `LEAKS_API_URL`)
- `tools/tgstat/`: `TGSTAT_TOKEN`
