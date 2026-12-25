# /// script
# requires-python = ">=3.11"
# dependencies = ["httpx>=0.27", "pillow>=10.0", "imagehash>=4.3"]
# ///
"""Passive profile extractor: GitHub/GitLab public APIs + HTML (og, JSON-LD, itemprop, mailto/tel, rel=me, IOCs, avatar pHash)."""

from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
import re
import sys
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, urljoin, urlparse

import httpx
import imagehash
from PIL import Image, ImageStat

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
from core.ioc import extract_iocs  # noqa: E402

# Strict interstitial phrases only (never bare "captcha", which appears in normal GitHub/web HTML)
BOT_MARKERS = (
    "<title>just a moment...</title>",
    "attention required! | cloudflare",
    "verify you are human",
    "cf-challenge-running",
    "checking your browser before accessing",
)


SOCIAL_HOSTS = (
    "linkedin.com", "t.me", "telegram.me", "x.com", "twitter.com", "leetcode.com",
    "gitlab.com", "github.com", "instagram.com", "facebook.com", "youtube.com",
    "reddit.com", "vk.com", "threads.net", "bsky.app", "habr.com", "medium.com", "dev.to",
)
URL_RE = re.compile(r"https?://[^\s<>\"')\]`]+")
NOISE_HANDLES = {"@author", "@property", "@media", "@keyframes", "@import", "@supports", "@font-face", "@layer", "@charset", "@context", "@type", "@id"}


def classify_url(url: str) -> str:
    host = (urlparse(url).hostname or "").lower().removeprefix("www.")
    return "profile_url" if any(host == s or host.endswith("." + s) for s in SOCIAL_HOSTS) else "url"


def extract_text_urls(text: str, add, skip_host: str = "") -> None:
    for raw in URL_RE.findall(text):
        u = raw.rstrip(".,;:!?")
        host = (urlparse(u).hostname or "").lower().removeprefix("www.")
        if not host or (skip_host and host == skip_host):
            continue
        add(classify_url(u), u, "REGISTERED_WITH" if classify_url(u) == "profile_url" else "MENTIONED_IN")


def now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def save_vault(vault_dir: Path, data: bytes) -> tuple[str, str]:
    vault_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(data).hexdigest()
    path = vault_dir / f"{digest}.bin"
    path.write_bytes(data)
    return digest, str(path)


def archive_avatar(client: httpx.Client, vault_dir: Path, img_url: str, add) -> dict:
    try:
        ir = client.get(img_url, timeout=10)
        if ir.status_code == 200 and ir.content:
            digest = hashlib.sha256(ir.content).hexdigest()
            ctype = (ir.headers.get("content-type") or "").lower()
            ext = "jpg" if "jpeg" in ctype or "jpg" in ctype else "webp" if "webp" in ctype else "gif" if "gif" in ctype else "png"
            snap_dir = REPO_ROOT / "snapshots"
            snap_dir.mkdir(parents=True, exist_ok=True)
            local_path = snap_dir / f"{digest}.{ext}"
            local_path.write_bytes(ir.content)
            rel_path = f"snapshots/{digest}.{ext}"
            info: dict = {"avatar_url": img_url, "avatar_sha256": digest, "avatar_local_path": rel_path}
            try:
                img = Image.open(io.BytesIO(ir.content))
                ph = str(imagehash.phash(img))
                stddev = round(float(ImageStat.Stat(img.convert("L")).stddev[0]), 2)
                info["avatar_phash"] = ph
                info["avatar_stddev"] = stddev
                add("image", rel_path, "MENTIONED_IN", meta={
                    "phash": ph,
                    "sha256": digest,
                    "local_path": rel_path,
                    "source_url": img_url,
                    "stddev": stddev,
                })
            except Exception as exc:
                print(f"phash skip: {exc}", file=sys.stderr)
            return info
    except Exception as exc:
        print(f"avatar skip: {exc}", file=sys.stderr)
    return {}


class PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.meta: dict[str, str] = {}
        self.rel_me: list[str] = []
        self.links: list[str] = []
        self.mailto: list[str] = []
        self.tel: list[str] = []
        self.ld_json: list[str] = []
        self.itemprops: dict[str, list[str]] = {}
        self.text_parts: list[str] = []
        self._skip = False
        self._in_ld = False
        self._cur_ld: list[str] = []
        self._cur_prop: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "script" and a.get("type", "").lower() == "application/ld+json":
            self._in_ld = True
            self._cur_ld = []
            return
        if tag in {"script", "style", "noscript"}:
            self._skip = True
            return
        if prop := a.get("itemprop", "").lower():
            if prop in {"homelocation", "address", "location", "email", "telephone", "url", "sameas", "name", "worksloc"}:
                if a.get("content"):
                    self.itemprops.setdefault(prop, []).append(a["content"].strip())
                elif a.get("href"):
                    self.itemprops.setdefault(prop, []).append(a["href"].strip())
                else:
                    self._cur_prop = prop
        if tag == "meta":
            key = (a.get("property") or a.get("name") or "").lower()
            if key in {"og:title", "og:description", "og:image", "description"} and a.get("content"):
                self.meta.setdefault(key, a["content"].strip())
        elif tag in {"a", "link"} and a.get("href"):
            href = a["href"].strip()
            low = href.lower()
            if low.startswith("mailto:"):
                self.mailto.append(href[7:].split("?", 1)[0].strip())
                return
            if low.startswith("tel:"):
                self.tel.append(href[4:].strip())
                return
            rels = set(a.get("rel", "").lower().split())
            if "me" in rels:
                self.rel_me.append(href)
            elif tag == "a":
                self.links.append(href)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script" and self._in_ld:
            self._in_ld = False
            self.ld_json.append("".join(self._cur_ld))
            return
        if tag in {"script", "style", "noscript"}:
            self._skip = False
        self._cur_prop = None

    def handle_data(self, data: str) -> None:
        if self._in_ld:
            self._cur_ld.append(data)
            return
        if self._cur_prop and data.strip():
            self.itemprops.setdefault(self._cur_prop, []).append(data.strip())
        if not self._skip and data.strip():
            self.text_parts.append(data.strip())


def emit(origin: str, status: str, conf: str, evidence: dict, pivots: list | None = None) -> None:
    print(json.dumps({
        "tool": "page_extract",
        "origin_source": origin,
        "status": status,
        "confidence": conf,
        "checked_at": now(),
        "evidence": evidence,
        "pivots": pivots or [],
    }, ensure_ascii=False))


def make_pivot_adder():
    pivots: list[dict] = []
    seen: set[tuple[str, str]] = set()

    def add(ptype: str, val: str, edge_type: str = "MENTIONED_IN", meta: dict | None = None) -> None:
        val = (val or "").strip()
        if not val or (ptype, val.lower()) in seen:
            return
        seen.add((ptype, val.lower()))
        entry: dict = {"type": ptype, "value": val, "edge_type": edge_type, "auto_expand": False}
        if meta:
            entry["meta"] = meta
        pivots.append(entry)

    return pivots, add


