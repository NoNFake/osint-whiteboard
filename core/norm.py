"""Canonical entity normalization (stdlib only)."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlparse

EMAIL_DOMAIN_MAP = {
    "googlemail.com": "gmail.com",
    "ya.ru": "yandex.ru",
    "yandex.by": "yandex.ru",
    "yandex.kz": "yandex.ru",
    "yandex.ua": "yandex.ru",
    "yandex.com": "yandex.ru",
}
DISCORD_EPOCH_MS = 1420070400000
TRACKING_PARAMS = {"fbclid", "gclid", "yclid", "_ga", "ref_src", "igshid"}


def normalize_email(value: str) -> str:
    local, sep, domain = value.strip().lower().partition("@")
    if not sep or not local or not domain:
        return value.strip().lower()
    domain = EMAIL_DOMAIN_MAP.get(domain, domain)
    local = local.split("+", 1)[0]
    if domain == "gmail.com":
        local = local.replace(".", "")
    return f"{local}@{domain}"


def normalize_phone(value: str) -> str:
    # ponytail: basic digit cleanup; use phonenumbers inside tools/phone_offline for carrier/region
    digits = re.sub(r"[^\d+]", "", value.strip())
    if digits.startswith("00"):
        digits = "+" + digits[2:]
    elif not digits.startswith("+") and len(digits) >= 10:
        digits = "+" + digits
    return digits


def normalize_url(value: str) -> str:
    raw = value.strip()
    if "://" not in raw:
        raw = "https://" + raw
    p = urlparse(raw)
    scheme = (p.scheme or "https").lower()
    host = p.netloc.lower().removeprefix("www.").removeprefix("m.")
    path = p.path.rstrip("/")

    if host in {"t.me", "telegram.me"} and path.strip("/"):
        parts = path.strip("/").split("/")
        handle = parts[1] if parts[0] == "s" and len(parts) > 1 else parts[0]
        return f"tg:{handle.lstrip('@').lower()}"

    if host == "vk.com" and path.strip("/"):
        slug = path.strip("/").split("/")[0]
        if m := re.fullmatch(r"id(\d+)", slug):
            return f"vk:{m.group(1)}"
        return f"vk:{slug.lower()}"

    # Keep path case intact — many platforms have case-sensitive profile paths
    query_pairs = [
        (k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in TRACKING_PARAMS
    ]
    query = f"?{urlencode(query_pairs)}" if query_pairs else ""
    return f"{scheme}://{host}{path}{query}"


def discord_created_at(snowflake: str | int) -> str:
    ms = (int(snowflake) >> 22) + DISCORD_EPOCH_MS
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat().replace("+00:00", "Z")


def normalize(entity_type: str, value: str) -> str:
    t = entity_type.strip().lower()
    v = value.strip()
    if t == "email":
        return normalize_email(v)
    if t == "phone":
        return normalize_phone(v)
    if t in {"url", "profile_url"}:
        return normalize_url(v)
    if t == "domain":
        return v.lower().removeprefix("www.").strip(".")
    if t in {"username", "telegram_username"}:
        return v.lstrip("@").lower()
    if t in {"vk_id", "tg_id", "user_id", "gaia_id", "discord_id"}:
        return re.sub(r"\D", "", v)
    return v.lower()


if __name__ == "__main__":
    assert normalize("email", "J.Doe+shop@googlemail.com") == "jdoe@gmail.com"
    assert normalize("email", "a+b@ya.ru") == "a@yandex.ru"
    assert normalize("url", "https://m.vk.com/id123?w=wall1") == "vk:123"
    assert normalize("url", "https://t.me/s/Durov?after=1") == "tg:durov"
    assert normalize("profile_url", "HTTPS://GitLab.com/NonFake/?utm_source=x&fbclid=123&tab=1") == "https://gitlab.com/NonFake?tab=1"
    assert normalize("phone", "00 380 (50) 123-45-67") == "+380501234567"
    assert discord_created_at("175928847299117063").startswith("2016-04-30T11:18:25")
    print("norm ok")
