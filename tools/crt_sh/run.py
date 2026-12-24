# /// script
# requires-python = ">=3.13"
# dependencies = []
# ///
"""Certificate Transparency subdomain pivot via crt.sh (passive, stdlib only)."""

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


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def save_vault(vault_dir: Path, raw: bytes) -> tuple[str, str]:
    vault_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(raw).hexdigest()
    path = vault_dir / f"{digest}.bin"
    if not path.exists():
        path.write_bytes(raw)
    return str(path), digest


def parse_entries(domain: str, data: list[dict]) -> list[str]:
    root = domain.lower().strip().lstrip("*.")
    names: set[str] = set()
    for row in data:
        raw = str(row.get("name_value") or "")
        for line in raw.splitlines():
            host = line.strip().lower().lstrip("*.")
            if host and host != root and (host == root or host.endswith(f".{root}")):
                names.add(host)
    return sorted(names)[:100]


def run(domain: str, vault_dir: Path) -> dict:
    clean = domain.lower().strip().lstrip("*.")
    url = f"https://crt.sh/?q=%25.{urllib.parse.quote(clean)}&output=json"
    req = urllib.request.Request(url, headers={"User-Agent": "osint-whiteboard/0.1"})
    handlers = []
    if proxy := os.getenv("OSINT_PROXY", "").strip():
        handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    opener = urllib.request.build_opener(*handlers)
    try:
        with opener.open(req, timeout=20) as resp:
            raw = resp.read()
            status_code = resp.status
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as exc:
        print(f"crt_sh error: {exc}", file=sys.stderr)
        return {
            "tool": "crt_sh",
            "origin_source": "crt_sh",
            "status": "unknown",
            "confidence": "low",
            "checked_at": utcnow(),
            "evidence": {"url": url, "error": str(exc)},
            "pivots": [],
        }

    vault_path, sha256 = save_vault(vault_dir, raw)
    try:
        data = json.loads(raw.decode("utf-8", errors="replace"))
    except json.JSONDecodeError:
        return {
            "tool": "crt_sh",
            "origin_source": "crt_sh",
            "status": "unknown",
            "confidence": "low",
            "checked_at": utcnow(),
            "evidence": {"url": url, "http_status": status_code, "vault_path": vault_path, "sha256": sha256},
            "pivots": [],
        }

    hosts = parse_entries(clean, data if isinstance(data, list) else [])
    return {
        "tool": "crt_sh",
        "origin_source": "crt_sh",
        "status": "found" if hosts else "not_found",
        "confidence": "high" if hosts else "medium",
        "checked_at": utcnow(),
        "evidence": {
            "url": url,
            "http_status": status_code,
            "vault_path": vault_path,
            "sha256": sha256,
            "count": len(hosts),
        },
        "pivots": [{"type": "domain", "value": h, "edge_type": "RESOLVES_TO", "auto_expand": False} for h in hosts],
    }


def _self_check() -> None:
    sample = [{"name_value": "*.example.com\napi.example.com\nother.org\nEXAMPLE.COM"}]
    assert parse_entries("example.com", sample) == ["api.example.com"]
    print("crt_sh ok")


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
