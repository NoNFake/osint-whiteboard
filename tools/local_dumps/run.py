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

    dumps_dir = Path(os.getenv("OSINT_DUMPS_DIR", "dumps"))
    if not dumps_dir.exists():
        print(json.dumps({"tool": "local_dumps", "origin_source": "local_dumps", "status": "unknown", "confidence": "low", "checked_at": now(), "evidence": {"error": f"OSINT_DUMPS_DIR missing: {dumps_dir}"}, "pivots": []}))
        return
    if not shutil.which("rg"):
        print("ripgrep (rg) not installed", file=sys.stderr)
        print(json.dumps({"tool": "local_dumps", "origin_source": "local_dumps", "status": "unknown", "confidence": "low", "checked_at": now(), "evidence": {"error": "rg missing"}, "pivots": []}))
        return

    queries = generate_name_variants(args.value) if " " in args.value.strip() else [args.value.strip()]
    cmd = ["rg", "-i", "-F", "-n", "-m", "5", "--max-filesize", "2G"]
    for q in queries:
        cmd.extend(["-e", q])
    cmd.append(str(dumps_dir))
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    lines = list(dict.fromkeys(ln for ln in proc.stdout.splitlines() if ln.strip()))
    digest, vpath = save_vault(Path(args.vault_dir), "\n".join(lines).encode("utf-8", errors="replace"))
    pivots = [{"type": "dump_hit", "value": ln.split(":", 1)[0], "edge_type": "MENTIONED_IN", "auto_expand": False} for ln in lines[:20]]

    print(json.dumps({
        "tool": "local_dumps",
        "origin_source": "local_dumps",
        "status": "found" if pivots else "not_found",
        "confidence": "medium",
        "checked_at": now(),
        "evidence": {"vault_path": vpath, "sha256": digest, "hits": len(lines), "queries": queries, "valid_from": now(), "valid_to": None},
        "pivots": pivots,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
