# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""BYOK breach-check adapter (requires LEAKS_API_KEY + LEAKS_API_URL; never stores passwords)."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


def now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("value")
    ap.add_argument("--vault-dir", default="vault")
    args = ap.parse_args()

    key = os.getenv("LEAKS_API_KEY")
    base = os.getenv("LEAKS_API_URL", "")
    if not key or not base:
        print(json.dumps({"tool": "leaks_byok", "origin_source": "leaks_byok", "status": "unknown", "confidence": "low", "checked_at": now(), "evidence": {"error": "LEAKS_API_KEY or LEAKS_API_URL missing"}, "pivots": []}))
        return

    url = f"{base.rstrip('/')}/?q={urllib.parse.quote(args.value.strip())}"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {key}", "User-Agent": "osint-whiteboard/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read()
    except Exception as exc:
        print(json.dumps({"tool": "leaks_byok", "origin_source": "leaks_byok", "status": "unknown", "confidence": "low", "checked_at": now(), "evidence": {"error": str(exc)}, "pivots": []}))
        return

    vdir = Path(args.vault_dir)
    vdir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(raw).hexdigest()
    vpath = vdir / f"{digest}.bin"
    vpath.write_bytes(raw)
    print(json.dumps({
        "tool": "leaks_byok",
        "origin_source": "leaks_byok",
        "status": "found",
        "confidence": "medium",
        "checked_at": now(),
        "evidence": {"vault_path": str(vpath), "sha256": digest, "valid_from": now(), "valid_to": None},
        "pivots": [],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
