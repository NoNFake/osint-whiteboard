---
name: p1-tools-network
description: Pure-OSINT network plugins (tg_web, whois_dns with MurmurHash3 favicon hash, urlscan, ghunt_gravatar) in tools/.
---

# p1-tools-network

- `tools/tg_web/`: fetches `t.me/<handle>`, detects `tgme_page_title`/`tgme_page_extra`, saves HTML to `vault/<sha256>.bin`.
- `tools/whois_dns/`: resolves IPv4, fetches `/favicon.ico` and computes Shodan-compatible `mmh3.hash(base64.encodebytes(...))` via PEP 723 `mmh3`, queries public RDAP (`rdap.org`).
- `tools/urlscan/`: public `urlscan.io/api/v1/search` (read-only, no active submission), extracts historical IPs.
- `tools/ghunt_gravatar/`: public Gravatar JSON profile by MD5(email).
- All respect `OSINT_PROXY`, emit tri-state (`found`/`not_found`/`unknown`), log errors to `stderr`, never dump raw bytes to `stdout`.
