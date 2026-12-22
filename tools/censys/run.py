# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Censys Search v2 host stub (BYOK: CENSYS_API_TOKEN)."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import urllib.error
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

    token = os.getenv("CENSYS_API_TOKEN")
    if not token:
        print(json.dumps({"tool": "censys", "origin_source": "censys_api", "status": "unknown", "confidence": "low", "checked_at": now(), "evidence": {"error": "CENSYS_API_TOKEN missing"}, "pivots": []}))
        return

    url = f"https://search.censys.io/api/v2/hosts/{args.value.strip()}"
    req = urllib.request.Request(url, headers={"Authorization": f"Basic {token}", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        print(json.dumps({"tool": "censys", "origin_source": "censys_api", "status": "not_found" if exc.code == 404 else "unknown", "confidence": "low", "checked_at": now(), "evidence": {"http_status": exc.code}, "pivots": []}))
        return
    except Exception as exc:
        print(json.dumps({"tool": "censys", "origin_source": "censys_api", "status": "unknown", "confidence": "low", "checked_at": now(), "evidence": {"error": str(exc)}, "pivots": []}))
        return

    vdir = Path(args.vault_dir)
    vdir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(raw).hexdigest()
    vpath = vdir / f"{digest}.bin"
    vpath.write_bytes(raw)
    print(json.dumps({
        "tool": "censys",
        "origin_source": "censys_api",
        "status": "found",
        "confidence": "high",
        "checked_at": now(),
        "evidence": {"url": url, "vault_path": str(vpath), "sha256": digest, "valid_from": now(), "valid_to": None},
        "pivots": [],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
