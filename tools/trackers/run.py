# /// script
# requires-python = ">=3.13"
# dependencies = []
# ///
"""Passive HTML tracker ID extractor (GA4, UA, GTM, AdSense, Yandex Metrika)."""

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

TRACKER_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("ga4", re.compile(r"\bG-[A-Z0-9]{8,12}\b")),
    ("ua", re.compile(r"\bUA-\d{4,10}-\d{1,4}\b")),
    ("gtm", re.compile(r"\bGTM-[A-Z0-9]{5,10}\b")),
    ("adsense", re.compile(r"\bpub-\d{10,20}\b")),
    ("yandex_metrika", re.compile(r"ym\(\s*(\d{6,10})\s*,")),
]


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def save_vault(vault_dir: Path, raw: bytes) -> tuple[str, str]:
    vault_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(raw).hexdigest()
    path = vault_dir / f"{digest}.bin"
    if not path.exists():
        path.write_bytes(raw)
    return str(path), digest


def extract_trackers(html: str) -> list[str]:
    found: list[str] = []
    seen: set[str] = set()
    for name, pat in TRACKER_PATTERNS:
        for m in pat.finditer(html):
            val = m.group(1) if m.lastindex else m.group(0)
            tag = f"{name}:{val}"
            if tag not in seen:
                seen.add(tag)
                found.append(tag)
    return found


def run(target: str, vault_dir: Path) -> dict:
    url = target if target.startswith(("http://", "https://")) else f"https://{target}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; osint-whiteboard/0.1)"})
    handlers = []
    if proxy := os.getenv("OSINT_PROXY", "").strip():
        handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    opener = urllib.request.build_opener(*handlers)
    try:
        with opener.open(req, timeout=15) as resp:
            raw = resp.read(2_000_000)
            status_code = resp.status
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as exc:
        print(f"trackers error: {exc}", file=sys.stderr)
        return {
            "tool": "trackers",
            "origin_source": "html_trackers",
            "status": "unknown",
            "confidence": "low",
            "checked_at": utcnow(),
            "evidence": {"url": url, "error": str(exc)},
            "pivots": [],
        }

    vault_path, sha256 = save_vault(vault_dir, raw)
    ids = extract_trackers(raw.decode("utf-8", errors="replace"))
    return {
        "tool": "trackers",
        "origin_source": "html_trackers",
        "status": "found" if ids else "not_found",
        "confidence": "high" if ids else "medium",
        "checked_at": utcnow(),
        "evidence": {
            "url": url,
            "http_status": status_code,
            "vault_path": vault_path,
            "sha256": sha256,
            "matched_markers": ids,
        },
        "pivots": [{"type": "tracker_id", "value": tid, "edge_type": "MENTIONED_IN", "auto_expand": False} for tid in ids],
    }


def _self_check() -> None:
    sample = "gtag('config', 'G-ABC1234567'); UA-123456-1; GTM-XYZ123; pub-1234567890123456; ym(98765432, 'init');"
    got = extract_trackers(sample)
    assert got == [
        "ga4:G-ABC1234567",
        "ua:UA-123456-1",
        "gtm:GTM-XYZ123",
        "adsense:pub-1234567890123456",
        "yandex_metrika:98765432",
    ], got
    print("trackers ok")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("target")
    parser.add_argument("--vault-dir", default="./vault")
    args = parser.parse_args()
    print(json.dumps(run(args.target, Path(args.vault_dir)), ensure_ascii=False))


if __name__ == "__main__":
    if len(sys.argv) == 1:
        _self_check()
    else:
        main()
