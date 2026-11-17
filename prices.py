#!/usr/bin/env python3
"""Bulk TCGplayer prices for master-set pages.

Primary feed: PokéCottage's price worker (same API their page uses when you
tap a card). It is keyed by TCGplayer product id and returns market/low/mid
per subTypeName. Missing product ids are looked up in tcgcsv.com's daily
dumps (category 3 = English, 85 = Japan). Chinese cards have no bulk feed
and stay unpriced unless PokéCottage already has a product link.
"""

from __future__ import annotations

import json
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
CACHE_ROOT = HERE / "cache"
# Say who we are, as TCGCSV's guidelines ask, instead of passing for a browser.
# search/build_index.py sends the same one.
USER_AGENT = "Pullfolio-catalog/1.0 (+https://kcglr.github.io/card-pages)"
ISTANBUL = ZoneInfo("Europe/Istanbul")

POKECOTTAGE_PRICES = "https://pokecottage-prices.hello-cfb.workers.dev/prices"
POKECOTTAGE_VERSION = "20260808-price-history"
TCGCSV_LAST_UPDATED = "https://tcgcsv.com/last-updated.txt"
TCGCSV_GROUPS = "https://tcgcsv.com/tcgplayer/{cat}/groups"
TCGCSV_PRODUCTS = "https://tcgcsv.com/tcgplayer/{cat}/{group}/products"
TCGCSV_PRICES = "https://tcgcsv.com/tcgplayer/{cat}/{group}/prices"

FX_URLS = (
    "https://open.er-api.com/v6/latest/USD",
    "https://api.exchangerate-api.com/v4/latest/USD",
    "https://api.frankfurter.app/latest?from=USD&to=TRY",
)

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


def today_key() -> str:
    return datetime.now(ISTANBUL).strftime("%Y-%m-%d")


def cache_dir() -> Path:
    path = CACHE_ROOT / today_key()
    path.mkdir(parents=True, exist_ok=True)
    return path


