# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""URLScan.io public search API (no active scan submission)."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.error
import urllib.parse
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

    raw_val = args.value.strip()
    if "/" in raw_val.removeprefix("https://").removeprefix("http://"):
        # Passive exact-URL lookup (no active submission)
        query = f'page.url:"{raw_val}"'
    else:
        domain = raw_val.lower().removeprefix("https://").removeprefix("http://").split("/", 1)[0]
        query = f"domain:{domain}"
    q = urllib.parse.quote(query)
    url = f"https://urlscan.io/api/v1/search/?q={q}&size=10"
    proxy = os.getenv("OSINT_PROXY")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy})) if proxy else urllib.request.build_opener()
    req = urllib.request.Request(url, headers={"User-Agent": "osint-whiteboard/0.1"})

    try:
        with opener.open(req, timeout=15) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        print(f"urlscan http {exc.code}", file=sys.stderr)
        status = "unknown" if exc.code in {403, 429} or exc.code >= 500 else "not_found"
        print(json.dumps({
            "tool": "urlscan",
            "origin_source": "urlscan_io",
            "status": status,
            "confidence": "low",
            "checked_at": now(),
            "evidence": {"url": url, "http_status": exc.code},
            "pivots": [],
        }))
        return
    except Exception as exc:
        print(f"urlscan error: {exc}", file=sys.stderr)
        print(json.dumps({
            "tool": "urlscan",
            "origin_source": "urlscan_io",
            "status": "unknown",
            "confidence": "low",
            "checked_at": now(),
            "evidence": {"url": url, "error": str(exc)},
            "pivots": [],
        }))
        return

    digest, vpath = save_vault(Path(args.vault_dir), raw)
    data = json.loads(raw.decode("utf-8", errors="replace"))
    results = data.get("results") or []
    seen_ips: set[str] = set()
    pivots = []
    for item in results:
        page = item.get("page") or {}
        ip = page.get("ip")
        if ip and ip not in seen_ips:
            seen_ips.add(ip)
            pivots.append({"type": "ip", "value": ip, "edge_type": "RESOLVES_TO", "auto_expand": False})

    print(json.dumps({
        "tool": "urlscan",
        "origin_source": "urlscan_io",
        "status": "found" if results else "not_found",
        "confidence": "medium" if results else "medium",
        "checked_at": now(),
        "evidence": {
            "url": results[0].get("result", url) if results else url,
            "screenshot": results[0].get("screenshot") if results else None,
            "vault_path": vpath,
            "sha256": digest,
            "valid_from": now(),
            "valid_to": None,
        },
        "pivots": pivots[:10],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
