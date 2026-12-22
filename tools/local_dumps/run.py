# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Fast offline search over local dumps via `rg` (ripgrep). Set OSINT_DUMPS_DIR."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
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

    dumps_dir = Path(os.getenv("OSINT_DUMPS_DIR", "dumps"))
    if not dumps_dir.exists():
        print(json.dumps({"tool": "local_dumps", "origin_source": "local_dumps", "status": "unknown", "confidence": "low", "checked_at": now(), "evidence": {"error": f"OSINT_DUMPS_DIR missing: {dumps_dir}"}, "pivots": []}))
        return
    if not shutil.which("rg"):
        print("ripgrep (rg) not installed", file=sys.stderr)
        print(json.dumps({"tool": "local_dumps", "origin_source": "local_dumps", "status": "unknown", "confidence": "low", "checked_at": now(), "evidence": {"error": "rg missing"}, "pivots": []}))
        return

    proc = subprocess.run(["rg", "-F", "-n", "-m", "5", "--max-filesize", "2G", args.value, str(dumps_dir)], capture_output=True, text=True, timeout=20)
    lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    digest, vpath = save_vault(Path(args.vault_dir), proc.stdout.encode("utf-8", errors="replace"))
    pivots = [{"type": "dump_hit", "value": ln.split(":", 1)[0], "edge_type": "MENTIONED_IN", "auto_expand": False} for ln in lines[:20]]

    print(json.dumps({
        "tool": "local_dumps",
        "origin_source": "local_dumps",
        "status": "found" if pivots else "not_found",
        "confidence": "medium" if pivots else "medium",
        "checked_at": now(),
        "evidence": {"vault_path": vpath, "sha256": digest, "hits": len(lines), "valid_from": now(), "valid_to": None},
        "pivots": pivots,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
