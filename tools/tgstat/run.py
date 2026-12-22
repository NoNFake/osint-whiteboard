# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""TGStat channel info lookup (BYOK: TGSTAT_TOKEN)."""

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

    token = os.getenv("TGSTAT_TOKEN")
    if not token:
        print(json.dumps({"tool": "tgstat", "origin_source": "tgstat_api", "status": "unknown", "confidence": "low", "checked_at": now(), "evidence": {"error": "TGSTAT_TOKEN missing"}, "pivots": []}))
        return

    handle = args.value.strip().lstrip("@").removeprefix("tg:")
    url = f"https://api.tgstat.ru/channels/get?token={urllib.parse.quote(token)}&channelId=@{urllib.parse.quote(handle)}"
    try:
        with urllib.request.urlopen(url, timeout=15) as resp:
            raw = resp.read()
    except Exception as exc:
        print(json.dumps({"tool": "tgstat", "origin_source": "tgstat_api", "status": "unknown", "confidence": "low", "checked_at": now(), "evidence": {"error": str(exc)}, "pivots": []}))
        return

    vdir = Path(args.vault_dir)
    vdir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(raw).hexdigest()
    vpath = vdir / f"{digest}.bin"
    vpath.write_bytes(raw)
    data = json.loads(raw.decode("utf-8", errors="replace"))
    resp_obj = data.get("response") or {}
    pivots = []
    if title := resp_obj.get("title"):
        pivots.append({"type": "display_name", "value": title, "edge_type": "REGISTERED_WITH", "auto_expand": False})
    print(json.dumps({
        "tool": "tgstat",
        "origin_source": "tgstat_api",
        "status": "found" if data.get("status") == "ok" else "not_found",
        "confidence": "high" if data.get("status") == "ok" else "medium",
        "checked_at": now(),
        "evidence": {"vault_path": str(vpath), "sha256": digest, "valid_from": now(), "valid_to": None},
        "pivots": pivots,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
