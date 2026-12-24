"""Async username scanner using curl_cffi TLS impersonation + WhatsMyName + JSON/GraphQL checks."""

from __future__ import annotations

import asyncio
import hashlib
import itertools
import json
import os
import time
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from curl_cffi.requests import AsyncSession

from core.db import Database

# --- Config block ---
HTTP_IMPERSONATE = "chrome"
SCAN_CONCURRENCY = 40
REQUEST_TIMEOUT_SEC = 10
GRID_COLS = 64
CELL_SIZE_PX = 4
CELL_GAP_PX = 2
CATEGORIES = ("social", "creator", "dev", "gaming", "commerce", "long_tail")
WMN_URL = "https://raw.githubusercontent.com/WebBreacher/WhatsMyName/main/wmn-data.json"

CAT_MAP = {
    "social": "social",
    "messaging": "social",
    "dating": "social",
    "forum": "social",
    "blog": "creator",
    "video": "creator",
    "music": "creator",
    "photo": "creator",
    "art": "creator",
    "design": "creator",
    "coding": "dev",
    "tech": "dev",
    "security": "dev",
    "dev": "dev",
    "gaming": "gaming",
    "shopping": "commerce",
    "business": "commerce",
    "finance": "commerce",
    "crypto": "commerce",
    "links": "commerce",
}
ANTIBOT_MARKERS = (
    "<title>just a moment...</title>",
    "attention required! | cloudflare",
    "cf-challenge-running",
    "verify you are human",
    "checking your browser before accessing",
)


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def map_category(raw: str) -> str:
    low = (raw or "").strip().lower()
    for key, target in CAT_MAP.items():
        if key in low:
            return target
    return "long_tail"


_proxy_cache: tuple[str, itertools.cycle[str] | None] = ("", None)


def _proxy_kw() -> dict[str, Any]:
    global _proxy_cache
    raw_pool = os.getenv("PROXY_POOL", "")
    if raw_pool != _proxy_cache[0]:
        pool = [p.strip() for p in raw_pool.split(",") if p.strip()]
        _proxy_cache = (raw_pool, itertools.cycle(pool) if pool else None)
    proxy = next(_proxy_cache[1]) if _proxy_cache[1] else os.getenv("OSINT_PROXY", "").strip()
    return {"proxy": proxy} if proxy else {}


async def load_wmn_sites(vault_dir: Path) -> list[dict[str, Any]]:
    vault_dir.mkdir(parents=True, exist_ok=True)
    cache_path = vault_dir / "wmn-data.json"
    if cache_path.exists():
        data = json.loads(cache_path.read_text(encoding="utf-8"))
        return list(data.get("sites") or [])
    async with AsyncSession(impersonate=HTTP_IMPERSONATE, **_proxy_kw()) as session:
        resp = await session.get(WMN_URL, timeout=15)
        if resp.status_code == 200:
            cache_path.write_bytes(resp.content)
            data = resp.json()
            return list(data.get("sites") or [])
    return []


def _structured_defs(username: str) -> list[dict[str, Any]]:
    return [
        {"name": "GitHub", "cat": "dev", "kind": "github", "url": f"https://github.com/{username}"},
        {"name": "Chess.com", "cat": "gaming", "kind": "chess", "url": f"https://www.chess.com/member/{username}"},
        {"name": "Hugging Face", "cat": "dev", "kind": "huggingface", "url": f"https://huggingface.co/{username}"},
        {"name": "Roblox", "cat": "gaming", "kind": "roblox", "url": f"https://www.roblox.com/users/profile?username={username}"},
        {"name": "LeetCode", "cat": "dev", "kind": "leetcode", "url": f"https://leetcode.com/u/{username}/"},
    ]


