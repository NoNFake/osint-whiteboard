# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Extract commit author emails/names from public GitHub push events."""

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

    user = args.value.strip().lstrip("@")
    url = f"https://api.github.com/users/{user}/events/public"
    proxy = os.getenv("OSINT_PROXY")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy})) if proxy else urllib.request.build_opener()
    req = urllib.request.Request(url, headers={"User-Agent": "osint-whiteboard/0.1", "Accept": "application/vnd.github+json"})

    try:
        with opener.open(req, timeout=15) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        status = "not_found" if exc.code == 404 else "unknown"
        print(json.dumps({
            "tool": "github_commits",
            "origin_source": "github_public_events",
            "status": status,
            "confidence": "low",
            "checked_at": now(),
            "evidence": {"url": url, "http_status": exc.code},
            "pivots": [],
        }))
        return
    except Exception as exc:
        print(f"github_commits error: {exc}", file=sys.stderr)
        print(json.dumps({
            "tool": "github_commits",
            "origin_source": "github_public_events",
            "status": "unknown",
            "confidence": "low",
            "checked_at": now(),
            "evidence": {"url": url, "error": str(exc)},
            "pivots": [],
        }))
        return

    digest, vpath = save_vault(Path(args.vault_dir), raw)
    events = json.loads(raw.decode("utf-8", errors="replace"))
    seen: set[tuple[str, str]] = set()
    pivots = []
    for ev in events:
        for commit in (ev.get("payload") or {}).get("commits") or []:
            author = commit.get("author") or {}
            email = (author.get("email") or "").strip().lower()
            name = (author.get("name") or "").strip()
            if email and "noreply.github.com" not in email and ("email", email) not in seen:
                seen.add(("email", email))
                pivots.append({"type": "email", "value": email, "edge_type": "REGISTERED_WITH", "auto_expand": False})
            if name and ("display_name", name) not in seen:
                seen.add(("display_name", name))
                pivots.append({"type": "display_name", "value": name, "edge_type": "REGISTERED_WITH", "auto_expand": False})

    print(json.dumps({
        "tool": "github_commits",
        "origin_source": "github_public_events",
        "status": "found" if pivots else "not_found",
        "confidence": "high" if any(p["type"] == "email" for p in pivots) else "medium",
        "checked_at": now(),
        "evidence": {"url": url, "vault_path": vpath, "sha256": digest, "valid_from": now(), "valid_to": None},
        "pivots": pivots[:40],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
