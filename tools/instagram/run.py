# /// script
# requires-python = ">=3.11"
# dependencies = ["curl-cffi>=0.17.1"]
# ///
"""Instagram profile + followers/following lists via the logged-in web API (INSTAGRAM_SESSIONID)."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlparse

from curl_cffi import requests

APP_ID = "936619743392459"
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
API_HOSTS = ("https://www.instagram.com", "https://i.instagram.com")
PAGE_SIZE = 50
DELAY_RANGE = (2.0, 5.0)
DEFAULT_MAX_ACCOUNTS = 1000
HARD_PAGE_LIMIT = 500
HTML_LIMIT = 3_000_000
SKIP_PATHS = {"p", "reel", "reels", "stories", "explore", "accounts", "direct", "tv"}
AUTH_CODES = {"login_required", "checkpoint_required", "rate_limited"}


class IgError(Exception):
    def __init__(self, code: str, message: str = "") -> None:
        self.code = code
        super().__init__(message or code)


def now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def save_vault(vault_dir: Path, data: bytes) -> tuple[str, str]:
    vault_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(data).hexdigest()
    path = vault_dir / f"{digest}.bin"
    path.write_bytes(data)
    return digest, str(path)


def parse_username(value: str) -> str | None:
    raw = value.strip()
    if not raw:
        return None
    if "instagram.com" in raw.lower() or "://" in raw:
        p = urlparse(raw if "://" in raw else f"https://{raw}")
        host = (p.hostname or "").lower()
        if host != "instagram.com" and not host.endswith(".instagram.com"):
            return None
        parts = [x for x in p.path.split("/") if x]
        if not parts:
            return None
        if parts[0].lower() in SKIP_PATHS:
            return None
        handle = parts[0].lstrip("@")
    else:
        handle = raw.lstrip("@")
    if not re.fullmatch(r"[A-Za-z0-9._]{1,30}", handle):
        return None
    if handle.lower() in {"undefined", "null", "none"}:
        return None
    return handle


def parse_profile_html(html: str, username: str) -> dict:
    i = html.find('"xig_user_by_username"')
    if i < 0:
        return {}
    seg = html[i:i + 80_000]

    def grab(pat: str) -> str:
        m = re.search(pat, seg)
        return m.group(1) if m else ""

    def jstr(pat: str) -> str:
        m = re.search(pat, seg)
        if not m:
            return ""
        try:
            return json.loads(f'"{m.group(1)}"')
        except Exception:
            return m.group(1)

    def as_int(raw: str) -> int | None:
        try:
            return int(raw) if raw != "" else None
        except ValueError:
            return None

    pk = grab(r'"pk":"(\d+)"')
    if not pk:
        return {}
    priv = grab(r'"is_private":(true|false)')
    ver = grab(r'"is_verified":(true|false)')
    fb = grab(r'"followed_by_viewer":(true|false)')
    return {
        "pk": pk,
        "username": grab(r'"username":"([^"]+)"') or username,
        "full_name": jstr(r'"full_name":"((?:[^"\\]|\\.)*)"') or username,
        "biography": jstr(r'"biography":"((?:[^"\\]|\\.)*)"'),
        "follower_count": as_int(grab(r'"follower_count":(\d+)')),
        "following_count": as_int(grab(r'"following_count":(\d+)')),
        "is_private": priv == "true",
        "is_verified": ver == "true",
        "followed_by_viewer": (fb == "true") if fb else None,
    }


def make_session(sessionid: str):
    sid = sessionid.strip().strip("\"'")
    if sid.lower().startswith("sessionid="):
        sid = sid.split("=", 1)[1]
    session = requests.Session(impersonate="chrome")
    session.headers.update({"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"})
    try:
        session.get("https://www.instagram.com/", timeout=25)
    except Exception as exc:
        print(f"instagram warmup: {exc}", file=sys.stderr)
    csrf = session.cookies.get("csrftoken", "") or ""
    session.cookies.set("sessionid", sid, domain=".instagram.com", path="/")
    session.headers.update({
        "X-IG-App-ID": APP_ID,
        "X-CSRFToken": csrf,
        "X-Requested-With": "XMLHttpRequest",
        "Referer": "https://www.instagram.com/",
        "Accept": "*/*",
    })
    return session


def api_get_json(session, path: str, params: dict | None = None, referer: str | None = None) -> dict:
    last_error = ""
    last_status = 0
    for base in API_HOSTS:
        try:
            headers = {"Referer": referer} if referer else None
            r = session.get(
                base + path, params=params, headers=headers, timeout=30, allow_redirects=True
            )
        except Exception as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            continue
        last_status = r.status_code
        final = str(r.url)
        if "/accounts/login" in final:
            raise IgError("login_required", "Redirected to /accounts/login")
        if "/challenge" in final:
            raise IgError("checkpoint_required", "Redirected to /challenge")
        ctype = (r.headers.get("content-type") or "").lower()
        data = None
        if "json" in ctype:
            try:
                data = r.json()
            except ValueError:
                data = None
        if r.status_code == 429:
            raise IgError("rate_limited", "HTTP 429")
        if r.status_code in (401, 403):
            msg = data.get("message") if isinstance(data, dict) else ""
            code = "login_required" if r.status_code == 401 or (isinstance(data, dict) and data.get("require_login")) else "forbidden"
            raise IgError(code, str(msg or f"HTTP {r.status_code}"))
        if isinstance(data, dict):
            if data.get("require_login"):
                raise IgError("login_required", str(data.get("message") or "require_login"))
            if data.get("checkpoint_url"):
                raise IgError("checkpoint_required", str(data.get("message") or "checkpoint"))
            if data.get("status") == "fail":
                msg = str(data.get("message") or "api_fail")
                code = "rate_limited" if "wait" in msg.lower() else "api_fail"
                raise IgError(code, msg)
        if r.status_code == 200 and isinstance(data, dict):
            return data
        last_error = f"HTTP {r.status_code}" + ("" if data is not None else " non-JSON")
    raise IgError("http_error", last_error or f"HTTP {last_status}")


def resolve_profile(session, username: str) -> tuple[dict | None, str, str]:
    # Public HTML is fetched anonymously: an invalid/expired sessionid cookie makes IG redirect
    # /<user>/ to the homepage, which would hide the embedded profile JSON.
    html = ""
    note = ""
    try:
        r = requests.get(
            f"https://www.instagram.com/{quote(username, safe='')}/",
            impersonate="chrome",
            headers={"Accept-Language": "en-US,en;q=0.9"},
            timeout=30,
            allow_redirects=True,
        )
        if r.status_code == 200:
            html = r.text[:HTML_LIMIT]
        else:
            note = f"HTTP {r.status_code}"
    except Exception as exc:
        note = f"{type(exc).__name__}: {exc}"
    prof = parse_profile_html(html, username) if html else {}
    if prof.get("pk") and prof.get("follower_count") is not None:
        return prof, "ok", ""

    try:
        data = api_get_json(
            session, "/api/v1/users/web_profile_info/", {"username": username},
            referer=f"https://www.instagram.com/{username}/",
        )
        user = (data.get("data") or {}).get("user") if isinstance(data, dict) else None
        if not isinstance(user, dict) or not (user.get("id") or user.get("pk")):
            return None, "profile_not_resolved", "user missing from web_profile_info"
        followed_by = user.get("followed_by_viewer")
        prof = {
            "pk": str(user.get("id") or user.get("pk")),
            "username": user.get("username") or username,
            "full_name": user.get("full_name") or username,
            "biography": user.get("biography") or "",
            "follower_count": (user.get("edge_followed_by") or {}).get("count"),
            "following_count": (user.get("edge_follow") or {}).get("count"),
            "is_private": bool(user.get("is_private")),
            "is_verified": bool(user.get("is_verified")),
            "followed_by_viewer": bool(followed_by) if followed_by is not None else None,
        }
        return prof, "ok", ""
    except IgError as exc:
        return None, "profile_not_resolved" if exc.code == "http_error" else exc.code, str(exc) or note


def collect_relationship(
    session,
    uid: str,
    username: str,
    relation: str,
    *,
    max_accounts: int | None = DEFAULT_MAX_ACCOUNTS,
    delay: tuple[float, float] = DELAY_RANGE,
    api_get=None,
    sleep=time.sleep,
) -> tuple[list[dict], bool, str, str, int]:
    api_get = api_get or api_get_json
    users: list[dict] = []
    seen: set[str] = set()
    max_id: str | None = None
    pages = 0
    complete = False
    error = ""
    stop_reason = ""

    while True:
        if max_accounts and len(users) >= max_accounts:
            stop_reason = "max_accounts"
            break
        params: dict[str, str | int] = {"count": PAGE_SIZE}
        if max_id:
            params["max_id"] = max_id
        try:
            data = api_get(
                session, f"/api/v1/friendships/{uid}/{relation}/", params,
                referer=f"https://www.instagram.com/{username}/{relation}/",
            )
        except IgError as exc:
            error = exc.code
            break
        except Exception as exc:
            error = f"network_error:{type(exc).__name__}"
            break
        pages += 1
        batch = data.get("users") if isinstance(data, dict) else None
        if not isinstance(batch, list):
            error = "bad_response"
            break
        for u in batch:
            if not isinstance(u, dict):
                continue
            handle = str(u.get("username") or "").strip()
            if not handle:
                continue
            pk = str(u.get("pk") or u.get("id") or "").strip()
            keys = [k for k in (pk, handle.lower()) if k]
            if any(k in seen for k in keys):
                continue
            seen.update(keys)
            users.append({
                "pk": pk,
                "username": handle,
                "full_name": str(u.get("full_name") or ""),
                "is_private": bool(u.get("is_private")),
                "is_verified": bool(u.get("is_verified")),
            })
            if max_accounts and len(users) >= max_accounts:
                break
        nxt = data.get("next_max_id")
        if not nxt:
            complete = True
            break
        if str(nxt) == str(max_id):
            error = "cursor_stuck"
            break
        if max_accounts and len(users) >= max_accounts:
            stop_reason = "max_accounts"
            break
        if pages >= HARD_PAGE_LIMIT:
            stop_reason = "page_limit"
            break
        max_id = str(nxt)
        if delay and delay[1] > 0:
            sleep(random.uniform(delay[0], delay[1]))
    return users, complete, error, stop_reason, pages


def list_pivots(followers: list[dict], following: list[dict]) -> list[dict]:
    pivots: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for users, edge in ((followers, "FOLLOWED_BY"), (following, "FOLLOWS")):
        for u in users:
            handle = str(u.get("username") or "").strip()
            key = (edge, handle.lower())
            if not handle or key in seen:
                continue
            seen.add(key)
            pivots.append({"type": "username", "value": handle, "edge_type": edge, "auto_expand": False})
    return pivots


def result(status: str, confidence: str, evidence: dict, pivots: list[dict] | None = None) -> dict:
    return {
        "tool": "instagram",
        "origin_source": "instagram_web_api",
        "status": status,
        "confidence": confidence,
        "checked_at": now(),
        "evidence": evidence,
        "pivots": pivots or [],
    }


def env_cap() -> int | None:
    raw = os.getenv("INSTAGRAM_MAX_ACCOUNTS", "").strip()
    if not raw:
        return DEFAULT_MAX_ACCOUNTS
    try:
        n = int(raw)
    except ValueError:
        return DEFAULT_MAX_ACCOUNTS
    return n if n > 0 else None


def lookup(value: str, vault_dir: Path) -> dict:
    username = parse_username(value)
    if not username:
        return result("unknown", "low", {"url": value, "reason": "not_an_instagram_profile"})
    sessionid = (os.getenv("INSTAGRAM_SESSIONID") or "").strip()
    if not sessionid:
        return result("unknown", "low", {
            "url": value, "username": username, "reason": "missing_session",
            "hint": "Set INSTAGRAM_SESSIONID to a logged-in instagram.com sessionid cookie",
        })
    cap = env_cap()
    session = make_session(sessionid)
    prof, code, note = resolve_profile(session, username)
    if not prof:
        return result("unknown", "low", {
            "url": f"https://www.instagram.com/{username}/",
            "username": username,
            "reason": code,
            "error": note,
            "valid_from": now(),
            "valid_to": None,
        })

    profile_url = f"https://www.instagram.com/{prof['username']}/"
    ev: dict = {
        "url": profile_url,
        "source": "instagram_web_api",
        "username": prof["username"],
        "user_id": prof["pk"],
        "full_name": prof.get("full_name"),
        "biography": prof.get("biography"),
        "is_private": bool(prof.get("is_private")),
        "is_verified": bool(prof.get("is_verified")),
        "follower_count": prof.get("follower_count"),
        "following_count": prof.get("following_count"),
        "page_size": PAGE_SIZE,
        "max_accounts": cap,
        "delay_seconds": list(DELAY_RANGE),
        "valid_from": now(),
        "valid_to": None,
    }
    if prof.get("is_private") and prof.get("followed_by_viewer") is False:
        ev["reason"] = "private_profile"
        return result("unknown", "low", ev)

    lists: dict[str, list[dict]] = {}
    info: dict[str, dict] = {}
    auth_block = ""
    for relation in ("followers", "following"):
        if auth_block:
            users, complete, err, stop, pages = [], False, auth_block, "", 0
        else:
            users, complete, err, stop, pages = collect_relationship(
                session, prof["pk"], prof["username"], relation,
                max_accounts=cap, delay=DELAY_RANGE,
            )
            if err in AUTH_CODES:
                auth_block = err
        lists[relation] = users
        info[relation] = {
            "complete": complete, "error": err, "stopped_reason": stop, "pages": pages,
        }

    for relation in ("followers", "following"):
        users = lists[relation]
        if users:
            raw = json.dumps(users, ensure_ascii=False).encode("utf-8")
            digest, vpath = save_vault(vault_dir, raw)
            ev[f"{relation}_sha256"] = digest
            ev[f"{relation}_vault_path"] = vpath
        ev[f"{relation}_fetched"] = len(users)
        ev[f"{relation}_complete"] = info[relation]["complete"]
        ev[f"{relation}_error"] = info[relation]["error"] or None
        ev[f"{relation}_stopped_reason"] = info[relation]["stopped_reason"] or None
        ev[f"{relation}_pages"] = info[relation]["pages"]

    pivots = list_pivots(lists["followers"], lists["following"])
    errors = [e for e in (info["followers"]["error"], info["following"]["error"]) if e]
    if info["followers"]["complete"] or info["following"]["complete"] or pivots:
        status = "found"
        confidence = "high" if info["followers"]["complete"] and info["following"]["complete"] and not errors else "medium"
    else:
        status = "unknown"
        confidence = "low"
        ev["reason"] = errors[0] if errors else "empty_audience"
    return result(status, confidence, ev, pivots)


def emit(obj: dict) -> None:
    print(json.dumps(obj, ensure_ascii=False))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("value")
    ap.add_argument("--vault-dir", default="vault")
    args = ap.parse_args()
    emit(lookup(args.value, Path(args.vault_dir)))


def _self_check() -> None:
    import tempfile
    assert parse_username("https://www.instagram.com/NASA/?hl=en") == "NASA"
    assert parse_username("@nasa") == "nasa"
    assert parse_username("https://www.instagram.com/p/abc/") is None
    assert parse_username("https://github.com/NoNFake") is None

    html = (
        '<html><script>{"xig_user_by_username":{"pk":"123","username":"test","is_private":false,'
        '"full_name":"Test \\u2728","follower_count":42,"following_count":7,"is_verified":true,'
        '"biography":"bio","followed_by_viewer":false}}</script></html>'
    )
    prof = parse_profile_html(html, "test")
    assert prof["pk"] == "123" and prof["follower_count"] == 42 and prof["following_count"] == 7
    assert prof["is_verified"] is True and prof["full_name"] == "Test ✨"

    def fake_api(session, path, params=None, referer=None):
        assert path == "/api/v1/friendships/123/followers/"
        if params.get("max_id") == "c2":
            return {"users": [{"pk": "2", "username": "b"}, {"pk": "3", "username": "c"}], "next_max_id": None}
        return {"users": [{"pk": "1", "username": "a"}, {"pk": "2", "username": "b"}], "next_max_id": "c2"}

    users, complete, err, stop, pages = collect_relationship(
        None, "123", "target", "followers", max_accounts=100, delay=(0, 0),
        api_get=fake_api, sleep=lambda _: None,
    )
    assert [u["username"] for u in users] == ["a", "b", "c"] and complete and not err and pages == 2
    users, complete, err, stop, pages = collect_relationship(
        None, "123", "target", "followers", max_accounts=1, delay=(0, 0),
        api_get=fake_api, sleep=lambda _: None,
    )
    assert [u["username"] for u in users] == ["a"] and not complete and stop == "max_accounts"
    pv = list_pivots([{"username": "a"}, {"username": "b"}], [{"username": "b"}, {"username": "c"}])
    assert [(p["value"], p["edge_type"]) for p in pv] == [
        ("a", "FOLLOWED_BY"), ("b", "FOLLOWED_BY"), ("b", "FOLLOWS"), ("c", "FOLLOWS"),
    ]

    old = os.environ.pop("INSTAGRAM_SESSIONID", None)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            res = lookup("https://www.instagram.com/test/", Path(tmp))
            assert res["status"] == "unknown" and res["evidence"]["reason"] == "missing_session"
    finally:
        if old is not None:
            os.environ["INSTAGRAM_SESSIONID"] = old
    print("instagram ok")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        _self_check()
    else:
        main()
