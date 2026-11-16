"""Resolve Cardmarket product IDs using TCGdex's per-printing catalog.

Cardmarket documents /Pokemon/Products?idProduct= redirects here:
https://insight.cardmarket.com/en/Articles/scryfall-x-cardmarket
No Cardmarket search-page scraping or guessed product slugs are used.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from market_links import identity, normalize, card_number

CACHE = Path(__file__).resolve().parent / "cache" / "cardmarket"
API = "https://api.tcgdex.net/v2/"
_lock = threading.RLock()
_slots = threading.BoundedSemaphore(3)


def catalog_number(value: str) -> str:
    # TCGdex uses B, G and R as local IDs for the B/RGB, G/RGB, R/RGB cards.
    return card_number(str(value or "").split("/")[0])


def product_url(value: str) -> str:
    try:
        url = urllib.parse.urlsplit(str(value or ""))
        if url.scheme != "https" or url.hostname not in {"www.cardmarket.com", "cardmarket.com"}:
            return ""
        product = urllib.parse.parse_qs(url.query).get("idProduct", [""])[0]
        if re.fullmatch(r"/(?:en/)?Pokemon/Products/?", url.path) and re.fullmatch(r"[1-9]\d*", product):
            return urllib.parse.urlunsplit(url)
        if re.fullmatch(r"/en/Pokemon/Products/Singles/[^/]+/[^/]+/?", url.path):
            return urllib.parse.urlunsplit(url)
    except ValueError:
        pass
    return ""


def fetch_json(path: str):
    """Cache public catalog metadata for one day, with atomic writes."""
    file = CACHE / (hashlib.sha256(path.encode()).hexdigest() + ".json")
    with _lock:
        try:
            if time.time() - file.stat().st_mtime < 86400:
                return json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    request = urllib.request.Request(API + path, headers={"User-Agent": "CardPagesLocal/1.0", "Accept": "application/json"})
    try:
        with _slots, urllib.request.urlopen(request, timeout=10) as response:
            result = json.load(response)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise
    with _lock:
        CACHE.mkdir(parents=True, exist_ok=True)
        temp = file.with_suffix(".tmp")
        temp.write_text(json.dumps(result), encoding="utf-8")
        temp.replace(file)
    return result


def set_name(value: str) -> str:
    value = re.sub(r"^ex ", "", normalize(value))
    aliases = {"expedition base set": "expedition", "celebrations classic collection": "celebrations",
               "scarlet violet promos": "scarlet violet black star promos", "sword shield promos": "swsh black star promos",
               "sword shield black star promos": "swsh black star promos", "sun moon promos": "sm black star promos",
               "wizards promos": "wizards black star promos", "unseen forces unown collection": "unseen forces"}
    return aliases.get(value, value)


def variant_matches(wanted: str, variant: dict) -> bool:
    wanted = normalize(wanted).replace("first edition", "1st edition")
    kind = variant.get("type", "")
    size = variant.get("size", "standard")
    stamps = set(variant.get("stamp") or [])
    subtype = variant.get("subtype", "")
    foil = variant.get("foil", "")
    if wanted == "metal card":
        return kind == "metal" and size == "standard" and not stamps
    if wanted == "jumbo":
        return size == "jumbo" and not stamps and not subtype
    if size != "standard" or kind == "metal":
        return False
    if wanted in {"1st edition", "1st edition holo"}:
        return stamps == {"1st-edition"} and not subtype and kind in {"holo", "normal"}
    if wanted == "play pokemon":
        return stamps == {"player-rewards-program"}
    if wanted == "no symbol":
        return subtype == "missing-expansion-symbol" and not stamps
    if wanted == "expansion stamp":
        return stamps == {"set-logo"} and not subtype
    if stamps or subtype:
        return False
    if wanted in {"reverse holo", "master ball holo", "poke ball holo", "cosmos holo"}:
        expected = {"reverse holo": ("reverse", {"", "mirror"}), "master ball holo": ("reverse", {"masterball"}),
                    "poke ball holo": ("reverse", {"pokeball"}), "cosmos holo": ("holo", {"cosmos"})}[wanted]
        return kind == expected[0] and foil in expected[1]
    if wanted in {"holo", "holo rare"}:
        return kind == "holo" and foil in {"", "gold"}
    if wanted in {"standard", "normal", "non holo", ""}:
        return kind == "normal" and not foil
    return False


def variant_product(variant: dict) -> str:
    pid = (variant.get("thirdParty") or {}).get("cardmarket") or ((variant.get("pricing") or {}).get("cardmarket") or {}).get("idProduct")
    return str(pid) if re.fullmatch(r"[1-9]\d*", str(pid or "")) else ""


def select_product(card: dict, candidate: dict, japanese: bool = False) -> str:
    item = identity(card)
    if catalog_number(candidate.get("localId", "")) != catalog_number(item["number"]):
        return ""
    if not japanese:
        if normalize(candidate.get("name", "")) != normalize(item["name"]):
            return ""
        if set_name((candidate.get("set") or {}).get("name", "")) != set_name(item["set"]):
            return ""
    variants = candidate.get("variants_detailed") or []
    found = set()
    for variant in variants:
        if not variant_matches(item["variant"], variant):
            continue
        languages = variant.get("languages")
        if languages and ("ja" if japanese else "en") not in languages:
            continue
        pid = variant_product(variant)
        # Some upstream cards accidentally assign the metal ID to the base
        # holo as well. Never select that ID for a paper printing.
        if variant.get("type") != "metal" and any(v.get("type") == "metal" and variant_product(v) == pid for v in variants):
            continue
        if pid:
            found.add(pid)
    return found.pop() if len(found) == 1 else ""


def resolve_cardmarket(card: dict) -> dict:
    item = identity(card)
    query = " ".join(filter(None, [item["name"], item["number"].split("/")[0]]))
    result = {"status": "not_found", "url": "", "searchUrl": "https://www.cardmarket.com/en/Pokemon/Products/Search?" + urllib.parse.urlencode({"searchString": query})}
    explicit = product_url(card.get("cardmarketUrl") or (card.get("sources") or {}).get("cardmarket_url"))
    if explicit:
        return {**result, "status": "matched", "url": explicit}
    if not item["name"] or not item["number"]:
        return result
    try:
        candidates = []
        if item["lang"] == "ENG":
            briefs = fetch_json("en/cards?" + urllib.parse.urlencode({"name": item["name"]})) or []
            briefs = [b for b in briefs if normalize(b.get("name")) == normalize(item["name"]) and catalog_number(b.get("localId")) == catalog_number(item["number"])]
            if len(briefs) > 12:
                return result
            for brief in briefs:
                candidate = fetch_json("en/cards/" + urllib.parse.quote(brief["id"], safe=""))
                if candidate:
                    candidates.append(candidate)
        elif item["lang"] == "JP":
            # PokéCottage Japanese IDs include the official Japanese set code.
            match = re.fullmatch(r"(\d+)-jpn_([a-zA-Z0-9]+)-[^-]+-.+", str(card.get("id") or ""))
            if not match:
                return result
            candidate = fetch_json("ja/cards/" + urllib.parse.quote(match[2] + "-" + item["number"].split("/")[0], safe=""))
            if candidate and str((candidate.get("set") or {}).get("id", "")).lower() == match[2].lower() and int(match[1]) in (candidate.get("dexId") or []):
                candidates.append(candidate)
        else:
            return result
        ids = {pid for candidate in candidates if (pid := select_product(card, candidate, item["lang"] == "JP"))}
        if len(ids) == 1:
            params = {"idProduct": ids.pop(), "language": "7" if item["lang"] == "JP" else "1"}
            if "1st edition" in normalize(item["variant"]).replace("first edition", "1st edition"):
                params["isFirstEd"] = "Y"
            if normalize(item["variant"]) == "reverse holo":
                params["isReverseHolo"] = "Y"
            result.update(status="matched", url="https://www.cardmarket.com/en/Pokemon/Products?" + urllib.parse.urlencode(params))
    except (OSError, ValueError, TypeError, KeyError):
        result["status"] = "unavailable"
    return result
