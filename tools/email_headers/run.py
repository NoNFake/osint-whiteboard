# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Local .eml header parser (Received IPs, DKIM, SPF, X-Originating-IP, From/Reply-To)."""

from __future__ import annotations

import argparse
import email
import hashlib
import ipaddress
import json
import re
import sys
from datetime import datetime, timezone
from email import policy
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
    ap.add_argument("value", help="Path to local .eml file")
    ap.add_argument("--vault-dir", default="vault")
    args = ap.parse_args()

    eml_path = Path(args.value)
    if not eml_path.exists():
        print(f"eml not found: {eml_path}", file=sys.stderr)
        print(json.dumps({
            "tool": "email_headers",
            "origin_source": "local_eml",
            "status": "not_found",
            "confidence": "medium",
            "checked_at": now(),
            "evidence": {"error": "file not found"},
            "pivots": [],
        }))
        return

    raw = eml_path.read_bytes()
    msg = email.message_from_bytes(raw, policy=policy.default)
    received = msg.get_all("Received", [])
    x_orig = msg.get("X-Originating-IP", "")
    ips: set[str] = set()
    for line in [*received, x_orig]:
        for m in re.findall(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", line):
            try:
                ip = ipaddress.ip_address(m)
                if not ip.is_private and not ip.is_loopback:
                    ips.add(str(ip))
            except ValueError:
                pass

    report = {
        "from": msg.get("From"),
        "reply_to": msg.get("Reply-To"),
        "date": msg.get("Date"),
        "spf": msg.get("Received-SPF"),
        "auth_results": msg.get("Authentication-Results"),
        "dkim": msg.get("DKIM-Signature"),
        "x_originating_ip": x_orig,
        "public_ips": sorted(ips),
    }
    digest, vpath = save_vault(Path(args.vault_dir), json.dumps(report, indent=2, ensure_ascii=False).encode("utf-8"))
    pivots = [{"type": "ip", "value": ip, "edge_type": "MENTIONED_IN", "auto_expand": False} for ip in sorted(ips)]

    print(json.dumps({
        "tool": "email_headers",
        "origin_source": "local_eml",
        "status": "found" if pivots or report["from"] else "not_found",
        "confidence": "high" if pivots else "medium",
        "checked_at": now(),
        "evidence": {"vault_path": vpath, "sha256": digest, "valid_from": now(), "valid_to": None},
        "pivots": pivots,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
