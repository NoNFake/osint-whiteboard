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


_CYR_TO_LAT = {
    "а": "a", "б": "b", "в": "v", "г": "h", "ґ": "g", "д": "d", "е": "e", "є": "ye",
    "ж": "zh", "з": "z", "и": "y", "і": "i", "ї": "yi", "й": "i", "к": "k", "л": "l",
    "м": "m", "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "shch", "ь": "", "ю": "yu",
    "я": "ya", "ё": "yo", "ы": "y", "э": "e", "ъ": "",
}
_LAT_TO_UA = [
    ("shch", "щ"), ("zh", "ж"), ("kh", "х"), ("ts", "ц"), ("ch", "ч"), ("sh", "ш"),
    ("yu", "ю"), ("ya", "я"), ("yi", "ї"), ("ye", "є"), ("yo", "йо"), ("ie", "є"),
    ("a", "а"), ("b", "б"), ("c", "к"), ("d", "д"), ("e", "е"), ("f", "ф"), ("g", "г"),
    ("h", "г"), ("i", "і"), ("j", "й"), ("k", "к"), ("l", "л"), ("m", "м"), ("n", "н"),
    ("o", "о"), ("p", "п"), ("q", "к"), ("r", "р"), ("s", "с"), ("t", "т"), ("u", "у"),
    ("v", "в"), ("w", "в"), ("x", "кс"), ("y", "и"), ("z", "з"),
]
_LAT_TO_RU = [
    ("shch", "щ"), ("zh", "ж"), ("kh", "х"), ("ts", "ц"), ("ch", "ч"), ("sh", "ш"),
    ("yu", "ю"), ("ya", "я"), ("yo", "ё"), ("ye", "е"), ("ii", "ий"), ("iy", "ий"),
    ("a", "а"), ("b", "б"), ("c", "к"), ("d", "д"), ("e", "е"), ("f", "ф"), ("g", "г"),
    ("h", "х"), ("i", "и"), ("j", "й"), ("k", "к"), ("l", "л"), ("m", "м"), ("n", "н"),
    ("o", "о"), ("p", "п"), ("q", "к"), ("r", "р"), ("s", "с"), ("t", "т"), ("u", "у"),
    ("v", "в"), ("w", "в"), ("x", "кс"), ("y", "и"), ("z", "з"),
]


def _translit_seq(word: str, table: list[tuple[str, str]]) -> str:
    low = word.lower()
    out: list[str] = []
    i = 0
    while i < len(low):
        for src, dst in table:
            if low.startswith(src, i):
                out.append(dst)
                i += len(src)
                break
        else:
            out.append(low[i])
            i += 1
    res = "".join(out)
    return res.capitalize() if word[:1].isupper() else res


def _cyr_to_lat(word: str) -> str:
    low = word.lower()
    res = "".join(_CYR_TO_LAT.get(ch, ch) for ch in low)
    return res.capitalize() if word[:1].isupper() else res


def _has_cyrillic(text: str) -> bool:
    return any("\u0400" <= ch <= "\u04ff" for ch in text)


def _lat_ending_variants(word: str) -> list[str]:
    low = word.lower()
    alts: list[str] = []
    if low.endswith("ii"):
        alts.extend([word[:-2] + "iy", word[:-2] + "y"])
    elif low.endswith("iy"):
        alts.extend([word[:-2] + "ii", word[:-2] + "y"])
    elif low.endswith("y") and len(low) > 3:
        alts.append(word[:-1] + "i")
    elif low.endswith("i") and len(low) > 3:
        alts.append(word[:-1] + "y")
    if "kh" in low:
        alts.append(re.sub(r"kh", "h", word, flags=re.I))
    return alts