async def _check_structured(session: AsyncSession, site: dict[str, Any], u: str) -> tuple[str, str, list[dict[str, Any]]]:
    kind = site["kind"]
    pivots: list[dict[str, Any]] = []
    try:
        if kind == "github":
            r = await session.get(f"https://api.github.com/users/{u}", timeout=REQUEST_TIMEOUT_SEC, headers={"Accept": "application/vnd.github+json"})
            if r.status_code == 404:
                return "not_found", site["url"], []
            if r.status_code != 200:
                return "unknown", site["url"], []
            d = r.json()
            if d.get("name"):
                pivots.append({"type": "display_name", "value": d["name"], "edge_type": "REGISTERED_WITH"})
            if d.get("location"):
                pivots.append({"type": "location", "value": d["location"], "edge_type": "MENTIONED_IN"})
            if d.get("company"):
                pivots.append({"type": "company", "value": d["company"].lstrip("@"), "edge_type": "MEMBER_OF"})
            if d.get("blog"):
                b = d["blog"] if "://" in d["blog"] else f"https://{d['blog']}"
                pivots.append({"type": "url", "value": b, "edge_type": "REGISTERED_WITH"})
            if d.get("twitter_username"):
                pivots.append({"type": "profile_url", "value": f"https://x.com/{d['twitter_username']}", "edge_type": "REGISTERED_WITH"})
            return "found", d.get("html_url") or site["url"], pivots

        if kind == "chess":
            r = await session.get(f"https://api.chess.com/pub/player/{u.lower()}", timeout=REQUEST_TIMEOUT_SEC)
            if r.status_code == 404:
                return "not_found", site["url"], []
            if r.status_code != 200:
                return "unknown", site["url"], []
            d = r.json()
            if d.get("name"):
                pivots.append({"type": "display_name", "value": d["name"], "edge_type": "REGISTERED_WITH"})
            if d.get("location"):
                pivots.append({"type": "location", "value": d["location"], "edge_type": "MENTIONED_IN"})
            if d.get("country"):
                pivots.append({"type": "location", "value": d["country"].rsplit("/", 1)[-1], "edge_type": "MENTIONED_IN"})
            return "found", d.get("url") or site["url"], pivots

        if kind == "huggingface":
            r = await session.get(f"https://huggingface.co/api/users/{u}/overview", timeout=REQUEST_TIMEOUT_SEC)
            if r.status_code == 404:
                return "not_found", site["url"], []
            if r.status_code != 200:
                return "unknown", site["url"], []
            d = r.json()
            if d.get("fullname"):
                pivots.append({"type": "display_name", "value": d["fullname"], "edge_type": "REGISTERED_WITH"})
            if d.get("details"):
                pivots.append({"type": "note", "value": str(d["details"])[:240], "edge_type": "MENTIONED_IN"})
            return "found", f"https://huggingface.co/{d.get('user', u)}", pivots

        if kind == "roblox":
            r = await session.post(
                "https://users.roblox.com/v1/usernames/users",
                json={"usernames": [u], "excludeBannedUsers": False},
                timeout=REQUEST_TIMEOUT_SEC,
            )
            if r.status_code != 200:
                return "unknown", site["url"], []
            rows = (r.json().get("data") or [])
            if not rows:
                return "not_found", site["url"], []
            row = rows[0]
            if row.get("displayName"):
                pivots.append({"type": "display_name", "value": row["displayName"], "edge_type": "REGISTERED_WITH"})
            return "found", f"https://www.roblox.com/users/{row['id']}/profile", pivots

        if kind == "leetcode":
            q = (
                "query($u: String!) { matchedUser(username: $u) { "
                "username githubUrl twitterUrl linkedinUrl "
                "profile { realName countryName company websites } } }"
            )
            r = await session.post(
                "https://leetcode.com/graphql",
                json={"query": q, "variables": {"u": u}},
                timeout=REQUEST_TIMEOUT_SEC,
            )
            if r.status_code != 200:
                return "unknown", site["url"], []
            mu = (r.json().get("data") or {}).get("matchedUser")
            if not mu:
                return "not_found", site["url"], []
            prof = mu.get("profile") or {}
            if prof.get("realName"):
                pivots.append({"type": "display_name", "value": prof["realName"], "edge_type": "REGISTERED_WITH"})
            if prof.get("countryName"):
                pivots.append({"type": "location", "value": prof["countryName"], "edge_type": "MENTIONED_IN"})
            if prof.get("company"):
                pivots.append({"type": "company", "value": prof["company"], "edge_type": "MEMBER_OF"})
            for k in ("githubUrl", "twitterUrl", "linkedinUrl"):
                if mu.get(k):
                    pivots.append({"type": "profile_url", "value": mu[k], "edge_type": "REGISTERED_WITH"})
            for w in prof.get("websites") or []:
                if w:
                    pivots.append({"type": "url", "value": w if "://" in w else f"https://{w}", "edge_type": "REGISTERED_WITH"})
            return "found", site["url"], pivots
    except Exception:
        return "unknown", site["url"], []
    return "unknown", site["url"], []


async def _check_wmn(session: AsyncSession, site: dict[str, Any], u: str) -> tuple[str, str, list[dict[str, Any]]]:
    url_tpl = site.get("uri_check") or ""
    if "{account}" not in url_tpl:
        return "unknown", url_tpl, []
    check_url = url_tpl.replace("{account}", u)
    pretty_url = (site.get("uri_pretty") or url_tpl).replace("{account}", u)
    headers = dict(site.get("headers") or {})
    try:
        r = await session.get(check_url, timeout=REQUEST_TIMEOUT_SEC, headers=headers, allow_redirects=True)
    except Exception:
        return "unknown", pretty_url, []

    if r.status_code in {403, 429} or r.status_code >= 500:
        return "unknown", pretty_url, []
    body = r.text or ""
    low = body.lower()
    if any(m in low for m in ANTIBOT_MARKERS):
        return "unknown", pretty_url, []

    e_code = site.get("e_code")
    e_str = site.get("e_string") or ""
    m_code = site.get("m_code")
    m_str = site.get("m_string") or ""

    if e_code is not None and r.status_code == e_code and (not e_str or e_str in body):
        # Guard against soft-404 when m_string also appears in the response
        if m_str and m_str in body:
            return "not_found", pretty_url, []
        return "found", pretty_url, []
    if m_code is not None and r.status_code == m_code and (not m_str or m_str in body):
        return "not_found", pretty_url, []
    if r.status_code == 404:
        return "not_found", pretty_url, []
    return "unknown", pretty_url, []


