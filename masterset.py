#!/usr/bin/env python3
"""Build a PokéCottage master-set page for every printing of a Pokémon."""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import prices as pricefeed
import market_links

HERE = Path(__file__).resolve().parent
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
POKEAPI_SPECIES = "https://pokeapi.co/api/v2/pokemon-species/{key}"
POKEAPI_POKEMON = "https://pokeapi.co/api/v2/pokemon/{key}"
DATA_URL = "https://pokecottagecdn.com/mastersets/data/{key}.json"
PAGE_URL = "https://pokecottage.com/pokemon-master-sets/{slug}"
EBAY_SOLD = "https://www.ebay.com/sch/i.html?_nkw={q}&LH_Sold=1&LH_Complete=1"
TCG_SEARCH = "https://www.tcgplayer.com/search/pokemon/product?q={q}"

REGION_FROM_LANG = {
    "ENG": "International",
    "EN": "International",
    "INTERNATIONAL": "International",
    "JP": "Japan",
    "JPN": "Japan",
    "JAPAN": "Japan",
    "CN": "China",
    "CHN": "China",
    "CHINA": "China",
    "CHINESE": "China",
}
LANG_FROM_REGION = {
    "International": "ENG",
    "Japan": "JP",
    "China": "CN",
}
LANG_LABEL_ORDER = ("ENG", "JP", "CN")


def http_get(url: str, timeout: int = 30) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def http_json(url: str, timeout: int = 30) -> dict:
    data = json.loads(http_get(url, timeout=timeout).decode("utf-8"))
    if not isinstance(data, dict):
        raise SystemExit(f"expected a JSON object from {url}")
    return data


def normalize_slug(name: str) -> str:
    text = (name or "").strip().lower()
    text = text.replace("♀", " f").replace("♂", " m")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.replace("’", "").replace("'", "").replace(".", " ").replace(":", " ")
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text


def pretty_name(slug: str, fallback: str) -> str:
    if not slug:
        return fallback.strip().title() or "Pokémon"
    return " ".join(part.capitalize() for part in slug.split("-"))


def pokeapi_species(key: str) -> tuple[int, str] | None:
    try:
        data = http_json(POKEAPI_SPECIES.format(key=urllib.parse.quote(key)))
    except (urllib.error.HTTPError, urllib.error.URLError, json.JSONDecodeError, TimeoutError):
        return None
    dex = data.get("id")
    slug = (data.get("name") or key).strip().lower()
    if not isinstance(dex, int):
        return None
    return dex, slug


def pokeapi_via_pokemon(key: str) -> tuple[int, str] | None:
    try:
        data = http_json(POKEAPI_POKEMON.format(key=urllib.parse.quote(key)))
    except (urllib.error.HTTPError, urllib.error.URLError, json.JSONDecodeError, TimeoutError):
        return None
    species = data.get("species") if isinstance(data.get("species"), dict) else {}
    species_url = str(species.get("url") or "")
    species_name = str(species.get("name") or "").strip().lower()
    match = re.search(r"/pokemon-species/(\d+)/?", species_url)
    if match:
        return int(match.group(1)), species_name or key
    if species_name:
        return pokeapi_species(species_name)
    return None


def parse_dex_key(raw: str) -> tuple[int, str] | None:
    text = raw.strip()
    if re.fullmatch(r"#?\d{1,4}", text):
        return int(text.lstrip("#")), ""
    match = re.fullmatch(r"#?(\d{1,4})-([a-z0-9-]+)", text, re.I)
    if match:
        return int(match.group(1)), match.group(2).lower()
    return None


