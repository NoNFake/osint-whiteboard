# /// script
# requires-python = ">=3.11"
# dependencies = ["phonenumbers>=8.13"]
# ///
"""Offline phone lookup via phonenumbers (E.164, carrier, region, timezone, line type)."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import phonenumbers
from phonenumbers import carrier, geocoder, timezone as tz

NUMBER_TYPES = {
    0: "fixed_line",
    1: "mobile",
    2: "fixed_line_or_mobile",
    3: "toll_free",
    4: "premium_rate",
    5: "shared_cost",
    6: "voip",
    7: "personal_number",
    8: "pager",
    9: "uan",
    10: "voicemail",
}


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

    raw = args.value.strip()
    try:
        parsed = phonenumbers.parse(raw if raw.startswith("+") else f"+{raw}", None)
    except phonenumbers.NumberParseException as exc:
        print(f"phone parse error: {exc}", file=sys.stderr)
        print(json.dumps({
            "tool": "phone_offline",
            "origin_source": "libphonenumber_offline",
            "status": "not_found",
            "confidence": "medium",
            "checked_at": now(),
            "evidence": {"error": str(exc)},
            "pivots": [],
        }))
        return

    valid = phonenumbers.is_valid_number(parsed)
    e164 = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
    op = carrier.name_for_number(parsed, "en") or ""
    region = geocoder.description_for_number(parsed, "en") or ""
    zones = list(tz.time_zones_for_number(parsed))
    line_type = NUMBER_TYPES.get(phonenumbers.number_type(parsed), "unknown")

    report = {
        "e164": e164,
        "valid": valid,
        "country_code": parsed.country_code,
        "carrier": op,
        "region": region,
        "timezones": zones,
        "line_type": line_type,
    }
    digest, vpath = save_vault(Path(args.vault_dir), json.dumps(report, indent=2, ensure_ascii=False).encode("utf-8"))

    pivots = []
    if op:
        pivots.append({"type": "carrier", "value": op, "edge_type": "REGISTERED_WITH", "auto_expand": False})
    if region:
        pivots.append({"type": "region", "value": region, "edge_type": "MENTIONED_IN", "auto_expand": False})

    print(json.dumps({
        "tool": "phone_offline",
        "origin_source": "libphonenumber_offline",
        "status": "found" if valid else "not_found",
        "confidence": "high" if valid else "low",
        "checked_at": now(),
        "evidence": {
            "vault_path": vpath,
            "sha256": digest,
            "valid_from": now(),
            "valid_to": None,
            "line_type": line_type,
            "timezones": zones,
        },
        "pivots": pivots,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