def extract_twitch_profile(client: httpx.Client, vault_dir: Path, login: str) -> bool:
    slug = login.strip().lstrip("@").lower()
    if not slug:
        return False
    r = client.get(f"https://api.ivr.fi/v2/twitch/user?login={quote(slug)}", timeout=12)
    if r.status_code != 200:
        return False
    try:
        rows = r.json()
    except Exception:
        return False
    if not isinstance(rows, list) or not rows:
        emit("twitch_ivr_api", "not_found", "high", {"url": str(r.url), "http_status": 200})
        return True
    u = rows[0]
    digest, vpath = save_vault(vault_dir, r.content)
    pivots, add = make_pivot_adder()

    if u.get("displayName"):
        add("display_name", u["displayName"], "REGISTERED_WITH")
    if u.get("bio"):
        extract_text_urls(u["bio"], add, skip_host="twitch.tv")
        for item in extract_iocs(u["bio"]):
            if item["type"] != "domain":
                add(item["type"], item["raw"], "MENTIONED_IN")

    # Socials/panels if returned by ivr.fi
    for key in ("social", "socials", "links"):
        raw_soc = u.get(key)
        if isinstance(raw_soc, dict):
            for sv in raw_soc.values():
                if isinstance(sv, str) and sv.startswith("http"):
                    add(classify_url(sv), sv, "REGISTERED_WITH")
        elif isinstance(raw_soc, list):
            for sv in raw_soc:
                if isinstance(sv, str) and sv.startswith("http"):
                    add(classify_url(sv), sv, "REGISTERED_WITH")
                elif isinstance(sv, dict) and str(sv.get("url", "")).startswith("http"):
                    add(classify_url(sv["url"]), sv["url"], "REGISTERED_WITH")

    # Archive real custom avatar (skip Twitch default placeholder avatars)
    avatar_info: dict = {}
    logo = u.get("logo") or ""
    if logo and "user-default-pictures" not in logo:
        avatar_info = archive_avatar(client, vault_dir, logo, add)

    # Useful passive Twitch OSINT lookup links
    add("url", f"https://twitchtracker.com/{slug}", "MENTIONED_IN")
    add("url", f"https://sullygnome.com/channel/{slug}", "MENTIONED_IN")
    add("url", f"https://streamscharts.com/channels/{slug}", "MENTIONED_IN")
    add("url", f"https://api.ivr.fi/v2/twitch/user?login={slug}", "MENTIONED_IN")

    roles = u.get("roles") or {}
    emit("twitch_ivr_api", "found", "high", {
        "url": f"https://www.twitch.tv/{slug}",
        "api_url": str(r.url),
        "twitch_id": u.get("id"),
        "login": u.get("login"),
        "display_name": u.get("displayName"),
        "bio": u.get("bio"),
        "followers": u.get("followers"),
        "banned": u.get("banned"),
        "ban_reason": u.get("banReason"),
        "created_at": u.get("createdAt"),
        "updated_at": u.get("updatedAt"),
        "is_affiliate": bool(roles.get("isAffiliate")),
        "is_partner": bool(roles.get("isPartner")),
        "is_staff": bool(roles.get("isStaff")),
        "vault_path": vpath,
        "sha256": digest,
        "valid_from": u.get("createdAt") or now(),
        "valid_to": None,
        **avatar_info,
    }, pivots[:50])
    return True


def extract_github_profile(client: httpx.Client, vault_dir: Path, username: str) -> bool:
    r = client.get(f"https://api.github.com/users/{username}", headers={"Accept": "application/vnd.github+json"}, timeout=12)
    if r.status_code == 404:
        emit("github_profile_api", "not_found", "high", {"url": str(r.url), "http_status": 404})
        return True
    if r.status_code != 200:
        return False  # fallback to HTML
    digest, vpath = save_vault(vault_dir, r.content)
    u = r.json()
    pivots, add = make_pivot_adder()

    if u.get("name"):
        add("display_name", u["name"], "REGISTERED_WITH")
    if u.get("location"):
        add("location", u["location"], "MENTIONED_IN")
    if u.get("company"):
        add("company", u["company"].lstrip("@"), "MEMBER_OF")
    if u.get("email"):
        add("email", u["email"], "REGISTERED_WITH")
    if u.get("blog"):
        blog = u["blog"] if "://" in u["blog"] else f"https://{u['blog']}"
        add("url", blog, "REGISTERED_WITH")
    if u.get("twitter_username"):
        add("profile_url", f"https://x.com/{u['twitter_username']}", "REGISTERED_WITH")
    if u.get("bio"):
        for item in extract_iocs(u["bio"]):
            add(item["type"], item["raw"], "MENTIONED_IN")

    # Social accounts endpoint (public)
    sr = client.get(f"https://api.github.com/users/{username}/social_accounts", headers={"Accept": "application/vnd.github+json"}, timeout=10)
    if sr.status_code == 200:
        for acc in sr.json():
            if acc.get("url"):
                add("profile_url", acc["url"], "REGISTERED_WITH")

    # Profile README repo (<login>/<login>) often holds LinkedIn, Telegram, site, bio links
    login = u.get("login") or username
    readme_text = ""
    rr = client.get(f"https://api.github.com/repos/{login}/{login}/readme", headers={"Accept": "application/vnd.github+json"}, timeout=10)
    if rr.status_code == 200:
        try:
            content = rr.json().get("content", "")
            readme_text = base64.b64decode(content).decode("utf-8", errors="replace")
            extract_text_urls(readme_text, add)
            for item in extract_iocs(readme_text):
                if item["type"] != "domain":
                    add(item["type"], item["raw"], "MENTIONED_IN")
        except Exception as exc:
            print(f"readme skip: {exc}", file=sys.stderr)

    avatar_info = archive_avatar(client, vault_dir, u["avatar_url"], add) if u.get("avatar_url") else {}
    emit("github_profile_api", "found" if pivots else "unknown", "high", {
        "url": u.get("html_url", f"https://github.com/{username}"),
        "http_status": 200,
        "bio": u.get("bio"),
        "location": u.get("location"),
        "company": u.get("company"),
        "blog": u.get("blog"),
        "email": u.get("email"),
        "readme_found": bool(readme_text),
        "vault_path": vpath,
        "sha256": digest,
        "valid_from": now(),
        "valid_to": None,
        **avatar_info,
    }, pivots[:50])
    return True