def extract_page_key(html: str) -> str | None:
    patterns = (
        r'data-data-url="([^"]+)"',
        r'data-masterset(?:-key)?="([^"]+)"',
        r'data-inline-key="([^"]+)"',
        r"mastersets/data/([0-9]+-[a-z0-9-]+)\.json",
        r"mastersets/data/([0-9]+-[a-z0-9-]+)-data\.js",
    )
    for pattern in patterns:
        match = re.search(pattern, html, re.I)
        if not match:
            continue
        value = match.group(1)
        tail = value.rsplit("/", 1)[-1]
        tail = re.sub(r"(-data)?\.(json|js)$", "", tail, flags=re.I)
        if re.fullmatch(r"\d+-[a-z0-9-]+", tail, re.I):
            return tail.lower()
    return None


def resolve_pokemon(name: str) -> tuple[int, str, str]:
    """Return (dex number, slug, display name)."""
    raw = name.strip()
    parsed = parse_dex_key(raw)
    slug_guess = normalize_slug(raw)
    if parsed:
        dex, slug = parsed
        if not slug:
            info = pokeapi_species(str(dex))
            slug = info[1] if info else slug_guess
        display = pretty_name(slug, raw)
        return dex, slug, display

    for key in (slug_guess, raw.strip().lower()):
        if not key:
            continue
        info = pokeapi_species(key) or pokeapi_via_pokemon(key)
        if info:
            return info[0], info[1], pretty_name(info[1], raw)

    # Last resort: the PokéCottage page often carries the data-file key.
    if slug_guess:
        try:
            html = http_get(PAGE_URL.format(slug=slug_guess), timeout=20).decode("utf-8", "ignore")
            key = extract_page_key(html)
            if key:
                dex_s, slug = key.split("-", 1)
                return int(dex_s), slug, pretty_name(slug, raw)
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError):
            pass

    raise SystemExit(
        f"Could not resolve '{name}' to a National Dex number. "
        "PokéCottage master sets cover a subset of Pokémon only; One Piece is not covered."
    )


