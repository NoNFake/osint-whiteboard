---
name: p1-tools-cli
description: Offline phone lookup (tools/phone_offline via PEP 723 phonenumbers) and maigret wrapper (tools/maigret via uvx).
---

# p1-tools-cli

- `tools/phone_offline/`: completely offline E.164/carrier/region/timezone/line_type via `phonenumbers` in PEP 723 header. No network traffic.
- `tools/maigret/`: wraps `uvx maigret --json simple --top-sites 100`, marked `execution: serial` in manifest, saves full JSON report to `vault/<sha256>.bin`, caps emitted pivots at 50.
- Test standalone: `uv run tools/phone_offline/run.py "+14155552671" --vault-dir ./vault`.