def extract_gitlab_profile(client: httpx.Client, vault_dir: Path, username: str) -> bool:
    r = client.get(f"https://gitlab.com/api/v4/users?username={username}", timeout=12)
    if r.status_code != 200:
        return False
    users = r.json()
    if not users:
        emit("gitlab_profile_api", "not_found", "high", {"url": str(r.url), "http_status": 200})
        return True
    u = users[0]
    digest, vpath = save_vault(vault_dir, r.content)
    pivots, add = make_pivot_adder()
    if u.get("name"):
        add("display_name", u["name"], "REGISTERED_WITH")
    if u.get("location"):
        add("location", u["location"], "MENTIONED_IN")
    if u.get("organization"):
        add("company", u["organization"], "MEMBER_OF")
    if u.get("website_url"):
        url = u["website_url"] if "://" in u["website_url"] else f"https://{u['website_url']}"
        add("url", url, "REGISTERED_WITH")
    if u.get("twitter"):
        add("profile_url", f"https://x.com/{u['twitter'].lstrip('@')}", "REGISTERED_WITH")
    if u.get("linkedin"):
        li = u["linkedin"] if "://" in u["linkedin"] else f"https://linkedin.com/in/{li}"
        add("profile_url", li, "REGISTERED_WITH")
    if u.get("bio"):
        for item in extract_iocs(u["bio"]):
            add(item["type"], item["raw"], "MENTIONED_IN")
    avatar_info = archive_avatar(client, vault_dir, u["avatar_url"], add) if u.get("avatar_url") else {}
    emit("gitlab_profile_api", "found" if pivots else "unknown", "high", {
        "url": u.get("web_url", f"https://gitlab.com/{username}"),
        "http_status": 200,
        "bio": u.get("bio"),
        "location": u.get("location"),
        "organization": u.get("organization"),
        "website_url": u.get("website_url"),
        "vault_path": vpath,
        "sha256": digest,
        "valid_from": now(),
        "valid_to": None,
        **avatar_info,
    }, pivots[:50])
    return True


