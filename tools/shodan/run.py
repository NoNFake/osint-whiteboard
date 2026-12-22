# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Shodan host API lookup (BYOK: SHODAN_API_KEY)."""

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

    key = os.getenv("SHODAN_API_KEY")
    if not key:
        print(json.dumps({"tool": "shodan", "origin_source": "shodan_api", "status": "unknown", "confidence": "low", "checked_at": now(), "evidence": {"error": "SHODAN_API_KEY missing"}, "pivots": []}))
        return

    url = f"https://api.shodan.io/shodan/host/{args.value.strip()}?key={key}"
    try:
        with urllib.request.urlopen(url, timeout=15) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        status = "not_found" if exc.code == 404 else "unknown"
        print(json.dumps({"tool": "shodan", "origin_source": "shodan_api", "status": status, "confidence": "low", "checked_at": now(), "evidence": {"http_status": exc.code}, "pivots": []}))
        return
    except Exception as exc:
        print(json.dumps({"tool": "shodan", "origin_source": "shodan_api", "status": "unknown", "confidence": "low", "checked_at": now(), "evidence": {"error": str(exc)}, "pivots": []}))
        return

    digest, vpath = save_vault(Path(args.vault_dir), raw)
    data = json.loads(raw.decode("utf-8", errors="replace"))
    pivots = [{"type": "domain", "value": h, "edge_type": "RESOLVES_TO", "auto_expand": False} for h in (data.get("hostnames") or [])[:15]]
    print(json.dumps({
        "tool": "shodan",
        "origin_source": "shodan_api",
        "status": "found",
        "confidence": "high",
        "checked_at": now(),
        "evidence": {"vault_path": vpath, "sha256": digest, "org": data.get("org"), "ports": data.get("ports"), "valid_from": now(), "valid_to": None},
        "pivots": pivots,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
