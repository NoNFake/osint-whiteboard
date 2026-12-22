# /// script
# requires-python = ">=3.11"
# dependencies = ["mmh3>=4.1.0"]
# ///
"""DNS/IP, ASN/RDAP hint, and MurmurHash3 favicon hash (stdlib + mmh3)."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import socket
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import mmh3


def now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def make_opener() -> urllib.request.OpenerDirector:
    proxy = os.getenv("OSINT_PROXY")
    return urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy})) if proxy else urllib.request.build_opener()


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

    domain = args.value.strip().lower().removeprefix("www.")
    opener = make_opener()
    pivots: list[dict] = []
    report: dict = {"domain": domain, "ips": [], "favicon_mmh3": None, "rdap_name": None}

    try:
        ips = sorted({info[4][0] for info in socket.getaddrinfo(domain, None, socket.AF_INET)})
        report["ips"] = ips
        for ip in ips[:10]:
            pivots.append({"type": "ip", "value": ip, "edge_type": "RESOLVES_TO", "auto_expand": False})
    except socket.gaierror as exc:
        print(f"dns miss: {exc}", file=sys.stderr)

    # Shodan-compatible MurmurHash3 favicon hash
    try:
        req = urllib.request.Request(f"https://{domain}/favicon.ico", headers={"User-Agent": "Mozilla/5.0"})
        with opener.open(req, timeout=8) as resp:
            if resp.status == 200:
                b64 = base64.encodebytes(resp.read())
                fav_hash = mmh3.hash(b64)
                report["favicon_mmh3"] = fav_hash
                pivots.append({"type": "favicon_hash", "value": str(fav_hash), "edge_type": "RESOLVES_TO", "auto_expand": False})
    except Exception as exc:
        print(f"favicon skip: {exc}", file=sys.stderr)

    # Public RDAP lookup (best-effort WHOIS replacement)
    try:
        req = urllib.request.Request(f"https://rdap.org/domain/{domain}", headers={"User-Agent": "osint-whiteboard/0.1"})
        with opener.open(req, timeout=8) as resp:
            rdap = json.loads(resp.read().decode("utf-8", errors="replace"))
            report["rdap_name"] = rdap.get("ldhName")
            report["rdap_status"] = rdap.get("status")
            for ns in rdap.get("nameservers", [])[:5]:
                if name := ns.get("ldhName"):
                    pivots.append({"type": "domain", "value": name.lower(), "edge_type": "RESOLVES_TO", "auto_expand": False})
    except Exception as exc:
        print(f"rdap skip: {exc}", file=sys.stderr)

    digest, vpath = save_vault(Path(args.vault_dir), json.dumps(report, indent=2).encode("utf-8"))
    status = "found" if pivots or report["rdap_name"] else "not_found"
    print(json.dumps({
        "tool": "whois_dns",
        "origin_source": "dns_rdap_favicon",
        "status": status,
        "confidence": "high" if report["ips"] else "medium",
        "checked_at": now(),
        "evidence": {
            "url": f"https://{domain}",
            "vault_path": vpath,
            "sha256": digest,
            "valid_from": now(),
            "valid_to": None,
        },
        "pivots": pivots,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
