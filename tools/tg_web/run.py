# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Public Telegram web lookup (t.me/<user>) without MTProto."""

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


def emit(status: str, conf: str, evidence: dict, pivots: list | None = None) -> None:
    print(json.dumps({
        "tool": "tg_web",
        "origin_source": "telegram_public_web",
        "status": status,
        "confidence": conf,
        "checked_at": now(),
        "evidence": evidence,
        "pivots": pivots or [],
    }, ensure_ascii=False))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("value")
    ap.add_argument("--vault-dir", default="vault")
    args = ap.parse_args()

    handle = args.value.strip().lstrip("@").removeprefix("tg:")
    url = f"https://t.me/{handle}"
    proxy = os.getenv("OSINT_PROXY")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy})) if proxy else urllib.request.build_opener()
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})

    try:
        with opener.open(req, timeout=15) as resp:
            body = resp.read()
            http_status = resp.status
    except urllib.error.HTTPError as exc:
        if exc.code in {403, 429} or exc.code >= 500:
            emit("unknown", "low", {"url": url, "http_status": exc.code})
        else:
            emit("not_found", "medium", {"url": url, "http_status": exc.code})
        return
    except Exception as exc:
        print(f"tg_web error: {exc}", file=sys.stderr)
        emit("unknown", "low", {"url": url, "error": str(exc)})
        return

    digest, vpath = save_vault(Path(args.vault_dir), body)
    html = body.decode("utf-8", errors="replace")
    markers = [m for m in ("tgme_page_title", "tgme_page_extra", "tgme_page_description") if m in html]
    title_m = re.search(r'<div class="tgme_page_title"[^>]*>\s*<span[^>]*>(.*?)</span>', html, re.S)
    title = re.sub(r"<[^>]+>", "", title_m.group(1)).strip() if title_m else ""

    if not markers or (not title and "tgme_icon_user" in html and "If you have <strong>Telegram</strong>" in html and "tgme_page_extra" not in html):
        emit("not_found", "medium", {"url": url, "http_status": http_status, "vault_path": vpath, "sha256": digest})
        return

    pivots = []
    if title and title.lower() != f"@{handle.lower()}":
        pivots.append({"type": "display_name", "value": title, "edge_type": "REGISTERED_WITH", "auto_expand": False})

    emit("found", "high" if "tgme_page_extra" in markers else "medium", {
        "url": url,
        "http_status": http_status,
        "matched_markers": markers,
        "vault_path": vpath,
        "sha256": digest,
        "valid_from": now(),
        "valid_to": None,
    }, pivots)


if __name__ == "__main__":
    main()