async def stream_username_scan(
    db: Database,
    case_id: int,
    node_id: int,
    username: str,
    vault_dir: Path,
    *,
    structured_only: bool = False,
) -> AsyncIterator[dict[str, Any]]:
    handle = username.strip().lstrip("@")
    t0 = time.monotonic()

    # Build deterministic ordered list: structured API checks first, then WMN sites (deduped by name)
    sites: list[dict[str, Any]] = _structured_defs(handle)
    seen_names = {s["name"].lower() for s in sites}
    if not structured_only:
        for w in await load_wmn_sites(vault_dir):
            name = str(w.get("name") or "").strip()
            if not name or name.lower() in seen_names:
                continue
            seen_names.add(name.lower())
            sites.append({**w, "name": name, "cat": map_category(w.get("cat", "")), "kind": "wmn"})

    cat_counts = {c: 0 for c in CATEGORIES}
    for idx, s in enumerate(sites):
        s["idx"] = idx
        cat_counts[s["cat"]] = cat_counts.get(s["cat"], 0) + 1

    job_id = await db.create_job(case_id, "username_scan", handle.lower(), node_id=node_id)
    yield {"event": "init", "data": {"job_id": job_id, "total": len(sites), "cats": cat_counts}}

    sem = asyncio.Semaphore(SCAN_CONCURRENCY)
    q: asyncio.Queue[tuple[int, dict[str, Any], str, str, list[dict[str, Any]]]] = asyncio.Queue()
    found_summary: list[dict[str, Any]] = []

    async with AsyncSession(impersonate=HTTP_IMPERSONATE, **_proxy_kw()) as session:
        async def worker(s: dict[str, Any]) -> None:
            async with sem:
                if s["kind"] == "wmn":
                    st, url, pivs = await _check_wmn(session, s, handle)
                else:
                    st, url, pivs = await _check_structured(session, s, handle)
                await q.put((s["idx"], s, st, url, pivs))

        tasks = [asyncio.create_task(worker(s)) for s in sites]
        found_count = 0
        try:
            for _ in range(len(sites)):
                idx, s, st, url, pivs = await q.get()
                if st == "found":
                    found_count += 1
                    found_summary.append({"site": s["name"], "cat": s["cat"], "url": url, "pivots": pivs})
                    p_node_id, _ = await db.upsert_node(
                        case_id, "profile_url", url, confidence="high" if s["kind"] != "wmn" else "medium",
                        origin_source=f"username_scan:{s['name']}", evidence_url=url, created_by_job_id=job_id,
                    )
                    await db.add_edge(case_id, node_id, p_node_id, "REGISTERED_WITH", origin_source="username_scan", created_by_job_id=job_id)
                    for pv in pivs:
                        pnid, _ = await db.upsert_node(
                            case_id, pv["type"], pv["value"], confidence="high",
                            origin_source=f"username_scan:{s['name']}", evidence_url=url, created_by_job_id=job_id,
                        )
                        await db.add_edge(case_id, p_node_id, pnid, pv.get("edge_type", "MENTIONED_IN"), origin_source="username_scan", created_by_job_id=job_id)
                yield {
                    "event": "tick",
                    "data": {"idx": idx, "cat": s["cat"], "site": s["name"], "status": st, "url": url},
                }
        finally:
            for t in tasks:
                if not t.done():
                    t.cancel()

    elapsed = int(round(time.monotonic() - t0))
    raw = json.dumps({"username": handle, "found": found_summary, "total": len(sites), "elapsed_sec": elapsed}, ensure_ascii=False, indent=2).encode("utf-8")
    vault_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(raw).hexdigest()
    (vault_dir / f"{digest}.bin").write_bytes(raw)
    await db.finish_job(
        job_id,
        "done",
        result_status="found" if found_count else "not_found",
        origin_source="username_scan_curl_cffi",
        result_json={
            "tool": "username_scan",
            "status": "found" if found_count else "not_found",
            "evidence": {"sha256": digest, "vault_path": str(vault_dir / f"{digest}.bin")},
            "pivots": [{"type": "profile_url", "value": f["url"], "edge_type": "REGISTERED_WITH"} for f in found_summary[:50]],
        },
    )
    yield {"event": "done", "data": {"checked": len(sites), "found": found_count, "elapsed_sec": elapsed}}