def extract_leetcode_profile(client: httpx.Client, vault_dir: Path, username: str) -> bool:
    query = (
        "query($u: String!) { matchedUser(username: $u) { "
        "username githubUrl twitterUrl linkedinUrl "
        "profile { realName userAvatar aboutMe countryName company websites } } }"
    )
    r = client.post(
        "https://leetcode.com/graphql",
        json={"query": query, "variables": {"u": username}},
        headers={"Content-Type": "application/json"},
        timeout=12,
    )
    if r.status_code != 200:
        return False
    mu = (r.json().get("data") or {}).get("matchedUser")
    if not mu:
        emit("leetcode_graphql", "not_found", "high", {"url": f"https://leetcode.com/u/{username}/", "http_status": 200})
        return True
    digest, vpath = save_vault(vault_dir, r.content)
    prof = mu.get("profile") or {}
    pivots, add = make_pivot_adder()

    if prof.get("realName"):
        add("display_name", prof["realName"], "REGISTERED_WITH")
    if prof.get("countryName"):
        add("location", prof["countryName"], "MENTIONED_IN")
    if prof.get("company"):
        add("company", prof["company"], "MEMBER_OF")
    for k in ("githubUrl", "twitterUrl", "linkedinUrl"):
        if mu.get(k):
            add("profile_url", mu[k], "REGISTERED_WITH")
    for w in prof.get("websites") or []:
        if w:
            w_url = w if "://" in w else f"https://{w}"
            add(classify_url(w_url), w_url, "REGISTERED_WITH")
    if prof.get("aboutMe"):
        extract_text_urls(prof["aboutMe"], add)
        for item in extract_iocs(prof["aboutMe"]):
            if item["type"] != "domain":
                add(item["type"], item["raw"], "MENTIONED_IN")
    avatar_info = archive_avatar(client, vault_dir, prof["userAvatar"], add) if prof.get("userAvatar") else {}
    emit("leetcode_graphql", "found" if pivots else "unknown", "high", {
        "url": f"https://leetcode.com/u/{username}/",
        "http_status": 200,
        "about": prof.get("aboutMe"),
        "location": prof.get("countryName"),
        "company": prof.get("company"),
        "vault_path": vpath,
        "sha256": digest,
        "valid_from": now(),
        "valid_to": None,
        **avatar_info,
    }, pivots[:50])
    return True