def generate_name_variants(name: str, limit: int = 10) -> list[str]:
    clean = " ".join(name.strip().split())
    if not clean:
        return []
    tokens = clean.split(" ")
    out: list[str] = []
    seen: set[str] = set()

    def add(v: str) -> None:
        v = " ".join(v.strip().split())
        if not v or v.lower() in seen or len(out) >= limit:
            return
        seen.add(v.lower())
        out.append(v)

    add(clean)
    if len(tokens) == 2:
        add(f"{tokens[1]} {tokens[0]}")

    if _has_cyrillic(clean):
        lat_tokens = [_cyr_to_lat(t) for t in tokens]
        add(" ".join(lat_tokens))
        if len(lat_tokens) == 2:
            add(f"{lat_tokens[1]} {lat_tokens[0]}")
        for alt in _lat_ending_variants(lat_tokens[0]):
            add(" ".join([alt, *lat_tokens[1:]]))
    else:
        for alt in _lat_ending_variants(tokens[0]):
            add(" ".join([alt, *tokens[1:]]))
        ua_tokens = [_translit_seq(t, _LAT_TO_UA) for t in tokens]
        ru_tokens = [_translit_seq(t, _LAT_TO_RU) for t in tokens]
        if tokens[0].lower().endswith(("ii", "iy")):
            ua_tokens[0] = _translit_seq(tokens[0][:-2], _LAT_TO_UA) + "ій"
            ru_tokens[0] = _translit_seq(tokens[0][:-2], _LAT_TO_RU) + "ий"
        add(" ".join(ua_tokens))
        add(" ".join(ru_tokens))
        if len(tokens) == 2:
            add(f"{ua_tokens[1]} {ua_tokens[0]}")
            add(f"{ru_tokens[1]} {ru_tokens[0]}")
    return out


def generate_username_patterns(name: str) -> list[str]:
    clean = " ".join(name.strip().split())
    if not clean:
        return []
    tokens = []
    for raw in clean.split(" "):
        lat = _cyr_to_lat(raw) if _has_cyrillic(raw) else raw
        t = re.sub(r"[^a-z0-9]", "", lat.lower())
        if t:
            tokens.append(t)
    if not tokens:
        return []
    if len(tokens) == 1:
        return [tokens[0]]
    first, last = tokens[0], tokens[-1]
    candidates = [
        f"{first}{last}",
        f"{first}_{last}",
        f"{first}.{last}",
        f"{first[0]}{last}",
        f"{first}{last[0]}",
        f"{last}{first}",
        f"{last}_{first}",
        last,
    ]
    seen: set[str] = set()
    out: list[str] = []
    for c in candidates:
        if c not in seen:
            seen.add(c)
            out.append(c)
    return out


_HANDLE_CAMEL_RE = re.compile(r"[A-Z]+(?=[A-Z][a-z]|\b)|[A-Z]?[a-z]+|\d+|[^\W\d_]+", re.UNICODE)


def _collapse_doubled_consonants(tok: str) -> str:
    return re.sub(r"([bcdfghjklmnpqrstvwxyz])\1+", r"\1", tok)


