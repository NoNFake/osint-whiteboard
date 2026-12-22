# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Document metadata extraction via local `exiftool` (PDF/DOCX/XLSX)."""

from __future__ import annotations

import argparse
import hashlib
import json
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
    ap.add_argument("value", help="Path to local document")
    ap.add_argument("--vault-dir", default="vault")
    args = ap.parse_args()

    doc = Path(args.value)
    if not doc.exists():
        print(json.dumps({"tool": "exif_docs", "origin_source": "exiftool", "status": "not_found", "confidence": "medium", "checked_at": now(), "evidence": {"error": "file not found"}, "pivots": []}))
        return
    if not shutil.which("exiftool"):
        print("exiftool not installed", file=sys.stderr)
        print(json.dumps({"tool": "exif_docs", "origin_source": "exiftool", "status": "unknown", "confidence": "low", "checked_at": now(), "evidence": {"error": "exiftool missing"}, "pivots": []}))
        return

    proc = subprocess.run(["exiftool", "-j", str(doc)], capture_output=True, text=True, timeout=20)
    if proc.returncode != 0:
        print(proc.stderr, file=sys.stderr)
        print(json.dumps({"tool": "exif_docs", "origin_source": "exiftool", "status": "unknown", "confidence": "low", "checked_at": now(), "evidence": {"error": proc.stderr.strip()}, "pivots": []}))
        return

    digest, vpath = save_vault(Path(args.vault_dir), proc.stdout.encode("utf-8"))
    meta = (json.loads(proc.stdout) or [{}])[0]
    pivots = []
    for key in ("Author", "Creator", "LastModifiedBy", "Producer"):
        if val := meta.get(key):
            pivots.append({"type": "display_name", "value": str(val), "edge_type": "REGISTERED_WITH", "auto_expand": False})

    print(json.dumps({
        "tool": "exif_docs",
        "origin_source": "exiftool",
        "status": "found" if pivots else "not_found",
        "confidence": "high" if pivots else "medium",
        "checked_at": now(),
        "evidence": {"vault_path": vpath, "sha256": digest, "valid_from": now(), "valid_to": None},
        "pivots": pivots,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
