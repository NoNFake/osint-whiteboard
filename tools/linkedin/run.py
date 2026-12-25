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
from html import unescape as html_unescape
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
TRANSLATE_URL = "https://www-linkedin-com.translate.goog/in/{slug}?_x_tr_sl=auto&_x_tr_tl=en&_x_tr_hl=en"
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


def fetch_translate(slug: str) -> tuple[int, bytes, str]:
    url = TRANSLATE_URL.format(slug=quote(slug, safe=""))
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"})
    try:
        with opener().open(req, timeout=20) as resp:
            return resp.status, resp.read(3_000_000), ""
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), ""
    except Exception as exc:
        return 0, b"", str(exc)


def parse_translate_html(html: str, slug: str) -> dict:
    metas: dict[str, str] = {}
    for tag in re.findall(r"<meta\b[^>]*>", html, re.I):
        key = re.search(r'(?:property|name)="([^"]+)"', tag, re.I)
        val = re.search(r'content="([^"]*)"', tag, re.I)
        if key and val:
            metas.setdefault(key.group(1).lower(), html_unescape(val.group(1)))
    person = None
    for m in re.finditer(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html, re.S | re.I):
        try:
            doc = json.loads(m.group(1))
        except json.JSONDecodeError:
            continue
        nodes = doc.get("@graph", [doc]) if isinstance(doc, dict) else doc
        if isinstance(nodes, dict):
            nodes = [nodes]
        for node in nodes:
            t = node.get("@type") if isinstance(node, dict) else None
            if t == "Person" or (isinstance(t, list) and "Person" in t):
                person = node
                break
        if person:
            break
    if not isinstance(person, dict):
        return {}
    desc = metas.get("og:description") or metas.get("description") or ""
    name = str(person.get("name") or "").strip() or metas.get("og:title", "").split(" - ", 1)[0].strip()
    if not name:
        return {}
    addr = person.get("address")
    location = ""
    if isinstance(addr, dict):
        location = str(addr.get("addressLocality") or addr.get("addressCountry") or "").strip()
    elif isinstance(addr, str):
        location = addr.strip()
    if not location and (lm := re.search(r"Location:\s*([^·]+)", desc)):
        location = lm.group(1).strip()
    education = []
    for e in person.get("alumniOf") or []:
        if isinstance(e, dict) and (school := str(e.get("name") or "").strip()):
            role = e.get("member") if isinstance(e.get("member"), dict) else {}
            start, end = role.get("startDate"), role.get("endDate")
            dates = f"{start} - {end}" if start and end else (str(start) if start else None)
            education.append({"school": school, "degree": None, "dates": dates, "url": e.get("url")})
        elif isinstance(e, str) and e.strip():
            education.append({"school": e.strip(), "degree": None, "dates": None})
    experience = []
    works = person.get("worksFor") or []
    if isinstance(works, dict):
        works = [works]
    for w in works:
        if isinstance(w, dict) and (company := str(w.get("name") or "").strip()):
            experience.append({"company": company, "title": None, "location": None, "dates": None})
        elif isinstance(w, str) and w.strip():
            experience.append({"company": w.strip(), "title": None, "location": None, "dates": None})
    followers = None
    stat = person.get("interactionStatistic")
    if isinstance(stat, dict) and "follow" in str(stat.get("interactionType") or "").lower():
        try:
            followers = int(stat.get("userInteractionCount"))
        except (TypeError, ValueError):
            pass
    connections = None
    if cm := re.search(r"(\d[\d,]*)\+?\s+connections?\s+on LinkedIn", desc, re.I):
        try:
            connections = int(cm.group(1).replace(",", ""))
        except ValueError:
            pass
    image = ""
    img = person.get("image")
    if isinstance(img, dict):
        image = str(img.get("contentUrl") or "")
    elif isinstance(img, str):
        image = img
    image = html_unescape(image or metas.get("og:image", ""))
    languages = [
        str(l.get("name") or l.get("alternateName") or "") if isinstance(l, dict) else str(l)
        for l in (person.get("knowsLanguage") or [])
    ]
    awards = [
        str(a.get("name") or a.get("title") or "") if isinstance(a, dict) else str(a)
        for a in (person.get("awards") or [])
    ]
    posts = []
    seen_posts: set[str] = set()
    for purl in re.findall(r'data-see-more-link="([^"]+)"', html):
        purl = html_unescape(purl)
        if purl.startswith("https://www.linkedin.com/posts/") and purl not in seen_posts:
            seen_posts.add(purl)
            posts.append({"text": "", "kind": "activity", "url": purl, "date": None, "ago": None})
    return {
        "handle": slug,
        "name": name,
        "headline": None,
        "location": location,
        "url": f"https://www.linkedin.com/in/{slug}/",
        "image": image,
        "followers": followers,
        "connections": connections,
        "about": None,
        "experience": experience,
        "education": education,
        "skills": [],
        "languages": [x for x in languages if x],
        "awards": [x for x in awards if x],
        "badges": [],
        "posts": posts,
        "articles": [],
        "similar": [],
        "scrapedAt": None,
    }


