# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Generate manual reverse-image / face-search links (no automatic upload)."""

from __future__ import annotations

import argparse
import json
import urllib.parse
from datetime import datetime, timezone


def now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("value", help="Image URL")
    ap.add_argument("--vault-dir", default="vault")
    args = ap.parse_args()

    q = urllib.parse.quote(args.value.strip(), safe="")
    links = [
        f"https://yandex.com/images/search?rpt=imageview&url={q}",
        "https://pimeyes.com/",
        "https://facecheck.id/",
        "https://search4faces.com/",
    ]
    print(json.dumps({
        "tool": "face_links",
        "origin_source": "manual_face_links",
        "status": "found",
        "confidence": "low",
        "checked_at": now(),
        "evidence": {"url": args.value.strip(), "valid_from": now(), "valid_to": None},
        "pivots": [{"type": "url", "value": u, "edge_type": "MENTIONED_IN", "auto_expand": False} for u in links],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
