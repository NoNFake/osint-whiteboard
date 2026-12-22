---
name: p2-tools-email-arch
description: Email and archive OSINT plugins (holehe, github_commits, email_headers, wayback) for osint-whiteboard P2.
---

# p2-tools-email-arch

- `tools/holehe/`: runs `uvx holehe <email> --only-used --no-color`, `execution: serial`, parses `[+] <service>` lines.
- `tools/github_commits/`: queries public GitHub events API, extracts non-noreply commit author emails and names.
- `tools/email_headers/`: local `.eml` parser (stdlib `email`), extracts public IPs from `Received`/`X-Originating-IP` plus SPF/DKIM/Auth-Results.
- `tools/wayback/`: queries Wayback CDX API for up to 10 snapshots.
