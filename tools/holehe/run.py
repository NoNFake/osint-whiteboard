# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Quiet email registration checks via `uvx holehe`."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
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

    email = args.value.strip().lower()
    try:
        proc = subprocess.run(
            ["uvx", "holehe", email, "--only-used", "--no-color"],
            capture_output=True,
            text=True,
            timeout=85,
        )
    except Exception as exc:
        print(f"holehe error: {exc}", file=sys.stderr)
        print(json.dumps({
            "tool": "holehe",
            "origin_source": "holehe",
            "status": "unknown",
            "confidence": "low",
            "checked_at": now(),
            "evidence": {"error": str(exc)},
            "pivots": [],
        }))
        return

    raw = (proc.stdout + "\n" + proc.stderr).encode("utf-8", errors="replace")
    digest, vpath = save_vault(Path(args.vault_dir), raw)
    services = [m.group(1).strip() for m in re.finditer(r"^\[\+\]\s+([^\s]+)", proc.stdout, re.M)]
    pivots = [{"type": "service", "value": s, "edge_type": "REGISTERED_WITH", "auto_expand": False} for s in services[:50]]

    print(json.dumps({
        "tool": "holehe",
        "origin_source": "holehe",
        "status": "found" if pivots else ("unknown" if proc.returncode != 0 else "not_found"),
        "confidence": "medium" if pivots else "low",
        "checked_at": now(),
        "evidence": {"vault_path": vpath, "sha256": digest, "valid_from": now(), "valid_to": None},
        "pivots": pivots,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
