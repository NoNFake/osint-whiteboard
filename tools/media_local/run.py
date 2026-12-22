# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Local media triage: SHA-256, size, optional exiftool EXIF/GPS (never uploads)."""

from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import shutil
import subprocess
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
    ap.add_argument("value", help="Path to local image/video")
    ap.add_argument("--vault-dir", default="vault")
    args = ap.parse_args()

    media = Path(args.value)
    if not media.exists():
        print(json.dumps({"tool": "media_local", "origin_source": "local_media", "status": "not_found", "confidence": "medium", "checked_at": now(), "evidence": {"error": "file not found"}, "pivots": []}))
        return

    raw = media.read_bytes()
    file_sha256 = hashlib.sha256(raw).hexdigest()
    report: dict = {
        "file": str(media),
        "size": len(raw),
        "mime": mimetypes.guess_type(str(media))[0],
        "sha256": file_sha256,
        "exif": None,
    }
    pivots = [{"type": "sha256", "value": file_sha256, "edge_type": "MENTIONED_IN", "auto_expand": False}]

    if shutil.which("exiftool"):
        proc = subprocess.run(["exiftool", "-j", "-n", str(media)], capture_output=True, text=True, timeout=20)
        if proc.returncode == 0:
            meta = (json.loads(proc.stdout) or [{}])[0]
            report["exif"] = {k: meta[k] for k in ("GPSLatitude", "GPSLongitude", "CreateDate", "Make", "Model") if k in meta}
            if "GPSLatitude" in meta and "GPSLongitude" in meta:
                pivots.append({"type": "geo", "value": f"{meta['GPSLatitude']},{meta['GPSLongitude']}", "edge_type": "MENTIONED_IN", "auto_expand": False})

    digest, vpath = save_vault(Path(args.vault_dir), json.dumps(report, indent=2).encode("utf-8"))
    print(json.dumps({
        "tool": "media_local",
        "origin_source": "local_media",
        "status": "found",
        "confidence": "high",
        "checked_at": now(),
        "evidence": {"vault_path": vpath, "sha256": digest, "valid_from": now(), "valid_to": None},
        "pivots": pivots,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
