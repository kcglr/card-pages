#!/usr/bin/env python3
"""TCGplayer product ids for PokéCottage cards that have no TCGplayer link.

search/build_index.py asks this for a card whose PokéCottage entry has no
tcgplayerUrl and that the previous catalog didn't already resolve. It looks
the card up in TCGCSV's groups and products (category 3 = English, 85 =
Japanese) and returns an id only when exactly one product fits. Chinese cards
have no TCGplayer category and get none.

The groups and products come from the own card list's cache
(cache/own-catalog/tcgcsv, kept by the catalog Action) when it's there, else
from a day's cache, else from TCGCSV. A 429 stops every further request.
Taken from the old root prices.py (before db26d84), without the price worker.
"""

from __future__ import annotations

import gzip
import json
import re
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CACHE_ROOT = ROOT / "cache"
OWN_TCGCSV = CACHE_ROOT / "own-catalog" / "tcgcsv"
# Say who we are, as TCGCSV's guidelines ask, instead of passing for a browser.
USER_AGENT = "Pullfolio-catalog/1.0 (+https://kcglr.github.io/card-pages)"
ISTANBUL = ZoneInfo("Europe/Istanbul")

TCGCSV_GROUPS = "https://tcgcsv.com/tcgplayer/{cat}/groups"
TCGCSV_PRODUCTS = "https://tcgcsv.com/tcgplayer/{cat}/{group}/products"

REGION_CATEGORY = {"International": 3, "Japan": 85}
SPECIAL_VARIANT = re.compile(
    r"expansion stamp|championships|\bstaff\b|jumbo|no symbol|meiji|"
    r"play!?\s*pok[eé]mon|world championships|yu nagaba",
    re.I,
)
SET_ALIASES = {
    "reviving legends": "revival legends",
    "black white promos": "bw p promotional cards",
    "t promos": "t promotional cards",
    "play promos": "play promotional cards",
    "pcg p promos": "pcg p promotional cards",
}


class RateLimited(RuntimeError):
    """TCGCSV answered 429: nothing more is asked this run."""


STOPPED = False


def today_key() -> str:
    return datetime.now(ISTANBUL).strftime("%Y-%m-%d")


def cache_dir() -> Path:
    path = CACHE_ROOT / today_key()
    path.mkdir(parents=True, exist_ok=True)
    return path


