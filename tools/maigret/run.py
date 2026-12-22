# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Username lookup wrapper around `uvx maigret` (serial, JSON report to vault)."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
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


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("value")
    ap.add_argument("--vault-dir", default="vault")
    args = ap.parse_args()

    username = args.value.strip().lstrip("@")
    with tempfile.TemporaryDirectory() as tmp:
        cmd = ["uvx", "maigret", username, "--json", "simple", "--folderoutput", tmp, "--timeout", "10", "--top-sites", "100"]
        if proxy := os.getenv("OSINT_PROXY"):
            cmd.extend(["--proxy", proxy])
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=110)
        except Exception as exc:
            print(f"maigret error: {exc}", file=sys.stderr)
            print(json.dumps({
                "tool": "maigret",
                "origin_source": "maigret",
                "status": "unknown",
                "confidence": "low",
                "checked_at": now(),
                "evidence": {"error": str(exc)},
                "pivots": [],
            }))
            return

        if proc.stderr:
            print(proc.stderr[-1000:], file=sys.stderr)

        reports = list(Path(tmp).glob("report_*.json"))
        if not reports:
            print(json.dumps({
                "tool": "maigret",
                "origin_source": "maigret",
                "status": "unknown" if proc.returncode != 0 else "not_found",
                "confidence": "low",
                "checked_at": now(),
                "evidence": {"returncode": proc.returncode},
                "pivots": [],
            }))
            return

        raw = reports[0].read_bytes()
        digest, vpath = save_vault(Path(args.vault_dir), raw)
        data = json.loads(raw.decode("utf-8", errors="replace"))

        pivots = []
        for site, info in data.items():
            st = (info or {}).get("status") or {}
            if st.get("status") == "Claimed" and (url := info.get("url_user")):
                pivots.append({"type": "profile_url", "value": url, "edge_type": "REGISTERED_WITH", "auto_expand": False})

        print(json.dumps({
            "tool": "maigret",
            "origin_source": "maigret",
            "status": "found" if pivots else "not_found",
            "confidence": "medium" if pivots else "medium",
            "checked_at": now(),
            "evidence": {
                "vault_path": vpath,
                "sha256": digest,
                "valid_from": now(),
                "valid_to": None,
                "found_count": len(pivots),
            },
            "pivots": pivots[:50],
        }, ensure_ascii=False))


if __name__ == "__main__":
    main()