def build_result(
    slug: str,
    parsed: dict,
    raw: bytes,
    http_status: int,
    vault_dir: Path,
    source: str = VIEWER_URL,
    via: str = "scrapier",
) -> dict:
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
        "source": source,
        "via": via,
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
    net_error = ""
    try:
        with opener().open(req, timeout=25) as resp:
            http_status = resp.status
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        http_status = exc.code
        raw = exc.read()
    except Exception as exc:
        net_error = str(exc)

    parsed = None
    if raw:
        try:
            parsed = json.loads(raw.decode("utf-8", errors="replace"))
        except json.JSONDecodeError:
            parsed = None
    if http_status == 200 and isinstance(parsed, dict) and parsed.get("ok") and isinstance(parsed.get("data"), dict):
        return build_result(slug, parsed, raw, http_status, vault_dir)

    reason = "rate_limited" if http_status == 429 else ("network_error" if not http_status else "viewer_failed")
    primary = error_result(slug, http_status, raw, parsed if isinstance(parsed, dict) else None, vault_dir, reason)
    if net_error:
        primary["evidence"]["error"] = net_error

    # Fallback: the public guest view through Google Translate's web proxy (no quota, no login).
    t_status, t_raw, t_err = fetch_translate(slug)
    if t_status == 200 and t_raw:
        tdata = parse_translate_html(t_raw.decode("utf-8", errors="replace"), slug)
        if tdata:
            fake = {"ok": True, "status": 200, "data": tdata, "cached": False, "ms": None, "rateLimit": None}
            res = build_result(
                slug, fake, t_raw, t_status, vault_dir,
                source=TRANSLATE_URL.format(slug=quote(slug, safe="")),
                via="google_translate_proxy",
            )
            res["evidence"]["primary_failure"] = {"source": VIEWER_URL, "http_status": http_status, "reason": reason}
            if isinstance(parsed, dict):
                if parsed.get("error"):
                    res["evidence"]["primary_failure"]["viewer_error"] = parsed.get("error")
                if parsed.get("rateLimit"):
                    res["evidence"]["primary_failure"]["rate_limit"] = parsed["rateLimit"]
            return res
    primary["evidence"]["translate_fallback"] = {
        "source": TRANSLATE_URL.format(slug=quote(slug, safe="")),
        "http_status": t_status,
        "error": t_err or "no_person_jsonld",
    }
    return primary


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
        thtml = (
            '<meta property="og:description" content="Location: Kyiv · 1 connection on LinkedIn">'
            '<script type="application/ld+json">{"@graph":[{"@type":"Person","name":"Test User",'
            '"address":{"addressLocality":"Kyiv"},"alumniOf":[{"name":"KPI",'
            '"member":{"startDate":2020,"endDate":2024}}]}]}</script>'
        )
        tdata = parse_translate_html(thtml, "test-user")
        assert tdata["name"] == "Test User" and tdata["education"][0]["dates"] == "2020 - 2024"
        assert tdata["connections"] == 1
    print("linkedin ok")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        _self_check()
    else:
        main()
