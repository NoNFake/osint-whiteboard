# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Public VK profile fetch (no auth token, extracts og:title/canonical id)."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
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

    slug = args.value.strip().removeprefix("vk:")
    if slug.isdigit():
        slug = f"id{slug}"
    url = f"https://vk.com/{slug}"
    proxy = os.getenv("OSINT_PROXY")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy})) if proxy else urllib.request.build_opener()
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})

    try:
        with opener.open(req, timeout=15) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        status = "not_found" if exc.code == 404 else "unknown"
        print(json.dumps({"tool": "vk_open", "origin_source": "vk_public_web", "status": status, "confidence": "low", "checked_at": now(), "evidence": {"url": url, "http_status": exc.code}, "pivots": []}))
        return
    except Exception as exc:
        print(f"vk_open error: {exc}", file=sys.stderr)
        print(json.dumps({"tool": "vk_open", "origin_source": "vk_public_web", "status": "unknown", "confidence": "low", "checked_at": now(), "evidence": {"url": url, "error": str(exc)}, "pivots": []}))
        return

    digest, vpath = save_vault(Path(args.vault_dir), raw)
    html = raw.decode("utf-8", errors="replace")
    title_m = re.search(r'<meta property="og:title" content="([^"]+)"', html)
    id_m = re.search(r"wall-(\d+)_|owner_id=(\d+)|\"owner_id\":(\d+)", html)
    pivots = []
    if title_m:
        pivots.append({"type": "display_name", "value": title_m.group(1), "edge_type": "REGISTERED_WITH", "auto_expand": False})
    if id_m:
        vk_id = next(g for g in id_m.groups() if g)
        pivots.append({"type": "vk_id", "value": vk_id, "edge_type": "SAME_AS", "auto_expand": False})

    print(json.dumps({
        "tool": "vk_open",
        "origin_source": "vk_public_web",
        "status": "found" if pivots else "unknown",
        "confidence": "medium" if pivots else "low",
        "checked_at": now(),
        "evidence": {"url": url, "vault_path": vpath, "sha256": digest, "valid_from": now(), "valid_to": None},
        "pivots": pivots,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