def generate_handle_variants(handle: str, max_variants: int = 48) -> list[str]:
    """Generate realistic username permutations from a single handle."""
    stripped = handle.strip().lstrip("@")
    if not stripped:
        return []
    tokens: list[str] = []
    for part in re.split(r"[_\-.\s]+", stripped):
        if not part:
            continue
        lat = _cyr_to_lat(part) if _has_cyrillic(part) else part
        for sub in _HANDLE_CAMEL_RE.findall(lat) or [lat]:
            clean_tok = re.sub(r"[^a-z0-9]", "", sub.lower())
            if clean_tok:
                tokens.append(clean_tok)
    if not tokens:
        return []

    base_low = re.sub(r"[^a-z0-9_.-]", "", stripped.lower()).strip(".-")
    joined = "".join(tokens)
    cands: list[str] = [joined]
    if len(tokens) >= 2:
        for sep in ("_", ".", "-"):
            cands.append(sep.join(tokens))
        cands.append(f"{tokens[0]}_{tokens[-1][0]}")
        cands.append(f"{tokens[0]}{tokens[-1][0]}")
        if len(tokens) == 2:
            a, b = tokens[0], tokens[1]
            cands.extend([
                f"{b}_{a}", f"{b}{a}", f"{b}.{a}",
                f"{b}{a}{b}", f"{a}{b}{a}",
                f"{b}_{a}_{b}", f"{a}_{b}_{a}",
                f"{b}.{a}.{b}",
                f"{a}__{b}", f"{b}__{a}",
            ])
        collapsed = [_collapse_doubled_consonants(t) for t in tokens]
        if collapsed != tokens:
            for orig_t, col_t in zip(tokens, collapsed):
                if col_t != orig_t and len(col_t) >= 3:
                    cands.append(col_t)
            cands.append("_".join(collapsed))
            cands.append("".join(collapsed))
            if len(collapsed) == 2:
                ca, cb = collapsed[0], collapsed[1]
                cands.extend([f"{cb}_{ca}", f"{cb}{ca}", f"{cb}.{ca}"])
        cands.append(f"_{'_'.join(tokens)}_")
        cands.append(f"_{joined}")
        cands.append(f"{joined}_")
        cands.append(f"_{joined}_")
        if len(tokens) == 2:
            cands.append(f"_{tokens[1]}_{tokens[0]}_")
            cands.append(f"_{tokens[1]}{tokens[0]}_")
        if collapsed != tokens and len(collapsed) == 2:
            cands.append(f"_{collapsed[1]}_{collapsed[0]}_")
            cands.append(f"_{collapsed[0]}_{collapsed[1]}_")
        for t in tokens:
            if t.isalpha() and len(t) >= 3:
                cands.append(t)
        if len(tokens) == 2 and tokens[0].isalpha() and tokens[1].isdigit():
            a, b = tokens[0], tokens[1]
            cands.extend([f"{a}0{b}", f"{a}{b}0", f"{b}{a}0", f"_{a}{b}", f"{a}{b}_"])
            cands.extend([f"{a}{a}", f"{a}_{a}", f"{a}{a}{b}"])
    else:
        col_single = _collapse_doubled_consonants(tokens[0])
        if col_single != tokens[0] and len(col_single) >= 3:
            cands.append(col_single)
        cands.extend([f"_{joined}", f"{joined}_", f"_{joined}_", f"{joined}{joined}"])

    for pre in ("its_", "the_", "real_"):
        cands.append(f"{pre}{joined}")
    for suf in ("_official", "_dev", "dev", "01", "1", "xx"):
        cands.append(f"{joined}{suf}")

    out: list[str] = []
    seen: set[str] = {base_low} if base_low else set()
    for c in cands:
        clean = re.sub(r"[^a-z0-9_.-]", "", c).strip(".-")
        if len(clean.strip("_")) >= 2 and clean not in seen:
            seen.add(clean)
            out.append(clean)
            if len(out) >= max_variants:
                break
    return out


if __name__ == "__main__":
    assert normalize("email", "J.Doe+shop@googlemail.com") == "jdoe@gmail.com"
    assert normalize("email", "a+b@ya.ru") == "a@yandex.ru"
    assert normalize("url", "https://m.vk.com/id123?w=wall1") == "vk:123"
    assert normalize("url", "https://t.me/s/Durov?after=1") == "tg:durov"
    assert normalize("profile_url", "HTTPS://GitLab.com/NonFake/?utm_source=x&fbclid=123&tab=1") == "https://gitlab.com/NonFake?tab=1"
    assert normalize("phone", "00 380 (50) 123-45-67") == "+380501234567"
    assert discord_created_at("175928847299117063").startswith("2016-04-30T11:18:25")
    vs = generate_name_variants("Yurii Klymenko")
    assert vs[0] == "Yurii Klymenko" and "Klymenko Yurii" in vs and "Yuriy Klymenko" in vs
    assert any(_has_cyrillic(v) for v in vs)
    ps = generate_username_patterns("Yurii Klymenko")
    assert "yuriiklymenko" in ps and "yurii_klymenko" in ps and "yklymenko" in ps
    hv = generate_handle_variants("Shadd_Di")
    assert "shadddi" in hv and "di_shadd" in hv and "di_shad" in hv and "_di_shad_" in hv, hv
    av = generate_handle_variants("art207")
    assert "207art207" in av and "art207art" in av and "207_art_207" in av and "art" in av, av
    print("norm ok")
