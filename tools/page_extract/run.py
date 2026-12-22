# /// script
# requires-python = ">=3.11"
# dependencies = ["httpx>=0.27", "pillow>=10.0", "imagehash>=4.3"]
# ///
"""Passive HTML extractor for profile_url/url pivoting (og tags, rel=me, links, IOCs, avatar pHash)."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import sys
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx
import imagehash
from PIL import Image

# Reuse repo's deterministic IOC extractor
REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
from core.ioc import extract_iocs  # noqa: E402

BOT_MARKERS = ("cf-challenge", "just a moment", "captcha", "verify you are human", "attention required! | cloudflare")


def now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def save_vault(vault_dir: Path, data: bytes) -> tuple[str, str]:
    vault_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(data).hexdigest()
    path = vault_dir / f"{digest}.bin"
    path.write_bytes(data)
    return digest, str(path)


class PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.meta: dict[str, str] = {}
        self.rel_me: list[str] = []
        self.links: list[str] = []
        self.text_parts: list[str] = []
        self._skip = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag in {"script", "style", "noscript"}:
            self._skip = True
        elif tag == "meta":
            key = (a.get("property") or a.get("name") or "").lower()
            if key in {"og:title", "og:description", "og:image", "description"} and a.get("content"):
                self.meta.setdefault(key, a["content"].strip())
        elif tag in {"a", "link"} and a.get("href"):
            href = a["href"].strip()
            rels = set(a.get("rel", "").lower().split())
            if "me" in rels:
                self.rel_me.append(href)
            elif tag == "a":
                self.links.append(href)

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript"}:
            self._skip = False

    def handle_data(self, data: str) -> None:
        if not self._skip and data.strip():
            self.text_parts.append(data.strip())


def emit(status: str, conf: str, evidence: dict, pivots: list | None = None) -> None:
    print(json.dumps({
        "tool": "page_extract",
        "origin_source": "page_extract_http",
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

    url = args.value.strip()
    if "://" not in url:
        url = "https://" + url
    proxy = os.getenv("OSINT_PROXY") or None
    vault_dir = Path(args.vault_dir)

    try:
        with httpx.Client(proxy=proxy, follow_redirects=True, timeout=15, headers={"User-Agent": "Mozilla/5.0"}) as client:
            resp = client.get(url)
            if resp.status_code in {403, 429} or resp.status_code >= 500:
                emit("unknown", "low", {"url": str(resp.url), "http_status": resp.status_code})
                return
            if resp.status_code == 404:
                emit("not_found", "medium", {"url": str(resp.url), "http_status": 404})
                return
            raw = resp.content
            html = resp.text
            final_url = str(resp.url)
            base_host = urlparse(final_url).hostname or ""

            digest, vpath = save_vault(vault_dir, raw)
            low_html = html.lower()
            parser = PageParser()
            parser.feed(html)
            body_text = " ".join(parser.text_parts)

            if any(m in low_html for m in BOT_MARKERS) or (len(body_text.strip()) < 40 and not parser.meta):
                emit("unknown", "low", {"url": final_url, "http_status": resp.status_code, "vault_path": vpath, "sha256": digest, "reason": "challenge_or_spa"})
                return

            pivots: list[dict] = []
            seen: set[tuple[str, str]] = set()

            def add(ptype: str, val: str) -> None:
                val = val.strip()
                if not val or (ptype, val) in seen:
                    return
                seen.add((ptype, val))
                pivots.append({"type": ptype, "value": val, "edge_type": "MENTIONED_IN", "auto_expand": False})

            if title := parser.meta.get("og:title"):
                add("display_name", title)

            for href in parser.rel_me:
                full = urljoin(final_url, href)
                if full.startswith(("http://", "https://")):
                    add("profile_url", full)

            ext_count = 0
            for href in parser.links:
                if ext_count >= 15:
                    break
                full = urljoin(final_url, href)
                p = urlparse(full)
                if p.scheme in {"http", "https"} and p.hostname and p.hostname != base_host:
                    add("url", full)
                    ext_count += 1

            # Deterministic IOCs from og:description + page text (skip generic domain spam)
            ioc_src = f"{parser.meta.get('og:description', '')}\n{parser.meta.get('description', '')}\n{body_text[:20000]}"
            for item in extract_iocs(ioc_src):
                if item["type"] != "domain":
                    add(item["type"], item["raw"])

            # Local avatar archive + pHash (never hotlink external images in UI)
            avatar_info: dict = {}
            if og_img := parser.meta.get("og:image"):
                img_url = urljoin(final_url, og_img)
                try:
                    ir = client.get(img_url, timeout=10)
                    if ir.status_code == 200 and ir.content:
                        img_sha, img_path = save_vault(vault_dir, ir.content)
                        avatar_info = {"avatar_url": img_url, "avatar_sha256": img_sha, "avatar_vault_path": img_path}
                        try:
                            ph = str(imagehash.phash(Image.open(io.BytesIO(ir.content))))
                            avatar_info["avatar_phash"] = ph
                            add("avatar_phash", ph)
                        except Exception as exc:
                            print(f"phash skip: {exc}", file=sys.stderr)
                except Exception as exc:
                    print(f"og:image skip: {exc}", file=sys.stderr)

            emit("found" if pivots else "unknown", "medium" if pivots else "low", {
                "url": final_url,
                "http_status": resp.status_code,
                "og_title": parser.meta.get("og:title"),
                "og_description": parser.meta.get("og:description"),
                "vault_path": vpath,
                "sha256": digest,
                "valid_from": now(),
                "valid_to": None,
                **avatar_info,
            }, pivots[:50])
    except Exception as exc:
        print(f"page_extract error: {exc}", file=sys.stderr)
        emit("unknown", "low", {"url": url, "error": str(exc)})


if __name__ == "__main__":
    main()
