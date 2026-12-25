# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow>=10.0", "imagehash>=4.3"]
# ///
"""LinkedIn public profile via Scrapier guest-view endpoint + local avatar pHash."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlparse

import imagehash
from PIL import Image, ImageStat

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
try:
    from core.ioc import extract_iocs
except Exception:
    def extract_iocs(text: str) -> list[dict[str, str]]:
        return []

VIEWER_URL = "https://scrapier.io/api/tools/linkedin-profile/"
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
URL_RE = re.compile(r'https?://[^\s<>"\')\]`]+')


def now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def save_vault(vault_dir: Path, data: bytes) -> tuple[str, str]:
    vault_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(data).hexdigest()
    path = vault_dir / f"{digest}.bin"
    path.write_bytes(data)
    return digest, str(path)


def opener() -> urllib.request.OpenerDirector:
    proxy = os.getenv("OSINT_PROXY")
    if proxy:
        return urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    return urllib.request.build_opener()


def parse_slug(value: str) -> str | None:
    raw = value.strip()
    if not raw:
        return None
    p = urlparse(raw if "://" in raw else f"https://{raw}")
    host = (p.hostname or "").lower()
    if host == "linkedin.com" or host.endswith(".linkedin.com"):
        parts = [x for x in p.path.split("/") if x]
        if len(parts) >= 2 and parts[0].lower() == "in":
            return parts[1] or None
    return None


def manual_links(slug: str) -> dict[str, str]:
    q = quote(f'site:linkedin.com/in/{slug}')
    return {
        "profile": f"https://www.linkedin.com/in/{slug}/",
        "wayback": f"https://web.archive.org/web/*/linkedin.com/in/{slug}*",
        "archive_today": f"https://archive.today/https://www.linkedin.com/in/{slug}",
        "google": f"https://www.google.com/search?q={q}",
        "bing": f"https://www.bing.com/search?q={q}",
    }


def make_pivot_adder():
    pivots: list[dict] = []
    seen: set[tuple[str, str]] = set()

    def add(ptype: str, val: str, edge_type: str = "MENTIONED_IN", meta: dict | None = None) -> None:
        val = " ".join(str(val or "").split())
        if not val or (ptype, val.lower()) in seen:
            return
        seen.add((ptype, val.lower()))
        entry: dict = {"type": ptype, "value": val, "edge_type": edge_type, "auto_expand": False}
        if meta:
            entry["meta"] = meta
        pivots.append(entry)

    return pivots, add


def archive_avatar(image_url: str, add) -> dict:
    if not image_url or not image_url.lower().startswith(("http://", "https://")):
        return {}
    try:
        req = urllib.request.Request(image_url, headers={"User-Agent": USER_AGENT})
        with opener().open(req, timeout=20) as resp:
            raw = resp.read(5_000_000)
            ctype = (resp.headers.get("content-type") or "").lower()
        digest = hashlib.sha256(raw).hexdigest()
        ext = "jpg" if "jpeg" in ctype or "jpg" in ctype else "webp" if "webp" in ctype else "gif" if "gif" in ctype else "png"
        snap_dir = REPO_ROOT / "snapshots"
        snap_dir.mkdir(parents=True, exist_ok=True)
        rel_path = f"snapshots/{digest}.{ext}"
        (snap_dir / f"{digest}.{ext}").write_bytes(raw)
        info: dict = {"avatar_url": image_url, "avatar_sha256": digest, "avatar_local_path": rel_path}
        try:
            img = Image.open(io.BytesIO(raw))
            ph = str(imagehash.phash(img))
            stddev = round(float(ImageStat.Stat(img.convert("L")).stddev[0]), 2)
            info["avatar_phash"] = ph
            info["avatar_stddev"] = stddev
            add("image", rel_path, "MENTIONED_IN", meta={
                "phash": ph,
                "sha256": digest,
                "local_path": rel_path,
                "source_url": image_url,
                "stddev": stddev,
            })
        except Exception as exc:
            print(f"phash skip: {exc}", file=sys.stderr)
        return info
    except Exception as exc:
        print(f"avatar skip: {exc}", file=sys.stderr)
        return {}


def error_result(slug: str, http_status: int, raw: bytes, parsed: dict | None, vault_dir: Path, reason: str) -> dict:
    ev: dict = {
        "url": f"https://linkedin.com/in/{slug}",
        "source": VIEWER_URL,
        "http_status": http_status,
        "reason": reason,
        "manual_links": manual_links(slug),
        "valid_from": now(),
        "valid_to": None,
    }
    if isinstance(parsed, dict):
        ev["viewer_status"] = parsed.get("status")
        ev["viewer_error"] = parsed.get("error")
        if parsed.get("rateLimit"):
            ev["rate_limit"] = parsed["rateLimit"]
    if raw:
        digest, vpath = save_vault(vault_dir, raw)
        ev["vault_path"] = vpath
        ev["sha256"] = digest
    return {
        "tool": "linkedin",
        "origin_source": "linkedin_guest_view",
        "status": "unknown",
        "confidence": "low",
        "checked_at": now(),
        "evidence": ev,
        "pivots": [],
    }


def build_result(slug: str, parsed: dict, raw: bytes, http_status: int, vault_dir: Path) -> dict:
    if not isinstance(parsed, dict) or not parsed.get("ok") or not isinstance(parsed.get("data"), dict):
        reason = "rate_limited" if http_status == 429 else "viewer_failed"
        return error_result(slug, http_status, raw, parsed, vault_dir, reason)

    data = parsed["data"]
    digest, vpath = save_vault(vault_dir, raw)
    pivots, add = make_pivot_adder()

    name = str(data.get("name") or "").strip()
    if name:
        add("display_name", name, "REGISTERED_WITH")
    if loc := str(data.get("location") or "").strip():
        add("location", loc, "MENTIONED_IN")
    for exp in data.get("experience") or []:
        if isinstance(exp, dict) and exp.get("company"):
            add("company", str(exp["company"]), "MEMBER_OF")
    for edu in data.get("education") or []:
        if isinstance(edu, dict) and edu.get("school"):
            add("company", str(edu["school"]), "MEMBER_OF")

    about = str(data.get("about") or "")
    headline = str(data.get("headline") or "")
    exp_text = " ".join(
        str(e.get("description") or "") for e in (data.get("experience") or []) if isinstance(e, dict)
    )
    ioc_text = "\n".join(x for x in (headline, about, exp_text) if x)
    for item in extract_iocs(ioc_text):
        if item["type"] == "domain":
            continue
        add(item["type"], item["raw"], "REGISTERED_WITH" if item["type"] in {"email", "phone"} else "MENTIONED_IN")
    for url in URL_RE.findall(ioc_text):
        add("url", url.rstrip(".,;:!?"), "MENTIONED_IN")

    avatar = archive_avatar(str(data.get("image") or ""), add)
    posts = data.get("posts") or []
    articles = data.get("articles") or []
    similar = data.get("similar") or []

    evidence = {
        "url": str(data.get("url") or f"https://www.linkedin.com/in/{slug}/"),
        "source": VIEWER_URL,
        "http_status": http_status,
        "handle": data.get("handle") or slug,
        "name": data.get("name"),
        "headline": data.get("headline"),
        "location": data.get("location"),
        "followers": data.get("followers"),
        "connections": data.get("connections"),
        "about": data.get("about"),
        "experience": data.get("experience") or [],
        "education": data.get("education") or [],
        "skills": data.get("skills") or [],
        "languages": data.get("languages") or [],
        "awards": data.get("awards") or [],
        "badges": data.get("badges") or [],
        "posts": posts[:10],
        "articles": articles[:10],
        "similar": similar[:10],
        "scraped_at": data.get("scrapedAt"),
        "cached": bool(parsed.get("cached")),
        "ms": parsed.get("ms"),
        "rate_limit": parsed.get("rateLimit"),
        "vault_path": vpath,
        "sha256": digest,
        "valid_from": now(),
        "valid_to": None,
        **avatar,
    }
    return {
        "tool": "linkedin",
        "origin_source": "linkedin_guest_view",
        "status": "found" if name else "not_found",
        "confidence": "high" if name else "medium",
        "checked_at": now(),
        "evidence": evidence,
        "pivots": pivots[:60],
    }


def lookup(value: str, vault_dir: Path) -> dict:
    slug = parse_slug(value)
    if not slug:
        return {
            "tool": "linkedin",
            "origin_source": "linkedin_guest_view",
            "status": "unknown",
            "confidence": "low",
            "checked_at": now(),
            "evidence": {"url": value, "reason": "not_a_linkedin_profile_url"},
            "pivots": [],
        }
    body = json.dumps({"handle": slug, "hp": ""}).encode("utf-8")
    req = urllib.request.Request(VIEWER_URL, data=body, method="POST", headers={
        "Content-Type": "application/json",
        "Accept": "application/json",
        "Origin": "https://scrapier.io",
        "Referer": "https://scrapier.io/tools/linkedin-profile-viewer/",
        "User-Agent": USER_AGENT,
    })
    http_status = 0
    raw = b""
    try:
        with opener().open(req, timeout=45) as resp:
            http_status = resp.status
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        http_status = exc.code
        raw = exc.read()
    except Exception as exc:
        out = error_result(slug, 0, b"", None, vault_dir, "network_error")
        out["evidence"]["error"] = str(exc)
        return out

    parsed = None
    if raw:
        try:
            parsed = json.loads(raw.decode("utf-8", errors="replace"))
        except json.JSONDecodeError:
            parsed = None
    if http_status != 200:
        return error_result(slug, http_status, raw, parsed, vault_dir, "rate_limited" if http_status == 429 else "viewer_failed")
    if parsed is None:
        return error_result(slug, http_status, raw, None, vault_dir, "viewer_failed")
    return build_result(slug, parsed, raw, http_status, vault_dir)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("value")
    ap.add_argument("--vault-dir", default="vault")
    args = ap.parse_args()
    print(json.dumps(lookup(args.value, Path(args.vault_dir)), ensure_ascii=False))


def _self_check() -> None:
    import tempfile
    assert parse_slug("https://www.linkedin.com/in/test-user-123/") == "test-user-123"
    assert parse_slug("https://github.com/test") is None
    with tempfile.TemporaryDirectory() as tmp:
        sample = {"ok": True, "data": {"name": "Test User", "location": "Kyiv", "experience": [{"company": "Acme"}]}}
        res = build_result("test-user", sample, json.dumps(sample).encode(), 200, Path(tmp))
        assert res["status"] == "found" and res["confidence"] == "high"
        assert {"display_name", "location", "company"}.issubset({p["type"] for p in res["pivots"]})
    print("linkedin ok")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        _self_check()
    else:
        main()
