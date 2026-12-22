# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Public registry search links (OpenCorporates, OCCRP Aleph, OpenSanctions)."""

from __future__ import annotations

import argparse
import json
import urllib.parse
from datetime import datetime, timezone


def now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("value")
    ap.add_argument("--vault-dir", default="vault")
    args = ap.parse_args()

    q = urllib.parse.quote(args.value.strip())
    links = [
        f"https://opencorporates.com/companies?q={q}",
        f"https://aleph.occrp.org/search?q={q}",
        f"https://www.opensanctions.org/search/?q={q}",
    ]
    print(json.dumps({
        "tool": "registries_open",
        "origin_source": "open_registries_links",
        "status": "found",
        "confidence": "low",
        "checked_at": now(),
        "evidence": {"query": args.value.strip(), "valid_from": now(), "valid_to": None},
        "pivots": [{"type": "url", "value": u, "edge_type": "MENTIONED_IN", "auto_expand": False} for u in links],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