def _http_get(url: str, timeout: int = 30, retries: int = 4) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json,text/plain,*/*",
        },
    )
    last: Exception | None = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = exc
            if attempt < retries - 1:
                time.sleep(0.4 * (attempt + 1))
    raise RuntimeError(f"GET {url} failed: {last}") from last


def _http_json(url: str, timeout: int = 30) -> dict:
    data = json.loads(_http_get(url, timeout=timeout).decode("utf-8"))
    if not isinstance(data, dict):
        raise RuntimeError(f"expected JSON object from {url}")
    return data


def _read_json(path: Path):
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def product_id_from_url(url: str) -> str:
    match = re.search(r"tcgplayer\.com/product/(\d+)", url or "", re.I)
    return match.group(1) if match else ""


def format_usd(amount: float) -> str:
    if abs(amount - round(amount)) < 0.005 and amount >= 10:
        return f"${int(round(amount))}"
    return f"${amount:,.2f}"


def format_try(amount: float, rate: float) -> str:
    lira = amount * rate
    if lira >= 1000:
        return f"≈ ₺{int(round(lira, -1)):,}"
    return f"≈ ₺{int(round(lira)):,}"


def format_date(iso: str | None = None) -> str:
    if iso:
        raw = iso.strip()
        try:
            if raw.endswith("Z"):
                raw = raw[:-1] + "+00:00"
            dt = datetime.fromisoformat(raw)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            dt = dt.astimezone(ISTANBUL)
        except ValueError:
            dt = datetime.now(ISTANBUL)
    else:
        dt = datetime.now(ISTANBUL)
    return f"{dt.day} {dt:%b %Y}"


def fetch_usd_try() -> tuple[float, str]:
    path = cache_dir() / "usd-try.json"
    cached = _read_json(path)
    if isinstance(cached, dict) and cached.get("rate"):
        return float(cached["rate"]), str(cached.get("date") or today_key())
    last_err: Exception | None = None
    for url in FX_URLS:
        try:
            data = _http_json(url, timeout=20)
            rates = data.get("rates") if isinstance(data.get("rates"), dict) else data
            rate = rates.get("TRY") if isinstance(rates, dict) else None
            if rate:
                value = float(rate)
                stamp = str(data.get("date") or data.get("time_last_update_utc") or today_key())
                _write_json(path, {"rate": value, "date": stamp, "source": url})
                return value, stamp
        except (RuntimeError, TypeError, ValueError, KeyError) as exc:
            last_err = exc
    raise RuntimeError(f"Could not fetch USD/TRY rate: {last_err}")


def fetch_pokecottage_prices(product_ids: list[str]) -> tuple[dict, str]:
    """Return {productId: payload} and an updatedAt stamp."""
    ids = list(dict.fromkeys(str(i) for i in product_ids if i))
    path = cache_dir() / "pokecottage-prices.json"
    cached = _read_json(path)
    store = cached if isinstance(cached, dict) else {}
    prices = dict(store.get("prices") or {})
    missing = [i for i in ids if i not in prices]
    updated = str(store.get("updatedAt") or "")
    for start in range(0, len(missing), 100):
        chunk = missing[start : start + 100]
        url = (
            f"{POKECOTTAGE_PRICES}?v={urllib.parse.quote(POKECOTTAGE_VERSION)}"
            f"&ids={urllib.parse.quote(','.join(chunk))}"
        )
        payload = _http_json(url, timeout=40)
        chunk_prices = payload.get("prices") or {}
        updated = str(payload.get("updatedAt") or updated)
        for pid in chunk:
            prices[pid] = chunk_prices.get(pid) or None
    store = {"updatedAt": updated, "prices": prices}
    _write_json(path, store)
    return {i: prices.get(i) for i in ids}, updated


# --- variant / subtype matching (mirrors PokéCottage, then stays strict) ---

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


def _sub(row: dict) -> str:
    return str((row or {}).get("subTypeName") or "")


def _positive(row: dict | None, key: str = "marketPrice") -> float:
    if not row:
        return 0.0
    try:
        value = float(row.get(key) or 0)
    except (TypeError, ValueError):
        return 0.0
    return value if value > 0 else 0.0


def best_amount(row: dict) -> tuple[str, float] | None:
    for key, label in (("marketPrice", "market"), ("midPrice", "mid"), ("lowPrice", "low")):
        value = _positive(row, key)
        if value:
            return label, value
    return None


def _find_row(rows: list[dict], pred) -> dict | None:
    matched = [row for row in rows if pred(_sub(row))]
    if not matched:
        return None
    priced = [row for row in matched if best_amount(row)]
    return (priced or matched)[0]


def pick_price_row(card: dict, payload: dict | None, unique_product: bool = False) -> dict | None:
    if not isinstance(payload, dict):
        return None
    rows = [row for row in (payload.get("prices") or []) if isinstance(row, dict)]
    if not rows:
        return None

    if wants_first_edition(card):
        if wants_reverse(card):
            row = _find_row(rows, lambda n: re.search(r"(1st|first)\s+edition", n, re.I) and re.search(r"reverse", n, re.I))
            if row and best_amount(row):
                return row
            if not unique_product:
                return None
        elif wants_holo(card):
            row = _find_row(rows, lambda n: re.search(r"(1st|first)\s+edition", n, re.I) and re.search(r"holo", n, re.I) and not re.search(r"reverse", n, re.I))
            if row and best_amount(row):
                return row
            if not unique_product:
                return None
        else:
            row = _find_row(rows, lambda n: re.search(r"(1st|first)\s+edition", n, re.I))
            if row and best_amount(row):
                return row
            if not unique_product:
                return None

    if wants_reverse(card):
        row = _find_row(rows, lambda n: re.search(r"reverse\s*holo", n, re.I))
        if row and best_amount(row):
            return row
        if not unique_product:
            return None

    # Unlimited printings when the product lists both 1st and Unlimited.
    has_unlimited = any(re.search(r"unlimited", _sub(r), re.I) for r in rows)
    if has_unlimited and not wants_first_edition(card):
        if wants_holo(card):
            row = _find_row(rows, lambda n: re.search(r"unlimited", n, re.I) and re.search(r"holo", n, re.I) and not re.search(r"reverse", n, re.I))
            if row and best_amount(row):
                return row
        if wants_normal(card):
            row = _find_row(rows, lambda n: re.search(r"^unlimited$", n, re.I) or (re.search(r"unlimited", n, re.I) and not re.search(r"holo", n, re.I)))
            if row and best_amount(row):
                return row

    if wants_holo(card):
        row = _find_row(rows, lambda n: re.search(r"^holofoil$", n, re.I) or (re.search(r"holo", n, re.I) and not re.search(r"reverse|1st|first|unlimited", n, re.I)))
        if row and best_amount(row):
            return row
        if not unique_product:
            return None

    # Standard / Normal
    row = _find_row(rows, lambda n: re.search(r"^normal$", n, re.I))
    if row and best_amount(row):
        return row
    row = _find_row(rows, lambda n: re.search(r"^unlimited$", n, re.I))
    if row and best_amount(row):
        return row
    preferred = payload.get("preferred") if isinstance(payload.get("preferred"), dict) else None
    if preferred and best_amount(preferred) and not re.search(r"(1st|first)\s+edition|reverse", _sub(preferred), re.I):
        return preferred
    if unique_product:
        # This product id is only used by this printing (e.g. a JP Mirror Holofoil
        # listing), so the priced row on that product is the card's price.
        if preferred and best_amount(preferred):
            return preferred
        first = next((row for row in rows if best_amount(row)), None)
        if first:
            return first
    return None


# --- tcgcsv group / product lookup for cards missing a product id ---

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


def _load_groups(category: int) -> list[dict]:
    path = cache_dir() / f"tcgcsv-groups-{category}.json"
    cached = _read_json(path)
    if isinstance(cached, dict) and isinstance(cached.get("results"), list):
        return cached["results"]
    data = _http_json(TCGCSV_GROUPS.format(cat=category), timeout=40)
    _write_json(path, data)
    return list(data.get("results") or [])


def _load_products(category: int, group_id: int) -> list[dict]:
    path = cache_dir() / f"tcgcsv-products-{category}-{group_id}.json"
    cached = _read_json(path)
    if isinstance(cached, dict) and isinstance(cached.get("results"), list):
        return cached["results"]
    data = _http_json(TCGCSV_PRODUCTS.format(cat=category, group=group_id), timeout=40)
    _write_json(path, data)
    return list(data.get("results") or [])


def _load_group_prices(category: int, group_id: int) -> dict[str, list[dict]]:
    path = cache_dir() / f"tcgcsv-prices-{category}-{group_id}.json"
    cached = _read_json(path)
    if not isinstance(cached, dict) or "results" not in cached:
        cached = _http_json(TCGCSV_PRICES.format(cat=category, group=group_id), timeout=40)
        _write_json(path, cached)
    out: dict[str, list[dict]] = {}
    for row in cached.get("results") or []:
        if not isinstance(row, dict):
            continue
        pid = str(row.get("productId") or "")
        if pid:
            out.setdefault(pid, []).append(row)
    return out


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


def apply_price(card: dict, row: dict, product_id: str, rate: float | None) -> None:
    amount = best_amount(row)
    if not amount:
        return
    kind, value = amount
    url = f"https://www.tcgplayer.com/product/{product_id}"
    card["headline"] = format_usd(value)
    card["headline_note"] = f"TCGplayer {kind}"
    if rate:
        card["try"] = format_try(value, rate)
    if not product_id_from_url(str(card.get("link") or "")):
        card["link"] = url
    sources = card.get("sources") if isinstance(card.get("sources"), dict) else {}
    sources["tcgplayer_url"] = url
    card["sources"] = sources
    low = _positive(row, "lowPrice")
    mid = _positive(row, "midPrice")
    range_s = ""
    # Skip parked/junk listing extremes (e.g. $10,000–$99,999 on an expensive holo).
    if low and mid and low <= value and mid < value * 20:
        range_s = f"{format_usd(low)}–{format_usd(mid)}"
    elif mid and mid != value and mid < value * 20:
        range_s = f"mid {format_usd(mid)}"
    tcg_row = {
        "name": "TCGplayer",
        "price": format_usd(value),
        "note": f"{kind} · {_sub(row)}".strip(" ·"),
        "range": range_s,
        "url": url,
    }
    markets = []
    replaced = False
    for market in card.get("markets") or []:
        if isinstance(market, dict) and str(market.get("name") or "").lower() == "tcgplayer":
            markets.append(tcg_row)
            replaced = True
        elif isinstance(market, dict):
            markets.append(market)
    if not replaced:
        markets.insert(0, tcg_row)
    card["markets"] = markets


def apply_auto_prices(cards: list[dict]) -> dict:
    """Fill real TCGplayer prices in place. Returns a coverage summary."""
    rate = None
    try:
        rate, _fx_date = fetch_usd_try()
    except RuntimeError as exc:
        print(f"warning: USD/TRY rate unavailable: {exc}", file=__import__("sys").stderr)

    known_ids = []
    for card in cards:
        pid = product_id_from_url(str(card.get("sources", {}).get("tcgplayer_url") or card.get("link") or ""))
        if not pid:
            pid = str(card.get("product_id") or "")
        if pid:
            card["product_id"] = pid
            known_ids.append(pid)

    payloads, updated = fetch_pokecottage_prices(known_ids) if known_ids else ({}, "")
    tcgcsv_used = False
    discovered: dict[str, tuple[int, int]] = {}

    for card in cards:
        # Never replace a PokéCottage product link; subtype fallback happens later.
        if card.get("product_id") or card.get("region") not in REGION_CATEGORY:
            continue
        found = find_product_id(card)
        if not found:
            continue
        new_id, cat, gid = found
        card["product_id"] = new_id
        discovered[new_id] = (cat, gid)
        tcgcsv_used = True

    if discovered:
        extra, extra_updated = fetch_pokecottage_prices(list(discovered.keys()))
        payloads.update(extra)
        updated = extra_updated or updated
        # tcgcsv fallback when the worker omitted an id or returned only zeros
        def _usable(payload: dict | None) -> bool:
            if not isinstance(payload, dict):
                return False
            return any(best_amount(row) for row in (payload.get("prices") or []) if isinstance(row, dict))

        for pid, (cat, gid) in discovered.items():
            if _usable(payloads.get(pid)):
                continue
            group_prices = _load_group_prices(cat, gid)
            rows = group_prices.get(pid) or []
            if rows:
                payloads[pid] = {"productId": pid, "prices": rows, "preferred": None}
                tcgcsv_used = True

    pid_counts: dict[str, int] = {}
    for card in cards:
        pid = str(card.get("product_id") or "")
        if pid:
            pid_counts[pid] = pid_counts.get(pid, 0) + 1

    priced = 0
    by_lang = {"ENG": [0, 0], "JP": [0, 0], "CN": [0, 0]}
    for card in cards:
        lang = (card.get("lang") or "").upper()
        if lang in by_lang:
            by_lang[lang][1] += 1
        pid = str(card.get("product_id") or "")
        unique = bool(pid) and pid_counts.get(pid, 0) == 1
        row = pick_price_row(card, payloads.get(pid) if pid else None, unique_product=unique)
        if row and pid:
            apply_price(card, row, pid, rate)
            priced += 1
            if lang in by_lang:
                by_lang[lang][0] += 1

    date = format_date(updated) if updated else format_date()
    if tcgcsv_used:
        source = "TCGplayer market via PokéCottage and TCGCSV"
    else:
        source = "TCGplayer market via PokéCottage"
    return {
        "priced": priced,
        "total": len(cards),
        "by_lang": by_lang,
        "source": source,
        "date": date,
        "updatedAt": updated,
        "rate": rate,
    }


def footer_line(summary: dict) -> str:
    source = summary.get("source") or "TCGplayer market"
    date = summary.get("date") or format_date()
    return (
        f"Card list: PokéCottage. Prices: {source}, {date}. "
        "USD unless ₺. Prices only where shown."
    )
