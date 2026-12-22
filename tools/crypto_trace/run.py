# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Public crypto explorer lookup (BTC via blockstream, ETH/TRC20/TON explorer links)."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request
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

    addr = args.value.strip()
    low = addr.lower()
    if low.startswith(("bc1", "1", "3")):
        url = f"https://blockstream.info/api/address/{addr}"
        proxy = os.getenv("OSINT_PROXY")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": proxy, "https": proxy})) if proxy else urllib.request.build_opener()
        try:
            with opener.open(urllib.request.Request(url, headers={"User-Agent": "osint-whiteboard/0.1"}), timeout=15) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as exc:
            status = "not_found" if exc.code == 400 or exc.code == 404 else "unknown"
            print(json.dumps({"tool": "crypto_trace", "origin_source": "blockstream", "status": status, "confidence": "low", "checked_at": now(), "evidence": {"url": url, "http_status": exc.code}, "pivots": []}))
            return
        except Exception as exc:
            print(f"crypto_trace error: {exc}", file=sys.stderr)
            print(json.dumps({"tool": "crypto_trace", "origin_source": "blockstream", "status": "unknown", "confidence": "low", "checked_at": now(), "evidence": {"url": url, "error": str(exc)}, "pivots": []}))
            return

        digest, vpath = save_vault(Path(args.vault_dir), raw)
        stats = json.loads(raw.decode("utf-8", errors="replace")).get("chain_stats") or {}
        bal_sats = stats.get("funded_txo_sum", 0) - stats.get("spent_txo_sum", 0)
        tx_count = stats.get("tx_count", 0)
        print(json.dumps({
            "tool": "crypto_trace",
            "origin_source": "blockstream",
            "status": "found" if tx_count > 0 else "not_found",
            "confidence": "high" if tx_count > 0 else "medium",
            "checked_at": now(),
            "evidence": {"url": f"https://blockstream.info/address/{addr}", "vault_path": vpath, "sha256": digest, "balance_sats": bal_sats, "tx_count": tx_count, "valid_from": now(), "valid_to": None},
            "pivots": [{"type": "url", "value": f"https://blockstream.info/address/{addr}", "edge_type": "TRANSFERRED_TO", "auto_expand": False}],
        }, ensure_ascii=False))
        return

    explorer = (
        f"https://etherscan.io/address/{addr}" if low.startswith("0x")
        else f"https://tonviewer.com/{addr}" if addr.startswith(("EQ", "UQ"))
        else f"https://tronscan.org/#/address/{addr}"
    )
    print(json.dumps({
        "tool": "crypto_trace",
        "origin_source": "crypto_explorer_links",
        "status": "found",
        "confidence": "low",
        "checked_at": now(),
        "evidence": {"url": explorer, "valid_from": now(), "valid_to": None},
        "pivots": [{"type": "url", "value": explorer, "edge_type": "MENTIONED_IN", "auto_expand": False}],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
