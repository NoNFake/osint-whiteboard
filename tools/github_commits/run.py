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
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
try:
    from core.norm import generate_name_variants
except Exception:
    def generate_name_variants(name: str, limit: int = 10) -> list[str]:
        return [name.strip()] if name.strip() else []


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

    raw_val = args.value.strip()
    proxy = os.getenv("OSINT_PROXY")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy})) if proxy else urllib.request.build_opener()
    headers = {"User-Agent": "osint-whiteboard/0.1", "Accept": "application/vnd.github+json"}

    # Display name mode: search GitHub commits by author:"<variant>" (Latin variants)
    if " " in raw_val:
        latin_variants = [v for v in generate_name_variants(raw_val) if v.isascii()][:3]
        if not latin_variants:
            latin_variants = [raw_val]
        seen: set[tuple[str, str]] = set()
        pivots = []
        raw_blobs: list[bytes] = []
        for var in latin_variants:
            q = urllib.parse.quote(f'author:"{var}"')
            url = f"https://api.github.com/search/commits?q={q}&per_page=20"
            try:
                with opener.open(urllib.request.Request(url, headers=headers), timeout=15) as resp:
                    raw = resp.read()
            except urllib.error.HTTPError as exc:
                if exc.code in {403, 429} or exc.code >= 500:
                    print(json.dumps({
                        "tool": "github_commits",
                        "origin_source": "github_commit_search",
                        "status": "unknown",
                        "confidence": "low",
                        "checked_at": now(),
                        "evidence": {"url": url, "http_status": exc.code},
                        "pivots": pivots[:40],
                    }, ensure_ascii=False))
                    return
                continue
            except Exception as exc:
                print(f"github_commits search error: {exc}", file=sys.stderr)
                continue

            raw_blobs.append(raw)
            data = json.loads(raw.decode("utf-8", errors="replace"))
            for item in data.get("items") or []:
                c_author = (item.get("commit") or {}).get("author") or {}
                gh_author = item.get("author") or {}
                email = (c_author.get("email") or "").strip().lower()
                name = (c_author.get("name") or "").strip()
                login = (gh_author.get("login") or "").strip()
                if email and "noreply.github.com" not in email and ("email", email) not in seen:
                    seen.add(("email", email))
                    pivots.append({"type": "email", "value": email, "edge_type": "REGISTERED_WITH", "auto_expand": False})
                if login and ("username", login.lower()) not in seen:
                    seen.add(("username", login.lower()))
                    pivots.append({"type": "username", "value": login, "edge_type": "REGISTERED_WITH", "auto_expand": False})
                if name and ("display_name", name.lower()) not in seen:
                    seen.add(("display_name", name.lower()))
                    pivots.append({"type": "display_name", "value": name, "edge_type": "REGISTERED_WITH", "auto_expand": False})

        digest, vpath = save_vault(Path(args.vault_dir), b"\n".join(raw_blobs) or b"{}")
        print(json.dumps({
            "tool": "github_commits",
            "origin_source": "github_commit_search",
            "status": "found" if pivots else "not_found",
            "confidence": "high" if any(p["type"] == "email" for p in pivots) else "medium",
            "checked_at": now(),
            "evidence": {"queries": latin_variants, "vault_path": vpath, "sha256": digest, "valid_from": now(), "valid_to": None},
            "pivots": pivots[:40],
        }, ensure_ascii=False))
        return

    user = raw_val.lstrip("@")
    url = f"https://api.github.com/users/{user}/events/public"
    req = urllib.request.Request(url, headers=headers)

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
