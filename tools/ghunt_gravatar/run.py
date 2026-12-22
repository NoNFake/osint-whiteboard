# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Gravatar public JSON profile lookup (pure OSINT, zero auth)."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


def now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def save_vault(vault_dir: Path, data: bytes) -> tuple[str, str]:
    vault_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(data).hexdigest()
    path = vault_dir / f"{digest}.bin"
    path.write_bytes(data)
    return digest, str(path)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("value")
    ap.add_argument("--vault-dir", default="vault")
    args = ap.parse_args()

    email = args.value.strip().lower()
    email_hash = hashlib.md5(email.encode("utf-8")).hexdigest()
    url = f"https://en.gravatar.com/{email_hash}.json"
    proxy = os.getenv("OSINT_PROXY")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy})) if proxy else urllib.request.build_opener()
    req = urllib.request.Request(url, headers={"User-Agent": "osint-whiteboard/0.1"})

    try:
        with opener.open(req, timeout=15) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        status = "not_found" if exc.code == 404 else "unknown"
        print(json.dumps({
            "tool": "ghunt_gravatar",
            "origin_source": "gravatar",
            "status": status,
            "confidence": "medium" if status == "not_found" else "low",
            "checked_at": now(),
            "evidence": {"url": url, "http_status": exc.code},
            "pivots": [],
        }))
        return
    except Exception as exc:
        print(f"gravatar error: {exc}", file=sys.stderr)
        print(json.dumps({
            "tool": "ghunt_gravatar",
            "origin_source": "gravatar",
            "status": "unknown",
            "confidence": "low",
            "checked_at": now(),
            "evidence": {"url": url, "error": str(exc)},
            "pivots": [],
        }))
        return

    digest, vpath = save_vault(Path(args.vault_dir), raw)
    data = json.loads(raw.decode("utf-8", errors="replace"))
    entry = (data.get("entry") or [{}])[0]
    pivots = []
    if name := entry.get("displayName"):
        pivots.append({"type": "display_name", "value": name, "edge_type": "REGISTERED_WITH", "auto_expand": False})
    if username := entry.get("preferredUsername"):
        pivots.append({"type": "username", "value": username, "edge_type": "REGISTERED_WITH", "auto_expand": False})

    print(json.dumps({
        "tool": "ghunt_gravatar",
        "origin_source": "gravatar",
        "status": "found",
        "confidence": "high",
        "checked_at": now(),
        "evidence": {
            "url": entry.get("profileUrl", url),
            "vault_path": vpath,
            "sha256": digest,
            "valid_from": now(),
            "valid_to": None,
        },
        "pivots": pivots,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