def fetch_masterset(dex: int, slug: str) -> tuple[dict, str]:
    keys = [f"{dex}-{slug}"]
    if slug.endswith("s"):
        keys.append(f"{dex}-{slug[:-1]}")
    last_err: Exception | None = None
    for key in keys:
        url = DATA_URL.format(key=key)
        try:
            return http_json(url), key
        except urllib.error.HTTPError as exc:
            last_err = exc
            if exc.code != 404:
                raise SystemExit(f"Failed to fetch {url}: HTTP {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise SystemExit(f"Failed to fetch {url}: {exc}") from exc

    # Probe the public page for an alternate data key.
    try:
        html = http_get(PAGE_URL.format(slug=slug), timeout=20).decode("utf-8", "ignore")
        alt = extract_page_key(html)
        if alt and alt not in keys:
            url = DATA_URL.format(key=alt)
            return http_json(url), alt
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        pass

    raise SystemExit(
        f"No PokéCottage master set for #{dex} {slug}. "
        "PokéCottage publishes data files for a subset of Pokémon (~416 species on the catalog), "
        "not the full National Dex. One Piece is not covered."
        + (f" Last error: {last_err}" if last_err else "")
    )


def parse_regions(spec: str) -> list[str]:
    regions: list[str] = []
    seen: set[str] = set()
    for part in (spec or "ENG,JP,CN").split(","):
        token = part.strip().upper()
        if not token:
            continue
        region = REGION_FROM_LANG.get(token)
        if not region:
            raise SystemExit(
                f"Unknown region '{part.strip()}'. Use ENG, JP, and/or CN."
            )
        if region not in seen:
            seen.add(region)
            regions.append(region)
    if not regions:
        raise SystemExit("Need at least one region.")
    return regions


def load_prices(path: Path | None) -> dict:
    if path is None:
        return {}
    if not path.is_file():
        raise SystemExit(f"prices file not found: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SystemExit("prices JSON must be an object mapping card id → price fields")
    return data


def search_terms(card: dict, lang: str) -> str:
    bits = [str(card.get("name") or "").strip()]
    number = str(card.get("displayCardNumber") or card.get("cardNumber") or "").strip()
    if number:
        bits.append(number)
    set_info = card.get("set") if isinstance(card.get("set"), dict) else {}
    set_name = str(set_info.get("name") or "").strip()
    if set_name:
        bits.append(set_name)
    variant = str(card.get("variant") or "").strip()
    if variant and variant.lower() != "standard":
        bits.append(variant)
    if lang == "JP":
        bits.append("japanese")
    elif lang == "CN":
        bits.append("chinese")
    return " ".join(x for x in bits if x)


def market_row(name: str, url: str, price: str = "", note: str = "") -> dict:
    return {
        "name": name,
        "price": price or "—",
        "note": note,
        "range": "",
        "url": url,
    }


def convert_card(raw: dict) -> dict:
    region = raw.get("region") or ""
    lang = LANG_FROM_REGION.get(region, "")
    set_info = raw.get("set") if isinstance(raw.get("set"), dict) else {}
    set_name = str(set_info.get("name") or "").strip()
    number = str(raw.get("displayCardNumber") or raw.get("cardNumber") or "").strip()
    set_label = " · ".join(x for x in (set_name, number) if x)
    variant = str(raw.get("variant") or "").strip()
    # PokéCottage has no official rarity code; use the variant, and append
    # a rarity only when one is actually present on the record.
    official = str(raw.get("rarity") or "").strip()
    if official and official.lower() != variant.lower():
        rarity = f"{variant} · {official}" if variant else official
    else:
        rarity = variant
    query = search_terms(raw, lang)
    qp = urllib.parse.quote_plus(query)
    pc_url = market_links.pc_product_url(raw.get("pricechartingUrl") or "")
    pc_note = "exact card page" if pc_url else "search"
    pc_url = pc_url or market_links.pc_search_url({**raw, "lang": lang})
    explicit_tcg = str(raw.get("tcgplayerUrl") or "").strip()
    tcg_url = explicit_tcg or TCG_SEARCH.format(q=qp)
    tcg_note = "product page" if explicit_tcg else "search"
    product_id = pricefeed.product_id_from_url(explicit_tcg)
    thumb = (
        str(raw.get("thumbnailUrl") or "").strip()
        or str(raw.get("imageUrl") or "").strip()
    )
    large = (
        str(raw.get("lightboxImageUrl") or "").strip()
        or str(raw.get("imageUrl") or "").strip()
        or thumb
    )
    released = str(raw.get("releaseDate") or set_info.get("releaseDate") or "").strip()
    card_id = str(raw.get("id") or "").strip()
    return {
        "id": card_id,
        "image": thumb,
        "image_large": large,
        "name": str(raw.get("name") or "Unknown").strip() or "Unknown",
        "lang": lang,
        "rarity": rarity,
        "variant": variant,
        "set": set_label,
        "released": released,
        "region": region,
        "set_name": set_name,
        "card_number": number,
        "product_id": product_id,
        "link": tcg_url,
        "markets": [
            market_row("TCGplayer", tcg_url, note=tcg_note),
            market_row("eBay sold", EBAY_SOLD.format(q=qp), note="search"),
            market_row("PriceCharting", pc_url, note=pc_note),
        ],
        "sources": {
            "tcgplayer_url": tcg_url,
            "ebay_sold_url": EBAY_SOLD.format(q=qp),
            "ebay_url": f"https://www.ebay.com/sch/i.html?_nkw={qp}",
            "pricecharting_url": pc_url,
        },
    }


def merge_prices(card: dict, prices: dict) -> dict:
    blob = prices.get(card.get("id") or "")
    if not isinstance(blob, dict):
        return card
    for key in ("headline", "headline_note", "try", "prices"):
        if key in blob and blob[key] not in (None, ""):
            card[key] = blob[key]
    extra = blob.get("markets")
    if isinstance(extra, list) and extra:
        merged: list[dict] = []
        seen: set[str] = set()
        for market in extra:
            if not isinstance(market, dict) or not market.get("name"):
                continue
            merged.append(market)
            seen.add(str(market["name"]).strip().lower())
        for market in card.get("markets") or []:
            name = str(market.get("name") or "").strip().lower()
            if name and name not in seen:
                merged.append(market)
        card["markets"] = merged
    return card


def lang_subtitle(langs: list[str]) -> str:
    ordered = [lang for lang in LANG_LABEL_ORDER if lang in langs]
    ordered.extend(lang for lang in langs if lang not in ordered)
    return "+".join(ordered)


def build_payload(data: dict, regions: list[str], prices: dict) -> dict:
    raw_cards = [c for c in (data.get("cards") or []) if isinstance(c, dict)]
    filtered = [c for c in raw_cards if (c.get("region") or "") in regions]
    if not filtered:
        raise SystemExit("No cards left after applying the region filter.")
    filtered.sort(
        key=lambda c: (
            str(c.get("releaseDate") or "") or "0000-00-00",
            str((c.get("set") or {}).get("name") or ""),
            str(c.get("displayCardNumber") or ""),
            str(c.get("variant") or ""),
        ),
        reverse=True,
    )
    cards = [convert_card(c) for c in filtered]
    summary = pricefeed.apply_auto_prices(cards)
    cards = [merge_prices(card, prices) for card in cards]
    unique_cards = len({c.get("cardId") or c.get("id") for c in filtered})
    variants = len(cards)
    pokemon = data.get("pokemon") if isinstance(data.get("pokemon"), dict) else {}
    display = str(pokemon.get("name") or cards[0]["name"]).strip()
    langs = []
    for region in regions:
        lang = LANG_FROM_REGION.get(region)
        if lang and any(c.get("region") == region for c in filtered):
            langs.append(lang)
    slug = str(pokemon.get("slug") or normalize_slug(display))
    subtitle_parts = [
        f"{unique_cards} card" + ("" if unique_cards == 1 else "s"),
        f"{variants} variant" + ("" if variants == 1 else "s"),
    ]
    lang_bit = lang_subtitle(langs)
    if lang_bit:
        subtitle_parts.append(lang_bit)
    return {
        "mode": "masterset",
        "sort": "newest",
        "title": f"{display} · Master Set",
        "subtitle": " · ".join(subtitle_parts),
        "footer": pricefeed.footer_line(summary),
        "source_url": PAGE_URL.format(slug=slug),
        "cards": cards,
    }


def render_out(input_path: Path, out_dir: Path) -> None:
    cmd = [sys.executable, str(HERE / "render.py"), str(input_path), str(out_dir)]
    import subprocess

    raise SystemExit(subprocess.call(cmd))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Render every printing of a Pokémon as a cardgrid master set."
    )
    parser.add_argument("name", help="Pokémon name or National Dex number")
    parser.add_argument("out_dir", help="Output directory (grid.html, grid.jpg, input.json)")
    parser.add_argument(
        "--regions",
        default="ENG,JP,CN",
        help="Comma-separated languages to include: ENG,JP,CN (default: all three)",
    )
    parser.add_argument(
        "--prices",
        default=None,
        help="Optional JSON mapping PokéCottage card id → {headline, try, prices, markets}",
    )
    args = parser.parse_args()
    out_dir = Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    regions = parse_regions(args.regions)
    prices = load_prices(Path(args.prices).expanduser().resolve() if args.prices else None)

    dex, slug, _ = resolve_pokemon(args.name)
    data, key = fetch_masterset(dex, slug)
    payload = build_payload(data, regions, prices)
    input_path = out_dir / "input.json"
    input_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )
    print(input_path)
    print(f"{len(payload['cards'])} variants from {key}", file=sys.stderr)
    priced = sum(1 for c in payload["cards"] if c.get("headline"))
    print(f"priced {priced}/{len(payload['cards'])}", file=sys.stderr)
    render_out(input_path, out_dir)


if __name__ == "__main__":
    main()