def _http_get(url: str, timeout: int = 30, retries: int = 3) -> bytes:
    """GET with the honest User-Agent. A 429 raises RateLimited at once and
    stops every later request; other failures are tried again, 5 and 10
    seconds apart."""
    global STOPPED
    if STOPPED:
        raise RateLimited("TCGCSV asked us to slow down earlier in this run")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json,text/plain,*/*"})
    last: Exception | None = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                STOPPED = True
                raise RateLimited(f"GET {url}: 429") from exc
            last = exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = exc
        if attempt < retries - 1:
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"GET {url} failed: {last}") from last


def _http_json(url: str, timeout: int = 30) -> dict:
    data = json.loads(_http_get(url, timeout=timeout).decode("utf-8"))
    if not isinstance(data, dict):
        raise RuntimeError(f"expected JSON object from {url}")
    return data


def _read_json(path: Path):
    if not path.is_file():
        return None
    if path.suffix == ".gz":
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            return json.load(fh)
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def product_id_from_url(url: str) -> str:
    match = re.search(r"tcgplayer\.com/product/(\d+)", url or "", re.I)
    return match.group(1) if match else ""


def _results(data) -> list[dict] | None:
    return list(data["results"]) if isinstance(data, dict) and isinstance(data.get("results"), list) else None


def _load_groups(category: int) -> list[dict]:
    for path in (OWN_TCGCSV / f"groups-{category}.json", cache_dir() / f"tcgcsv-groups-{category}.json"):
        rows = _results(_read_json(path))
        if rows is not None:
            return rows
    data = _http_json(TCGCSV_GROUPS.format(cat=category), timeout=40)
    _write_json(cache_dir() / f"tcgcsv-groups-{category}.json", data)
    return list(data.get("results") or [])


def _load_products(category: int, group_id: int) -> list[dict]:
    for path in (OWN_TCGCSV / "products" / f"{category}-{group_id}.json.gz",
                 cache_dir() / f"tcgcsv-products-{category}-{group_id}.json"):
        rows = _results(_read_json(path))
        if rows is not None:
            return rows
    data = _http_json(TCGCSV_PRODUCTS.format(cat=category, group=group_id), timeout=40)
    _write_json(cache_dir() / f"tcgcsv-products-{category}-{group_id}.json", data)
    return list(data.get("results") or [])


def _text(*parts: object) -> str:
    return " ".join(str(p) for p in parts if p)


def wants_reverse(card: dict) -> bool:
    return bool(re.search(r"reverse\s*holo", _text(card.get("variant"), card.get("rarity")), re.I))


def wants_first_edition(card: dict) -> bool:
    return bool(re.search(r"(1st|first)\s+edition", _text(card.get("variant"), card.get("rarity"), card.get("name")), re.I))


def wants_holo(card: dict) -> bool:
    text = _text(card.get("variant"), card.get("rarity"))
    return bool(re.search(r"holo", text, re.I)) and not wants_reverse(card)


def wants_normal(card: dict) -> bool:
    return not wants_reverse(card) and not wants_holo(card)


def is_special_variant(card: dict) -> bool:
    return bool(SPECIAL_VARIANT.search(_text(card.get("variant"))))


def _norm(text: str) -> str:
    value = unicodedata.normalize("NFKD", text or "")
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = value.lower().replace("pokémon", "pokemon")
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def _promo_norm(text: str) -> str:
    value = _norm(text)
    value = re.sub(r"\bpromos\b", "promotional cards", value)
    value = re.sub(r"\bpromo cards\b", "promotional cards", value)
    return value


def _stem(word: str) -> str:
    if len(word) > 6 and word.endswith("ing"):
        return word[:-3]
    if len(word) > 6 and word.endswith("al"):
        return word[:-2]
    if len(word) > 4 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _group_keys(name: str) -> set[str]:
    keys = set()
    raw = _promo_norm(name)
    if raw:
        keys.add(raw)
    if ":" in (name or ""):
        after = _promo_norm(name.split(":", 1)[1])
        if after:
            keys.add(after)
    keys.add(re.sub(r"^[a-z]{0,4}\d{1,2}[a-z]?\s+", "", raw).strip())
    return {k for k in keys if k}


def _group_index(category: int) -> dict[str, list[tuple[int, str]]]:
    index: dict[str, list[tuple[int, str]]] = {}
    for group in _load_groups(category):
        gid = int(group.get("groupId") or 0)
        name = str(group.get("name") or "")
        if not gid:
            continue
        for key in _group_keys(name):
            index.setdefault(key, []).append((gid, name))
    return index


def _set_keys(set_name: str) -> list[str]:
    keys: list[str] = []
    base = _promo_norm(set_name)
    if "/" in (set_name or ""):
        for part in re.split(r"[/]", set_name):
            keys.extend(_set_keys(part.strip()))
    if base:
        keys.append(base)
        alias = SET_ALIASES.get(base)
        if alias:
            keys.append(_promo_norm(alias))
        alias2 = SET_ALIASES.get(_norm(set_name))
        if alias2:
            keys.append(_promo_norm(alias2))
    # unique, keep order
    seen: set[str] = set()
    out: list[str] = []
    for key in keys:
        if key and key not in seen:
            seen.add(key)
            out.append(key)
    return out


def find_groups(set_name: str, region: str) -> list[tuple[int, int, str]]:
    category = REGION_CATEGORY.get(region)
    if not category:
        return []
    index = _group_index(category)
    hits: list[tuple[int, str]] = []
    for key in _set_keys(set_name):
        hits.extend(index.get(key) or [])
    if not hits:
        # token / stem fallback, only if unique
        wanted = {_stem(w) for w in _promo_norm(set_name).split() if len(w) >= 3}
        if wanted:
            fuzzy: list[tuple[int, str]] = []
            for key, recs in index.items():
                have = {_stem(w) for w in key.split() if len(w) >= 3}
                if wanted <= have:
                    fuzzy.extend(recs)
            hits = fuzzy
    seen: set[int] = set()
    out: list[tuple[int, int, str]] = []
    for gid, name in hits:
        if gid not in seen:
            seen.add(gid)
            out.append((category, gid, name))
    return out


def _norm_number(value: str) -> str:
    text = (value or "").strip().upper().replace(" ", "").replace("#", "")
    if not text:
        return ""
    parts = re.split(r"[/]", text)
    parts = [(p.lstrip("0") or "0") for p in parts]
    return "/".join(parts)


def card_numbers(card: dict) -> set[str]:
    out = set()
    for key in ("card_number", "displayCardNumber", "cardNumber"):
        raw = str(card.get(key) or "").strip()
        if not raw:
            continue
        out.add(_norm_number(raw))
        # also the left-hand number alone when it's distinctive (promo codes)
        left = _norm_number(raw.split("/")[0])
        if left and not left.isdigit():
            out.add(left)
        elif left and left.isdigit() and "/" not in raw:
            out.add(left)
    return {n for n in out if n}


def product_number(product: dict) -> str:
    for item in product.get("extendedData") or []:
        if not isinstance(item, dict):
            continue
        name = f"{item.get('name') or ''} {item.get('displayName') or ''}".lower()
        if "number" in name:
            return _norm_number(str(item.get("value") or ""))
    return ""


def _alias_name(text: str) -> str:
    value = text or ""
    value = value.replace("☆", " star ").replace("★", " star ")
    value = re.sub(r"[δ△]", " delta ", value, flags=re.I)
    value = re.sub(r"delta species", "delta", value, flags=re.I)
    return value


def names_match(card_name: str, product_name: str) -> bool:
    card = _norm(_alias_name(card_name))
    bare = re.sub(r"\s+[-–]\s+\S+\s*$", "", product_name or "").strip() or (product_name or "")
    prod = _norm(_alias_name(bare))
    if not card or not prod:
        return False
    # After normalisation, "Vaporeon - 275/SM-P" becomes "vaporeon 275 sm p"
    prod_base = re.sub(r"\s+\d{1,3}(?:\s+[a-z]{1,4}){0,2}$", "", prod).strip()
    if card == prod or card == prod_base:
        return True
    # Allow a trailing set annotation, but not a different evolution / stage suffix.
    if prod.startswith(card + " ") or prod_base.startswith(card + " "):
        rest = (prod_base if prod_base.startswith(card + " ") else prod)[len(card) :].strip()
        if rest.startswith("(") or rest.startswith("-") or rest in {
            "holo",
            "reverse holo",
            "promo",
            "star",
            "delta",
        }:
            return True
        return False
    return False


def find_product_id(card: dict) -> tuple[str, int, int] | None:
    """Return (productId, category, groupId) or None. Never guesses stamped variants."""
    region = card.get("region") or ""
    set_name = card.get("set_name") or ""
    if not set_name or region not in REGION_CATEGORY:
        return None
    groups = find_groups(set_name, region)
    if not groups:
        return None
    wanted_nums = card_numbers(card)
    # Also accept the left-hand number for promo codes like 187/S-P.
    expanded = set(wanted_nums)
    for raw in list(wanted_nums):
        if "/" in raw:
            left, right = raw.split("/", 1)
            if left and not right.isdigit():
                expanded.add(left)
    wanted_nums = expanded
    matches: list[tuple[str, int, int]] = []
    for category, gid, _gname in groups:
        products = _load_products(category, gid)
        name_hits = [
            product
            for product in products
            if names_match(str(card.get("name") or ""), str(product.get("name") or ""))
        ]
        for product in name_hits:
            pnum = product_number(product)
            if wanted_nums:
                if pnum:
                    if pnum not in wanted_nums:
                        loose = any(
                            "/" not in n and n == pnum.split("/")[0]
                            for n in wanted_nums
                        )
                        if not loose:
                            continue
                elif len(name_hits) != 1:
                    # No printed number: only accept a unique name match in this set.
                    continue
            pname = str(product.get("name") or "")
            if is_special_variant(card):
                if not SPECIAL_VARIANT.search(pname) and not re.search(
                    re.escape(str(card.get("variant") or "")), pname, re.I
                ):
                    continue
            pid = str(product.get("productId") or "")
            if pid:
                matches.append((pid, category, gid))
    # unique product id
    uniq = list(dict.fromkeys(matches))
    ids = {m[0] for m in uniq}
    if len(ids) == 1:
        return uniq[0]
    return None
