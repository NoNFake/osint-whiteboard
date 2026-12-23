"""Deterministic regex IOC extractor (no LLM)."""

from __future__ import annotations

import ipaddress
import re

from core.norm import normalize

PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("email", re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")),
    ("btc", re.compile(r"\b(?:bc1[ac-hj-np-z02-9]{11,71}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})\b")),
    ("eth", re.compile(r"\b0x[a-fA-F0-9]{40}\b")),
    ("trc20", re.compile(r"\bT[1-9A-HJ-NP-Za-km-z]{33}\b")),
    ("ton", re.compile(r"\b(?:EQ|UQ)[A-Za-z0-9_\-]{46}\b")),
    ("ip", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
    ("phone", re.compile(r"(?<!\w)\+?\d[\d\s\-().]{8,18}\d(?!\w)")),
    ("username", re.compile(r"(?<![A-Za-z0-9._%+\-])@[A-Za-z0-9_]{3,32}\b")),
    ("domain", re.compile(r"\b(?:[a-zA-Z0-9-]+\.)+(?:[a-zA-Z]{2,24})\b")),
]


DATE_LIKE_RE = re.compile(r"^(?:19|20)\d{2}[-/.]\d{1,2}[-/.]\d{1,2}(?:[ T]\d{1,2})?$")
DATE_DMY_RE = re.compile(r"^\d{1,2}[-/.]\d{1,2}[-/.](?:19|20)\d{2}(?:[ T]\d{1,2})?$")


def extract_iocs(text: str) -> list[dict[str, str]]:
    seen: set[tuple[str, str]] = set()
    email_domains: set[str] = set()
    out: list[dict[str, str]] = []

    for ioc_type, pattern in PATTERNS:
        for match in pattern.finditer(text):
            raw = match.group(0).strip()
            if ioc_type == "ip":
                try:
                    ipaddress.ip_address(raw)
                except ValueError:
                    continue
            if ioc_type == "domain" and raw.lower() in email_domains:
                continue
            norm = normalize(ioc_type, raw)
            if ioc_type == "phone":
                if DATE_LIKE_RE.match(raw) or DATE_DMY_RE.match(raw) or len(re.sub(r"\D", "", norm)) < 10:
                    continue
                if text[match.end():match.end() + 1] == ":":
                    continue
            if ioc_type == "email":
                email_domains.add(raw.split("@", 1)[1].lower())
            key = (ioc_type, norm)
            if key in seen:
                continue
            seen.add(key)
            out.append({"type": ioc_type, "value": norm, "raw": raw})
    return out


if __name__ == "__main__":
    sample = (
        "Mail J.Doe+1@gmail.com, site example.com, ip 1.2.3.4, bad 999.1.1.1, "
        "tg @durov, tel +380 (50) 123-45-67, eth 0x" + "a" * 40 + " "
        "btc bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4 "
        "trc20 T9yD14Nj9j7xAB4dbGeiX9h8unkKHxuWwb "
        "created 2017-05-07 18:07:35 and 2026-12-23 13:00 and 23.12.2026 14"
    )
    found = {(i["type"], i["value"]) for i in extract_iocs(sample)}
    assert not any(t == "phone" and "2017" in v or "2026" in v for t, v in found)
    assert ("email", "jdoe@gmail.com") in found
    assert ("domain", "example.com") in found
    assert ("domain", "gmail.com") not in found
    assert ("ip", "1.2.3.4") in found
    assert ("ip", "999.1.1.1") not in found
    assert ("username", "durov") in found
    assert ("phone", "+380501234567") in found
    assert ("eth", "0x" + "a" * 40) in found
    assert ("btc", "bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4") in found
    assert ("trc20", "t9yd14nj9j7xab4dbgeix9h8unkkhxuwwb") in found
    print("ioc ok")