def extract_faceit_profile(client: httpx.Client, vault_dir: Path, nickname: str) -> bool:
    """Public FACEIT users API extractor (games, elo, Steam64, avatar pHash, friends)."""
    api_url = f"https://www.faceit.com/api/users/v1/nicknames/{quote(nickname, safe='')}"
    r = client.get(api_url, timeout=12)
    if r.status_code == 404:
        emit("faceit_api", "not_found", "medium", {"url": api_url, "http_status": 404})
        return True
    if r.status_code != 200:
        return False
    try:
        data = r.json().get("payload") or {}
    except Exception:
        return False
    if not data.get("id"):
        return False

    digest, vpath = save_vault(vault_dir, r.content)
    pivots, add = make_pivot_adder()
    nick = data.get("nickname") or nickname
    country = (data.get("country") or "").upper()
    if country:
        add("location", country)

    steam = (data.get("platforms") or {}).get("steam") or {}
    steam64 = str(steam.get("id64") or "").strip()
    steam_nick = str(steam.get("nickname") or "").strip()
    if steam64:
        add("profile_url", f"https://steamcommunity.com/profiles/{steam64}", "SAME_AS")
    if steam_nick and steam_nick.lower() != nick.lower():
        add("username", steam_nick, "SAME_AS")

    games_out: dict[str, dict] = {}
    for gname, gdata in (data.get("games") or {}).items():
        if not isinstance(gdata, dict):
            continue
        games_out[gname] = {
            "elo": gdata.get("faceit_elo"),
            "level": gdata.get("skill_level"),
            "region": gdata.get("region"),
            "game_id": gdata.get("game_id"),
            "game_name": gdata.get("game_name"),
        }
        add("url", f"https://www.faceit.com/en/players/{quote(nick, safe='')}/stats/{gname}", "MENTIONED_IN")

    friend_ids = list(data.get("friends") or [])
    friends_out: list[dict] = []
    for fid in friend_ids[:15]:
        try:
            fr = client.get(f"https://www.faceit.com/api/users/v1/users/{quote(str(fid), safe='')}", timeout=8)
            if fr.status_code != 200:
                continue
            fp = fr.json().get("payload") or {}
            fnick = fp.get("nickname")
            if not fnick:
                continue
            f_steam = ((fp.get("platforms") or {}).get("steam") or {}).get("id64")
            f_elo = ((fp.get("games") or {}).get("cs2") or (fp.get("games") or {}).get("csgo") or {}).get("faceit_elo")
            friends_out.append({
                "id": fp.get("id"),
                "nickname": fnick,
                "country": (fp.get("country") or "").upper() or None,
                "elo": f_elo,
                "steam64": f_steam,
            })
            add("profile_url", f"https://www.faceit.com/en/players/{quote(fnick, safe='')}", "MENTIONED_IN")
            add("username", fnick, "MENTIONED_IN")
        except Exception:
            continue

    avatar_info = archive_avatar(client, vault_dir, data["avatar"], add) if data.get("avatar") else {}
    emit("faceit_api", "found", "high", {
        "url": f"https://www.faceit.com/en/players/{quote(nick, safe='')}",
        "api_url": api_url,
        "faceit_id": data.get("id"),
        "nickname": nick,
        "country": country or None,
        "created_at": data.get("created_at"),
        "memberships": data.get("memberships") or [],
        "steam_id": steam.get("id"),
        "steam_id64": steam64 or None,
        "games": games_out,
        "friends_total": len(friend_ids),
        "friends": friends_out,
        "note": "Detailed match stats API is Cloudflare-gated; stats link emitted for manual view.",
        "vault_path": vpath,
        "sha256": digest,
        "valid_from": data.get("created_at") or now(),
        "valid_to": None,
        **avatar_info,
    }, pivots[:50])
    return True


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
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().removeprefix("www.")
    path_parts = [p for p in parsed.path.split("/") if p]

    try:
        with httpx.Client(proxy=proxy, follow_redirects=True, timeout=15, headers={"User-Agent": "Mozilla/5.0"}) as client:
            # Fast structured public API extractors (GitHub, GitLab, LeetCode)
            if host == "github.com" and len(path_parts) == 1:
                if extract_github_profile(client, vault_dir, path_parts[0]):
                    return
            if host == "gitlab.com" and len(path_parts) == 1:
                if extract_gitlab_profile(client, vault_dir, path_parts[0]):
                    return
            if host == "leetcode.com" and path_parts:
                lc_user = path_parts[1] if path_parts[0] == "u" and len(path_parts) > 1 else path_parts[0]
                if extract_leetcode_profile(client, vault_dir, lc_user):
                    return
            if host == "twitch.tv" and len(path_parts) == 1:
                if extract_twitch_profile(client, vault_dir, path_parts[0]):
                    return
            if host == "faceit.com" and "players" in path_parts:
                idx = path_parts.index("players")
                if idx + 1 < len(path_parts):
                    if extract_faceit_profile(client, vault_dir, path_parts[idx + 1]):
                        return
            if host == "instagram.com" and path_parts:
                ig_user = path_parts[0].lstrip("@")
                if ig_user and ig_user.lower() not in {"p", "reel", "reels", "stories", "explore", "accounts"}:
                    pivots, add = make_pivot_adder()
                    add("url", f"https://www.instagram.com/{quote(ig_user, safe='')}/followers/", "MENTIONED_IN")
                    add("url", f"https://www.instagram.com/{quote(ig_user, safe='')}/following/", "MENTIONED_IN")
                    add("url", f"https://web.archive.org/web/*/instagram.com/{quote(ig_user, safe='')}*", "MENTIONED_IN")
                    add("url", f"https://www.google.com/search?q={quote(f'site:instagram.com \"{ig_user}\"')}", "MENTIONED_IN")
                    emit("instagram_manual_fallback", "unknown", "low", {
                        "url": url,
                        "reason": "login_wall",
                        "note": "Instagram hides followers/following behind login. Open links manually and use right-click -> Import followers/following.",
                        "valid_from": now(),
                        "valid_to": None,
                    }, pivots)
                    return
            # LinkedIn requires login/anti-bot verification — never bypass; return legitimate manual/archive links
            if host == "linkedin.com":
                pivots, add = make_pivot_adder()
                slug = path_parts[1] if len(path_parts) > 1 and path_parts[0] == "in" else ""
                wb = f"https://web.archive.org/web/*/{url}"
                gg = f"https://www.google.com/search?q={quote(f'site:linkedin.com/in/{slug}' if slug else f'\"{url}\"')}"
                add("url", wb, "MENTIONED_IN")
                add("url", gg, "MENTIONED_IN")
                emit("linkedin_manual_fallback", "unknown", "low", {
                    "url": url,
                    "reason": "login_wall",
                    "note": "Use Open URL + Bulk IOC paste, or check archive/search links",
                    "valid_from": now(),
                    "valid_to": None,
                }, pivots)
                return

            resp = client.get(url)
            if resp.status_code in {403, 429} or resp.status_code >= 500:
                emit("page_extract_http", "unknown", "low", {"url": str(resp.url), "http_status": resp.status_code})
                return
            if resp.status_code == 404:
                emit("page_extract_http", "not_found", "medium", {"url": str(resp.url), "http_status": 404})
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

            is_challenge = any(m in low_html for m in BOT_MARKERS) or (len(body_text.strip()) < 40 and not parser.meta and not parser.ld_json)
            if is_challenge:
                emit("page_extract_http", "unknown", "low", {"url": final_url, "http_status": resp.status_code, "vault_path": vpath, "sha256": digest, "reason": "challenge_or_spa"})
                return

            pivots, add = make_pivot_adder()
            if title := parser.meta.get("og:title"):
                add("display_name", title)
            for e in parser.mailto:
                add("email", e, "REGISTERED_WITH")
            for p in parser.tel:
                add("phone", p, "REGISTERED_WITH")
            for prop, vals in parser.itemprops.items():
                for v in vals:
                    if prop in {"homelocation", "address", "location", "worksloc"}:
                        add("location", v)
                    elif prop == "email":
                        add("email", v, "REGISTERED_WITH")
                    elif prop == "telephone":
                        add("phone", v, "REGISTERED_WITH")
                    elif prop in {"url", "sameas"} and v.startswith("http"):
                        add("profile_url", v)

            # Parse schema.org JSON-LD (Person / ProfilePage)
            for blob in parser.ld_json:
                try:
                    data = json.loads(blob)
                    objs = data if isinstance(data, list) else [data]
                    for obj in objs:
                        if not isinstance(obj, dict):
                            continue
                        if obj.get("name"):
                            add("display_name", str(obj["name"]))
                        if obj.get("email"):
                            add("email", str(obj["email"]).removeprefix("mailto:"), "REGISTERED_WITH")
                        if obj.get("telephone"):
                            add("phone", str(obj["telephone"]), "REGISTERED_WITH")
                        if addr := obj.get("address") or obj.get("homeLocation"):
                            loc = addr if isinstance(addr, str) else addr.get("name") or addr.get("addressLocality") or addr.get("addressCountry")
                            if loc:
                                add("location", str(loc))
                        same_as = obj.get("sameAs") or []
                        for s in ([same_as] if isinstance(same_as, str) else same_as):
                            if isinstance(s, str) and s.startswith("http"):
                                add("profile_url", s, "REGISTERED_WITH")
                except Exception:
                    pass

            for href in parser.rel_me:
                full = urljoin(final_url, href)
                if full.startswith(("http://", "https://")):
                    add("profile_url", full, "REGISTERED_WITH")

            ext_count = 0
            for href in parser.links:
                if ext_count >= 25:
                    break
                full = urljoin(final_url, href)
                p = urlparse(full)
                if p.scheme in {"http", "https"} and p.hostname and p.hostname != base_host:
                    add(classify_url(full), full)
                    ext_count += 1

            # Also pull plain-text URLs (e.g. inside <pre>/<code>/bio) not wrapped in <a href>
            ioc_src = f"{parser.meta.get('og:description', '')}\n{parser.meta.get('description', '')}\n{body_text[:25000]}"
            extract_text_urls(ioc_src, add, skip_host=base_host.removeprefix("www."))
            for item in extract_iocs(ioc_src):
                if item["type"] == "domain":
                    continue
                if item["type"] == "username" and item["raw"].lower() in NOISE_HANDLES:
                    continue
                add(item["type"], item["raw"])

            avatar_info = archive_avatar(client, vault_dir, urljoin(final_url, parser.meta["og:image"]), add) if parser.meta.get("og:image") else {}
            emit("page_extract_http", "found" if pivots else "unknown", "medium" if pivots else "low", {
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
        emit("page_extract_http", "unknown", "low", {"url": url, "error": str(exc)})


if __name__ == "__main__":
    main()
