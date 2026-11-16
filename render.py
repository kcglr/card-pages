#!/usr/bin/env python3
"""Render a TCG price answer as a self-contained, interactive HTML page plus previews."""

from __future__ import annotations

import base64
import hashlib
import html
import io
import json
import mimetypes
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import market_links

HERE = Path(__file__).resolve().parent
VENV_PY = HERE / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
MAX_IMAGE_BYTES = 15 * 1024 * 1024
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
VIEWPORT_WIDTH = 1080
DEVICE_SCALE = 2
THUMB_WIDTH = 240
THUMB_QUALITY = 75
PANEL_WIDTH = 500
PANEL_QUALITY = 75
# For large pages (master sets), shrink thumbs and skip a second panel image
# so ~180 cards stay under about 6 MB.
LARGE_SET_MIN = 25
COMPACT_THUMB_WIDTH = 180
COMPACT_THUMB_QUALITY = 72
CACHE_DIR = HERE / "cache" / "images"
LANG_ORDER = {"ENG": 0, "JP": 1, "CN": 2}

# Rare-tag tint families. Unknown rarities get the default chip.
RARITY_CLASS = {
    "manga": "manga",
    "sp": "sp",
    "aa": "aa",
    "alt": "aa",
    "alt art": "aa",
    "alternate art": "aa",
    "leader parallel": "aa",
    "parallel": "aa",
    "full art": "aa",
    "sir": "sp",
    "sar": "sp",
    "tr": "sp",
    "sec": "sp",
    "sa": "sp",
    "sr": "sp",
    "chr": "aa",
    "ir": "aa",
    "ar": "aa",
}

MARKET_NAMES = {
    "pc": "PriceCharting",
    "pricecharting": "PriceCharting",
    "cm": "Cardmarket",
    "cardmarket": "Cardmarket",
    "tcg": "TCGplayer",
    "tcgplayer": "TCGplayer",
    "ebay list": "eBay listings",
    "ebay listings": "eBay listings",
    "ebay sold": "eBay sold",
    "ebay": "eBay sold",
    "jp market": "JP market",
    "jp": "JP market",
    "collectr": "Collectr",
}


def ensure_runtime() -> None:
    """Re-exec inside the local venv, creating it and installing deps if needed."""
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
        from PIL import Image  # noqa: F401

        return
    except ImportError:
        pass

    if not VENV_PY.exists():
        subprocess.check_call([sys.executable, "-m", "venv", str(HERE / ".venv")])
    subprocess.check_call([
        str(VENV_PY), "-m", "pip", "install", "-r", str(HERE / "requirements.txt")
    ])
    # A subprocess also works with Windows virtual-environment redirectors.
    raise SystemExit(subprocess.call([str(VENV_PY), *sys.argv]))


def chrome_available() -> bool:
    if os.name == "nt":
        return any(
            (Path(root) / "Google/Chrome/Application/chrome.exe").is_file()
            for root in (os.environ.get("PROGRAMFILES"), os.environ.get("PROGRAMFILES(X86)"), os.environ.get("LOCALAPPDATA"))
            if root
        )
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        if any(
            (Path(p) / name).exists()
            for p in os.environ.get("PATH", "/usr/bin").split(os.pathsep)
        ):
            return True
    return Path("/usr/bin/google-chrome").exists()


def load_json(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise SystemExit("input JSON must be an object")
    if not isinstance(data.get("cards"), list):
        raise SystemExit("input JSON must have a 'cards' array")
    for card in data["cards"]:
        if not isinstance(card, dict):
            continue
        for key in ("image", "image_large", "panel_image"):
            value = card.get(key)
            if isinstance(value, str) and value and not value.startswith(("http://", "https://", "file://")):
                image_path = Path(value).expanduser()
                if not image_path.is_absolute():
                    card[key] = str((path.parent / image_path).resolve())
    return data


def guess_mime(name: str, default: str = "image/jpeg") -> str:
    mime, _ = mimetypes.guess_type(name)
    if mime:
        return mime
    ext = Path(name).suffix.lower()
    return {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
        ".gif": "image/gif",
        ".svg": "image/svg+xml",
    }.get(ext, default)


def cache_path_for(url: str) -> Path:
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:40]
    suffix = Path(urllib.parse.urlparse(url).path).suffix.lower()
    if suffix not in {".jpg", ".jpeg", ".png", ".webp", ".gif"}:
        suffix = ".img"
    return CACHE_DIR / f"{digest}{suffix}"


def _download_image(url: str) -> tuple[bytes, str] | None:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
            "Referer": "https://pokecottage.com/",
        },
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        data = resp.read(MAX_IMAGE_BYTES + 1)
        if len(data) > MAX_IMAGE_BYTES:
            print(f"warning: image too large, skipped: {url}", file=sys.stderr)
            return None
        mime = resp.headers.get_content_type() or guess_mime(url)
        if mime == "application/octet-stream":
            mime = guess_mime(url)
        return data, mime


def _store_cache(url: str, data: bytes) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    dest = cache_path_for(url)
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(dest)


def prefetch_remote_images(urls: list[str], workers: int = 16) -> None:
    """Download remote images into the project's cache/images directory."""
    pending: list[str] = []
    seen: set[str] = set()
    for url in urls:
        src = (url or "").strip()
        if not src.startswith(("http://", "https://")) or src in seen:
            continue
        seen.add(src)
        if cache_path_for(src).is_file():
            continue
        pending.append(src)
    if not pending:
        return
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    def fetch(url: str) -> None:
        last_exc: Exception | None = None
        for attempt in range(4):
            try:
                got = _download_image(url)
                if got:
                    _store_cache(url, got[0])
                    return
                last_exc = RuntimeError("empty response")
            except (urllib.error.URLError, OSError, TimeoutError, ValueError) as exc:
                last_exc = exc
            if attempt < 3:
                import time
                time.sleep(0.4 * (attempt + 1))
        print(f"warning: could not load image {url}: {last_exc}", file=sys.stderr)

    with ThreadPoolExecutor(max_workers=max(1, min(workers, len(pending)))) as pool:
        futs = [pool.submit(fetch, url) for url in pending]
        for fut in as_completed(futs):
            fut.result()


def image_settings(n: int) -> dict:
    if n >= LARGE_SET_MIN:
        return {
            "thumb_width": COMPACT_THUMB_WIDTH,
            "thumb_quality": COMPACT_THUMB_QUALITY,
            "panel_width": COMPACT_THUMB_WIDTH,
            "panel_quality": COMPACT_THUMB_QUALITY,
            "shared": True,
        }
    return {
        "thumb_width": THUMB_WIDTH,
        "thumb_quality": THUMB_QUALITY,
        "panel_width": PANEL_WIDTH,
        "panel_quality": PANEL_QUALITY,
        "shared": False,
    }


def read_image(src: str | None) -> tuple[bytes, str] | None:
    if not src or not str(src).strip():
        return None
    src = str(src).strip()
    if src in _raw_image_cache:
        return _raw_image_cache[src]
    try:
        if src.startswith(("http://", "https://")):
            cached = cache_path_for(src)
            if cached.is_file():
                data = cached.read_bytes()
                if len(data) > MAX_IMAGE_BYTES:
                    print(f"warning: image too large, skipped: {src}", file=sys.stderr)
                    _raw_image_cache[src] = None
                    return None
                result = (data, guess_mime(cached.name, guess_mime(src)))
                _raw_image_cache[src] = result
                return result
            got = _download_image(src)
            if not got:
                _raw_image_cache[src] = None
                return None
            _store_cache(src, got[0])
            _raw_image_cache[src] = got
            return got
        path = Path(src).expanduser()
        if src.startswith("file://"):
            path = Path(src[7:])
        if not path.is_file():
            print(f"warning: image not found: {src}", file=sys.stderr)
            _raw_image_cache[src] = None
            return None
        data = path.read_bytes()
        if len(data) > MAX_IMAGE_BYTES:
            print(f"warning: image too large, skipped: {src}", file=sys.stderr)
            _raw_image_cache[src] = None
            return None
        result = (data, guess_mime(path.name))
        _raw_image_cache[src] = result
        return result
    except (urllib.error.URLError, OSError, ValueError) as exc:
        print(f"warning: could not load image {src}: {exc}", file=sys.stderr)
        _raw_image_cache[src] = None
        return None


_raw_image_cache: dict[str, tuple[bytes, str] | None] = {}
_embed_cache: dict[tuple, str | None] = {}


def embed_image(src: str | None, width: int = THUMB_WIDTH, quality: int = THUMB_QUALITY) -> str | None:
    """Downscale to a JPEG data URI (tile thumbs ~240px, panel ~500px)."""
    if not src or not str(src).strip():
        return None
    key = (str(src).strip(), int(width), int(quality))
    if key in _embed_cache:
        return _embed_cache[key]
    got = read_image(src)
    if not got:
        _embed_cache[key] = None
        return None
    data, _mime = got
    try:
        from PIL import Image

        im = Image.open(io.BytesIO(data))
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGB", im.size, (255, 255, 255))
            bg.paste(im, mask=im.split()[-1])
            im = bg
        else:
            im = im.convert("RGB")
        w, h = im.size
        if w > width and width > 0:
            im = im.resize((width, max(1, round(h * width / w))), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=quality, optimize=True, subsampling=2)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        uri = f"data:image/jpeg;base64,{b64}"
        _embed_cache[key] = uri
        return uri
    except Exception as exc:
        print(f"warning: could not downscale image {src}: {exc}", file=sys.stderr)
        b64 = base64.b64encode(data).decode("ascii")
        uri = f"data:{_mime};base64,{b64}"
        _embed_cache[key] = uri
        return uri


def rarity_class(rarity: str) -> str:
    key = (rarity or "").strip().lower()
    if key in RARITY_CLASS:
        return RARITY_CLASS[key]
    first = key.split()[0] if key else ""
    return RARITY_CLASS.get(first, "")


def esc(value: object) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def parse_price(value: object) -> float | None:
    if value is None:
        return None
    raw = str(value).strip()
    if not raw or raw == "—":
        return None
    cleaned = re.sub(r"[^0-9.,-]", "", raw)
    if not cleaned or cleaned in {".", ",", "-", "-.", ".-"}:
        return None
    if "," in cleaned and "." in cleaned:
        cleaned = cleaned.replace(",", "")
    elif "," in cleaned and "." not in cleaned:
        # Treat comma as thousands (our inputs use $1,970 / €2,252).
        cleaned = cleaned.replace(",", "")
    try:
        return float(cleaned)
    except ValueError:
        return None


def sort_key(card: dict) -> float | None:
    n = parse_price(card.get("headline"))
    if n is not None:
        return n
    for pair in card.get("prices") or []:
        if isinstance(pair, (list, tuple)) and len(pair) >= 2:
            n = parse_price(pair[1])
            if n is not None:
                return n
    for market in card.get("markets") or []:
        if isinstance(market, dict):
            n = parse_price(market.get("price"))
            if n is not None:
                return n
    return None


def set_code(card: dict) -> str:
    set_name = (card.get("set") or "").strip()
    if "·" in set_name:
        return set_name.split("·")[-1].strip()
    return set_name


def game_kind(page_title: str, card: dict) -> str:
    blob = " ".join(
        [
            page_title,
            str(card.get("link") or ""),
            str(card.get("set") or ""),
            str((card.get("sources") or {}).get("pricecharting_url") or ""),
        ]
    ).lower()
    if "one-piece" in blob or "one piece" in blob:
        return "onepiece"
    return "pokemon"


def inferred_urls(card: dict, page_title: str = "") -> dict[str, str]:
    name = (card.get("name") or "").strip()
    num = set_code(card)
    query = market_links.search_terms(card)
    qp = urllib.parse.quote_plus(query)
    short_q = urllib.parse.quote_plus(" ".join(x for x in (name, num) if x))
    cm_q = urllib.parse.quote_plus(" ".join(x for x in (name, num.split("/")[0]) if x))
    kind = game_kind(page_title, card)
    if kind == "onepiece":
        cm = f"https://www.cardmarket.com/en/OnePiece/Products/Search?searchString={cm_q}"
        tcg = f"https://www.tcgplayer.com/search/one-piece-card-game/product?q={short_q}"
    else:
        cm = f"https://www.cardmarket.com/en/Pokemon/Products/Search?searchString={cm_q}"
        tcg = f"https://www.tcgplayer.com/search/pokemon/product?q={short_q}"
    return {
        "ebay_sold_url": f"https://www.ebay.com/sch/i.html?_nkw={qp}&LH_Sold=1&LH_Complete=1",
        "ebay_url": f"https://www.ebay.com/sch/i.html?_nkw={qp}",
        "cardmarket_url": cm,
        "tcgplayer_url": tcg,
        "pricecharting_url": market_links.pc_search_url(card),
    }


def sources_of(card: dict, page_title: str = "") -> dict[str, str]:
    src = inferred_urls(card, page_title)
    explicit = card.get("sources") if isinstance(card.get("sources"), dict) else {}
    for key, value in explicit.items():
        if value:
            src[str(key)] = str(value)
    if card.get("ebay_url"):
        src["ebay_url"] = str(card["ebay_url"])
    link = (card.get("link") or "").strip()
    if link:
        src.setdefault("link", link)
        if market_links.pc_product_url(link) and not explicit.get("pricecharting_url"):
            src["pricecharting_url"] = link
        elif not explicit.get("tcgplayer_url") and (price_id := re.search(r"^https://(?:www\.)?tcgplayer\.com/product/(\d+)(?:/|$|\?)", link)):
            src["tcgplayer_url"] = f"https://www.tcgplayer.com/product/{price_id.group(1)}"
    product_id = str(card.get("product_id") or card.get("productId") or "")
    if product_id.isdigit():
        src["tcgplayer_url"] = f"https://www.tcgplayer.com/product/{product_id}"
    return src


def normalize_market_name(label: object) -> str:
    raw = ("" if label is None else str(label)).strip()
    return MARKET_NAMES.get(raw.lower(), raw or "Market")


def url_for_market(name: str, sources: dict[str, str]) -> str:
    key = name.lower()
    if "pricecharting" in key:
        return sources.get("pricecharting_url") or ""
    if "cardmarket" in key:
        return sources.get("cardmarket_url") or ""
    if "listing" in key:
        return sources.get("ebay_list_url") or sources.get("ebay_url") or ""
    if "ebay" in key:
        return sources.get("ebay_sold_url") or sources.get("ebay_url") or ""
    if "tcg" in key:
        return sources.get("tcgplayer_url") or ""
    if "collectr" in key:
        return sources.get("collectr_url") or ""
    if "jp" in key:
        return sources.get("jp_url") or sources.get("pricecharting_url") or ""
    if "psa" in key or "bgs" in key or "cgc" in key:
        return sources.get("pricecharting_url") or sources.get("link") or ""
    return ""


def markets_of(card: dict, page_title: str = "") -> list[dict]:
    sources = sources_of(card, page_title)
    raw_markets = card.get("markets")
    if isinstance(raw_markets, list) and raw_markets:
        out = []
        for market in raw_markets:
            if not isinstance(market, dict) or not market.get("name"):
                continue
            name = str(market["name"]).strip()
            url = (market.get("url") or url_for_market(name, sources) or "").strip()
            out.append(
                {
                    "name": name,
                    "price": market.get("price") or "—",
                    "note": market.get("note") or "",
                    "range": market.get("range") or "",
                    "url": url,
                }
            )
        if out:
            return out

    out: list[dict] = []
    seen: set[str] = set()
    headline = (card.get("headline") or "").strip()
    note = (card.get("headline_note") or "").strip()
    if headline:
        if "pricecharting" in note.lower() or note.lower() in {"pc"}:
            name = "PriceCharting"
        else:
            name = "eBay sold"
        out.append(
            {
                "name": name,
                "price": headline,
                "note": note,
                "range": "",
                "url": url_for_market(name, sources),
            }
        )
        seen.add(name.lower())

    for pair in card.get("prices") or []:
        if not isinstance(pair, (list, tuple)) or len(pair) < 2:
            continue
        name = normalize_market_name(pair[0])
        if name.lower() in seen:
            continue
        url = str(pair[2]).strip() if len(pair) > 2 and pair[2] else url_for_market(name, sources)
        out.append(
            {
                "name": name,
                "price": pair[1] if pair[1] not in (None, "") else "—",
                "note": "",
                "range": "",
                "url": url or "",
            }
        )
        seen.add(name.lower())
    return out


def render_price_line(card: dict) -> str:
    """The compact 'PC $410 · eBay $460' line from the card's `prices` pairs."""
    pairs = [p for p in card.get("prices") or [] if isinstance(p, (list, tuple)) and len(p) >= 2]
    dot = '<span class="dot"> · </span>'
    bits = [f'<span class="pair">{dot if i else ""}<span class="lab">{esc(str(label))}</span> {esc(str(value))}</span>'
            for i, (label, value, *_) in enumerate(pairs)]
    return f'<p class="others">{"".join(bits)}</p>' if bits else ""


def render_inline_markets(markets: list[dict]) -> str:
    if not markets:
        return ""
    rows = []
    for market in markets:
        name = esc(market["name"])
        price = esc(market["price"])
        if market.get("url"):
            name_html = (
                f'<a href="{esc(market["url"])}" target="_blank" '
                f'rel="noopener noreferrer">{name}</a>'
            )
        else:
            name_html = name
        meta = []
        if market.get("note"):
            meta.append(esc(market["note"]))
        if market.get("range"):
            meta.append(esc(market["range"]))
        meta_html = f'<span class="im-meta">{" · ".join(meta)}</span>' if meta else ""
        rows.append(
            f'<div class="im-row"><span class="im-name">{name_html}</span>'
            f'<span class="im-price">{price}</span>{meta_html}</div>'
        )
    return f'<div class="inline-markets">{"".join(rows)}</div>'


def has_price(card: dict) -> bool:
    return sort_key(card) is not None


def released_of(card: dict) -> str:
    return str(card.get("released") or card.get("releaseDate") or "").strip()


def variant_of(card: dict) -> str:
    return str(card.get("variant") or card.get("rarity") or "").strip()


def is_reverse_holo(card: dict) -> bool:
    text = variant_of(card).lower()
    return "reverse" in text and "holo" in text


def render_tile(
    card: dict,
    index: int,
    page_title: str,
    single: bool,
    thumb_width: int = THUMB_WIDTH,
    thumb_quality: int = THUMB_QUALITY,
) -> str:
    name = esc(card.get("name") or "Unknown")
    lang = (card.get("lang") or "").strip().upper()
    lang_html = f'<span class="lang">({esc(lang)})</span>' if lang else ""
    rarity = (card.get("rarity") or "").strip()
    rarity_html = ""
    if rarity:
        rclass = rarity_class(rarity)
        cls = f"rarity {rclass}".strip()
        rarity_html = f'<span class="{cls}">{esc(rarity)}</span>'

    priced = has_price(card)
    if priced:
        headline = esc(card.get("headline") or "—")
        headline_cls = "headline"
        note = (card.get("headline_note") or "").strip()
        try_amt = (card.get("try") or "").strip()
        note_html = f'<span class="headline-note">{esc(note)}</span>' if note else ""
        try_html = f'<span class="try">{esc(try_amt)}</span>' if try_amt else ""
        side = "".join(x for x in (note_html, try_html) if x)
        side_html = f'<div class="side">{side}</div>' if side else ""
    else:
        headline = "tap for links"
        headline_cls = "headline is-links"
        side_html = ""

    markets = markets_of(card, page_title)
    if single:
        extras = render_inline_markets(markets)
    elif priced:
        extras = render_price_line(card)
    else:
        extras = ""

    set_name = (card.get("set") or "").strip()
    set_html = f'<p class="set">{esc(set_name)}</p>' if set_name else ""

    uri = embed_image(card.get("image"), width=thumb_width, quality=thumb_quality)
    if uri:
        alt = f'{card.get("name") or "card"} {lang}'.strip()
        art = f'<div class="art"><img src="{uri}" alt="{esc(alt)}"></div>'
    else:
        art = '<div class="art"><div class="placeholder">no img</div></div>'

    price_val = sort_key(card)
    price_attr = "" if price_val is None else f"{price_val:.4f}"
    variant = variant_of(card)
    released = released_of(card)
    search = " ".join(
        str(x)
        for x in (
            card.get("name") or "",
            lang,
            rarity,
            variant,
            set_name,
            card.get("id") or "",
        )
        if x
    ).lower()

    inner = f"""
      {art}
      <div class="info">
        <div class="meta">
          <div class="name"><span class="name-text">{name}</span>{lang_html}</div>
          {rarity_html}
        </div>
        <div class="price-row">
          <div class="{headline_cls}">{headline}</div>
          {side_html}
        </div>
        {extras}
        {set_html}
      </div>
    """
    return (
        f'<article class="tile" role="button" tabindex="0" '
        f'data-idx="{index}" data-lang="{esc(lang)}" data-rarity="{esc(rarity)}" '
        f'data-variant="{esc(variant)}" data-released="{esc(released)}" '
        f'data-search="{esc(search)}" '
        f'data-name="{esc((card.get("name") or "").lower())}" '
        f'data-set="{esc((card.get("set") or "").lower())}" '
        f'data-price="{esc(price_attr)}">{inner}</article>'
    )


def unique_values(cards: list[dict], key: str) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for card in cards:
        if key == "variant":
            value = variant_of(card)
        else:
            value = (card.get(key) or "").strip()
        if key == "lang":
            value = value.upper()
        if value and value not in seen:
            seen.add(value)
            out.append(value)
    if key == "lang":
        out.sort(key=lambda lang: (LANG_ORDER.get(lang, 9), lang))
    return out


def render_toolbar(cards: list[dict], default_sort: str | None = None) -> str:
    langs = unique_values(cards, "lang")
    rarities = unique_values(cards, "rarity")
    variants = unique_values(cards, "variant")
    total = len(cards)
    has_dates = any(released_of(card) for card in cards)
    has_reverse = any(is_reverse_holo(card) for card in cards)
    has_explicit_variant = any((card.get("variant") or "").strip() for card in cards)
    # Long rarity lists (master sets use the variant as the rarity) become a
    # compact select instead of a wrapping row of chips.
    use_variant_select = has_explicit_variant or len(rarities) > 8
    variant_options = variants if has_explicit_variant or len(rarities) > 8 else []
    show_rarity_chips = bool(rarities) and not use_variant_select
    show_search = total > 12

    lang_chips = '<button type="button" class="chip is-on" data-filter="lang" data-value="" aria-pressed="true">All</button>'
    for lang in langs:
        lang_chips += (
            f'<button type="button" class="chip" data-filter="lang" '
            f'data-value="{esc(lang)}" aria-pressed="false">{esc(lang)}</button>'
        )
    if has_reverse:
        lang_chips += (
            '<button type="button" class="chip" data-filter="hide-reverse" '
            'data-value="1" aria-pressed="false">Hide Reverse Holo</button>'
        )
    lang_html = f'<div class="chips" role="group" aria-label="Language">{lang_chips}</div>' if langs or has_reverse else ""
    rarity_html = ""
    if show_rarity_chips:
        bits = []
        for rarity in rarities:
            rclass = rarity_class(rarity)
            bits.append(
                f'<button type="button" class="chip rarity-chip {rclass}" data-filter="rarity" '
                f'data-value="{esc(rarity)}" aria-pressed="false">{esc(rarity)}</button>'
            )
        rarity_html = f'<div class="chips" role="group" aria-label="Rarity">{"".join(bits)}</div>'

    sort_mode = (default_sort or "").strip().lower()
    if sort_mode in {"newest", "released-desc"}:
        sort_mode = "newest"
    elif sort_mode in {"oldest", "released-asc"}:
        sort_mode = "oldest"
    elif sort_mode in {"price-asc", "price-desc", "name", "set"}:
        pass
    else:
        sort_mode = "newest" if has_dates and not any(has_price(c) for c in cards) else "price-desc"
    if sort_mode in {"newest", "oldest"} and not has_dates:
        sort_mode = "price-desc"

    def sort_option(value: str, label: str) -> str:
        selected = " selected" if value == sort_mode else ""
        return f'<option value="{value}"{selected}>{label}</option>'

    sort_options = [
        sort_option("price-desc", "Price high→low"),
        sort_option("price-asc", "Price low→high"),
        sort_option("name", "Name"),
        sort_option("set", "Set"),
    ]
    if has_dates:
        sort_options = [
            sort_option("newest", "Newest"),
            sort_option("oldest", "Oldest"),
            *sort_options,
        ]

    variant_html = ""
    if use_variant_select and variant_options:
        opts = ['<option value="" selected>All variants</option>']
        for variant in variant_options:
            opts.append(f'<option value="{esc(variant)}">{esc(variant)}</option>')
        variant_html = (
            '<label class="variant-wrap">'
            '<span class="sr-only">Variant</span>'
            f'<select id="variant" aria-label="Variant">{"".join(opts)}</select>'
            "</label>"
        )

    search_html = ""
    if show_search:
        search_html = (
            '<label class="search-wrap"><span class="sr-only">Search</span>'
            '<input id="search" type="search" placeholder="Search" '
            'autocomplete="off" spellcheck="false"></label>'
        )

    count_label = f"{total} card" if total == 1 else f"{total} cards"
    # Hide sort/filters on a single-card page — nothing to filter.
    if total <= 1:
        return ""
    return f"""
    <div class="toolbar" id="toolbar">
      <div class="toolbar-row">
        <label class="sort-wrap">
          <span class="sr-only">Sort</span>
          <select id="sort" aria-label="Sort">
            {"".join(sort_options)}
          </select>
        </label>
        {variant_html}
        {search_html}
        <div class="count" id="count">{esc(count_label)}</div>
      </div>
      <div class="toolbar-row wraps">
        {lang_html}
        {rarity_html}
      </div>
    </div>
    """


JS = r"""
(function () {
  var grid = document.getElementById("grid");
  if (!grid) return;
  var tiles = Array.prototype.slice.call(grid.querySelectorAll(".tile"));
  var sortEl = document.getElementById("sort");
  var countEl = document.getElementById("count");
  var emptyEl = document.getElementById("empty");
  var overlay = document.getElementById("overlay");
  var dataEl = document.getElementById("card-data");
  var cards = [];
  try { cards = JSON.parse(dataEl && dataEl.textContent || "[]"); } catch (e) { cards = []; }

  var lang = "";
  var rarities = {};
  var hideReverse = false;
  var variant = "";
  var query = "";
  var variantEl = document.getElementById("variant");
  var searchEl = document.getElementById("search");

  function visibleCount() {
    return tiles.filter(function (t) { return !t.classList.contains("is-hidden"); }).length;
  }
  function updateCount() {
    if (!countEl) return;
    var n = visibleCount();
    var total = tiles.length;
    var label = n + (n === 1 ? " card" : " cards");
    if (n !== total) label = n + " of " + total;
    countEl.textContent = label;
    if (emptyEl) emptyEl.classList.toggle("is-on", n === 0);
  }
  function applyFilters() {
    var rarityOn = Object.keys(rarities).filter(function (k) { return rarities[k]; });
    var q = (query || "").trim().toLowerCase();
    tiles.forEach(function (tile) {
      var okLang = !lang || tile.getAttribute("data-lang") === lang;
      var r = tile.getAttribute("data-rarity") || "";
      var okR = rarityOn.length === 0 || rarityOn.indexOf(r) !== -1;
      var v = tile.getAttribute("data-variant") || r || "";
      var vl = v.toLowerCase();
      var okRev = !hideReverse || vl.indexOf("reverse") === -1 || vl.indexOf("holo") === -1;
      var okVar = !variant || v === variant || r === variant;
      var hay = tile.getAttribute("data-search") || [
        tile.getAttribute("data-name") || "",
        tile.getAttribute("data-set") || "",
        r, v,
        tile.getAttribute("data-lang") || ""
      ].join(" ");
      var okQ = !q || hay.indexOf(q) !== -1;
      tile.classList.toggle("is-hidden", !(okLang && okR && okRev && okVar && okQ));
    });
    updateCount();
  }
  function priceOf(tile) {
    var v = tile.getAttribute("data-price");
    return v === "" || v == null ? null : parseFloat(v);
  }
  function applySort() {
    if (!sortEl) return;
    var mode = sortEl.value;
    var ordered = tiles.slice().sort(function (a, b) {
      if (mode === "name") {
        return (a.getAttribute("data-name") || "").localeCompare(b.getAttribute("data-name") || "")
          || (a.getAttribute("data-set") || "").localeCompare(b.getAttribute("data-set") || "");
      }
      if (mode === "set") {
        return (a.getAttribute("data-set") || "").localeCompare(b.getAttribute("data-set") || "")
          || (a.getAttribute("data-name") || "").localeCompare(b.getAttribute("data-name") || "");
      }
      if (mode === "newest" || mode === "oldest") {
        var da = a.getAttribute("data-released") || "";
        var db = b.getAttribute("data-released") || "";
        if (!da && !db) return 0;
        if (!da) return 1;
        if (!db) return -1;
        if (da === db) {
          return (a.getAttribute("data-set") || "").localeCompare(b.getAttribute("data-set") || "");
        }
        return mode === "newest" ? (da < db ? 1 : -1) : (da < db ? -1 : 1);
      }
      var pa = priceOf(a), pb = priceOf(b);
      var aMissing = pa == null, bMissing = pb == null;
      if (aMissing && bMissing) return 0;
      if (aMissing) return 1;
      if (bMissing) return -1;
      return mode === "price-asc" ? pa - pb : pb - pa;
    });
    ordered.forEach(function (tile) { grid.appendChild(tile); });
  }

  document.querySelectorAll(".chip").forEach(function (chip) {
    chip.addEventListener("click", function () {
      var kind = chip.getAttribute("data-filter");
      var value = chip.getAttribute("data-value") || "";
      if (kind === "lang") {
        lang = value;
        document.querySelectorAll('.chip[data-filter="lang"]').forEach(function (c) {
          var on = c === chip;
          c.classList.toggle("is-on", on);
          c.setAttribute("aria-pressed", on ? "true" : "false");
        });
      } else if (kind === "rarity") {
        var on = !chip.classList.contains("is-on");
        chip.classList.toggle("is-on", on);
        chip.setAttribute("aria-pressed", on ? "true" : "false");
        rarities[value] = on;
      } else if (kind === "hide-reverse") {
        hideReverse = !hideReverse;
        chip.classList.toggle("is-on", hideReverse);
        chip.setAttribute("aria-pressed", hideReverse ? "true" : "false");
      }
      applyFilters();
    });
  });
  if (sortEl) sortEl.addEventListener("change", applySort);
  if (variantEl) variantEl.addEventListener("change", function () {
    variant = variantEl.value || "";
    applyFilters();
  });
  if (searchEl) {
    searchEl.addEventListener("input", function () {
      query = searchEl.value || "";
      applyFilters();
    });
  }
  applySort();
  applyFilters();

  function fillSheet(card) {
    var title = document.getElementById("sheet-title");
    var art = document.getElementById("sheet-art");
    var setEl = document.getElementById("sheet-set");
    var tryEl = document.getElementById("sheet-try");
    var rarityEl = document.getElementById("sheet-rarity");
    var marketsEl = document.getElementById("sheet-markets");
    var linksEl = document.getElementById("sheet-links");
    var lang = (card.lang || "").toUpperCase();
    title.innerHTML = escapeHtml(card.name || "Card")
      + (lang ? ' <span class="lang">(' + escapeHtml(lang) + ")</span>" : "");
    var r = (card.rarity || "").trim();
    rarityEl.hidden = !r;
    rarityEl.className = "rarity " + (card.rarityClass || "");
    rarityEl.textContent = r;
    setEl.textContent = card.set || "";
    setEl.hidden = !card.set;
    tryEl.textContent = card.try || "";
    tryEl.hidden = !card.try;
    var tile = document.querySelector('.tile[data-idx="' + (card.idx != null ? card.idx : "") + '"]');
    var src = card.image || (tile && tile.querySelector(".art img") && tile.querySelector(".art img").getAttribute("src")) || "";
    if (src) {
      art.classList.remove("is-empty");
      art.innerHTML = '<img src="' + src + '" alt="">';
    } else {
      art.classList.add("is-empty");
      art.innerHTML = "";
    }
    marketsEl.innerHTML = (card.markets || []).map(function (m) {
      var body =
        '<span class="market-name">' + escapeHtml(m.name)
        + (m.url ? '<span class="market-go">↗</span>' : "")
        + "</span>"
        + '<span class="market-price">' + escapeHtml(m.price || "—") + "</span>"
        + (m.note ? '<span class="market-note">' + escapeHtml(m.note) + "</span>" : "")
        + (m.range ? '<span class="market-range">' + escapeHtml(m.range) + "</span>" : "");
      if (m.url) {
        return '<a class="market" href="' + escapeHtml(m.url) + '" target="_blank" rel="noopener noreferrer">' + body + "</a>";
      }
      return '<div class="market">' + body + "</div>";
    }).join("");
    var links = [];
    if (card.pcUrl) links.push('<a href="' + escapeHtml(card.pcUrl) + '" target="_blank" rel="noopener noreferrer">' + (card.pcDirect ? 'Open card on PriceCharting' : 'Search PriceCharting') + '</a>');
    if (card.ebayUrl) links.push('<a href="' + escapeHtml(card.ebayUrl) + '" target="_blank" rel="noopener noreferrer">View eBay sold listings</a>');
    linksEl.innerHTML = links.join("");
  }
  function escapeHtml(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }
  function openSheet(idx) {
    var card = cards[idx];
    if (!card || !overlay) return;
    fillSheet(card);
    overlay.classList.add("is-on");
    overlay.setAttribute("aria-hidden", "false");
    document.body.classList.add("is-locked");
    var close = document.getElementById("sheet-close");
    if (close) close.focus();
  }
  function closeSheet() {
    if (!overlay) return;
    overlay.classList.remove("is-on");
    overlay.setAttribute("aria-hidden", "true");
    document.body.classList.remove("is-locked");
  }
  tiles.forEach(function (tile) {
    tile.addEventListener("click", function (ev) {
      if (ev.target.closest && ev.target.closest("a")) return;
      openSheet(parseInt(tile.getAttribute("data-idx"), 10));
    });
    tile.addEventListener("keydown", function (ev) {
      if (ev.key === "Enter" || ev.key === " ") {
        ev.preventDefault();
        openSheet(parseInt(tile.getAttribute("data-idx"), 10));
      }
    });
  });
  if (overlay) {
    overlay.addEventListener("click", function (ev) {
      if (ev.target === overlay) closeSheet();
    });
  }
  var closeBtn = document.getElementById("sheet-close");
  if (closeBtn) closeBtn.addEventListener("click", closeSheet);
  document.addEventListener("keydown", function (ev) {
    if (ev.key === "Escape") closeSheet();
  });

  function isExternal(href) {
    return /^https?:\/\//i.test(href || "");
  }
  function copyFallback(text) {
    try {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.cssText = "position:fixed;left:-9999px;top:0";
      document.body.appendChild(ta);
      ta.focus();
      ta.select();
      var ok = document.execCommand("copy");
      document.body.removeChild(ta);
      return ok;
    } catch (e) {
      return false;
    }
  }
  function copyToClipboard(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text).catch(function () {
        copyFallback(text);
      });
    }
    copyFallback(text);
    return Promise.resolve();
  }
  function showToast(url) {
    var el = document.getElementById("toast");
    if (!el) {
      el = document.createElement("div");
      el.id = "toast";
      el.className = "toast";
      el.setAttribute("role", "status");
      document.body.appendChild(el);
    }
    el.innerHTML = '<p class="toast-msg">Link copied, paste it in your browser</p><p class="toast-url"></p>';
    el.querySelector(".toast-url").textContent = url;
    el.removeAttribute("hidden"); el.classList.add("is-on");
    clearTimeout(showToast._t);
    showToast._t = setTimeout(function () { el.classList.remove("is-on"); el.setAttribute("hidden", ""); }, 4500);
  }
  document.addEventListener("click", function (ev) {
    var a = ev.target && ev.target.closest && ev.target.closest("a");
    if (!a) return;
    var url = a.href;
    if (!isExternal(url)) return;
    ev.preventDefault();
    ev.stopPropagation();
    var w = null;
    try { w = window.open(url, "_blank"); } catch (err) { w = null; }
    if (w) {
      try { w.opener = null; } catch (err) {}
      return;
    }
    copyToClipboard(url).then(function () { showToast(url); }, function () { showToast(url); });
  }, true);
})();
"""


def card_payload(card: dict, page_title: str, image_uri: str | None) -> dict:
    sources = sources_of(card, page_title)
    markets = markets_of(card, page_title)
    return {
        "name": card.get("name") or "Unknown",
        "lang": (card.get("lang") or "").strip().upper(),
        "rarity": (card.get("rarity") or "").strip(),
        "rarityClass": rarity_class(card.get("rarity") or ""),
        "set": card.get("set") or "",
        "try": card.get("try") or "",
        "image": image_uri or "",
        "markets": markets,
        "pcUrl": sources.get("pricecharting_url") or "",
        "pcDirect": bool(market_links.pc_product_url(sources.get("pricecharting_url", ""))),
        "ebayUrl": sources.get("ebay_sold_url") or sources.get("ebay_url") or "",
    }


def render_footer(footer: str, source_url: str = "") -> str:
    if not footer and not source_url:
        return ""
    text = esc(footer)
    url = (source_url or "").strip()
    if url.startswith(("http://", "https://")):
        href = esc(url)
        link = f'<a href="{href}" target="_blank" rel="noopener noreferrer">'
        replaced, n = re.subn(
            r"Pok[eé]Cottage",
            lambda m: f"{link}{m.group(0)}</a>",
            text,
            count=1,
        )
        if n:
            text = replaced
        elif footer:
            text = f"{text} · {link}{esc(url)}</a>"
        else:
            text = f"{link}{esc(url)}</a>"
    return f"<footer>{text}</footer>"


def collect_image_urls(cards: list[dict], shared: bool) -> list[str]:
    urls: list[str] = []
    for card in cards:
        image = str(card.get("image") or "").strip()
        if image.startswith(("http://", "https://")):
            urls.append(image)
        if shared:
            continue
        large = str(card.get("image_large") or card.get("panel_image") or "").strip()
        if large.startswith(("http://", "https://")):
            urls.append(large)
    return urls


def render_html(data: dict) -> str:
    title = data.get("title") or "Card prices"
    subtitle = data.get("subtitle") or ""
    footer = data.get("footer") or ""
    source_url = str(data.get("source_url") or "").strip()
    cards = [c if isinstance(c, dict) else {} for c in (data.get("cards") or [])]
    single = len(cards) == 1
    grid_class = "grid single" if single else "grid"
    settings = image_settings(len(cards))
    prefetch_remote_images(collect_image_urls(cards, settings["shared"]))
    tiles = []
    payload = []
    for i, card in enumerate(cards):
        tiles.append(
            render_tile(
                card,
                i,
                title,
                single,
                thumb_width=settings["thumb_width"],
                thumb_quality=settings["thumb_quality"],
            )
        )
        # Small pages keep a sharper ~500px panel image in the JSON payload.
        # Large master sets reuse the tile thumb so the HTML stays under ~6 MB.
        if settings["shared"]:
            panel_uri = None
        else:
            panel_src = card.get("image_large") or card.get("panel_image") or card.get("image")
            panel_uri = embed_image(
                panel_src,
                width=settings["panel_width"],
                quality=settings["panel_quality"],
            )
        item = card_payload(card, title, panel_uri)
        item["idx"] = i
        payload.append(item)
    toolbar = render_toolbar(cards, default_sort=str(data.get("sort") or data.get("sort_default") or ""))
    subtitle_html = f'<p class="subtitle">{esc(subtitle)}</p>' if subtitle else ""
    footer_html = render_footer(footer, source_url)
    empty_html = '<p class="empty" id="empty">No cards match these filters.</p>'
    card_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<style>
{(HERE / 'search' / 'styles.css').read_text(encoding='utf-8')}
{(HERE / 'search' / 'card-tilt.css').read_text(encoding='utf-8')}
</style>
</head>
<body>
  <div class="page">
    <header>
      <h1>{esc(title)}</h1>
      {subtitle_html}
    </header>
    {toolbar}
    <div class="{grid_class}" id="grid">
      {"".join(tiles)}
    </div>
    {empty_html}
    {footer_html}
  </div>
  <div class="overlay" id="overlay" aria-hidden="true">
    <div class="sheet" role="dialog" aria-modal="true" aria-labelledby="sheet-title">
      <div class="sheet-handle" aria-hidden="true"></div>
      <button type="button" class="sheet-close" id="sheet-close" aria-label="Close">×</button>
      <div class="sheet-body">
        <div class="sheet-art" id="sheet-art"></div>
        <div class="sheet-info">
          <div class="sheet-kicker">
            <h2 id="sheet-title"></h2>
            <span class="rarity" id="sheet-rarity" hidden></span>
          </div>
          <p class="sheet-set" id="sheet-set"></p>
          <p class="sheet-try" id="sheet-try"></p>
          <div class="markets" id="sheet-markets"></div>
          <div class="sheet-links" id="sheet-links"></div>
        </div>
      </div>
    </div>
  </div>
  <div class="toast" id="toast" role="status" hidden></div>
  <script type="application/json" id="card-data">{card_json}</script>
  <script>
{(HERE / 'search' / 'card-tilt.js').read_text(encoding='utf-8')}
{JS}
  </script>
</body>
</html>
"""


def _replace_if_smaller(tmp: Path, original: Path) -> None:
    if tmp.is_file() and tmp.stat().st_size < original.stat().st_size:
        tmp.replace(original)
    elif tmp.exists():
        tmp.unlink()


def compress_png(png_path: Path) -> None:
    """Shrink the screenshot. Prefer pngquant; otherwise rewrite with Pillow."""
    tmp = png_path.with_suffix(".tmp.png")
    pngquant = _which("pngquant")
    if pngquant:
        try:
            subprocess.check_call(
                [
                    pngquant,
                    "--quality=70-95",
                    "--speed=1",
                    "--force",
                    "--output",
                    str(tmp),
                    "--",
                    str(png_path),
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            _replace_if_smaller(tmp, png_path)
            return
        except (subprocess.CalledProcessError, OSError):
            if tmp.exists():
                tmp.unlink()
    try:
        from PIL import Image

        im = Image.open(png_path)
        im.save(tmp, format="PNG", optimize=True, compress_level=9)
        _replace_if_smaller(tmp, png_path)
    except Exception:
        if tmp.exists():
            tmp.unlink()


def _which(name: str) -> str | None:
    from shutil import which

    return which(name)


def launch_browser(playwright):
    launch_kwargs = {
        "headless": True,
        "args": [
            "--hide-scrollbars",
            "--disable-dev-shm-usage",
            "--no-sandbox",
            "--font-render-hinting=none",
        ],
    }
    if chrome_available():
        launch_kwargs["channel"] = "chrome"
    try:
        return playwright.chromium.launch(**launch_kwargs)
    except Exception:
        launch_kwargs.pop("channel", None)
        try:
            return playwright.chromium.launch(**launch_kwargs)
        except Exception:
            subprocess.check_call([sys.executable, "-m", "playwright", "install", "chromium"])
            return playwright.chromium.launch(**launch_kwargs)


def screenshot(html_path: Path, png_path: Path) -> None:
    from playwright.sync_api import sync_playwright

    file_url = html_path.resolve().as_uri()
    with sync_playwright() as p:
        browser = launch_browser(p)
        try:
            context = browser.new_context(
                viewport={"width": VIEWPORT_WIDTH, "height": 800},
                device_scale_factor=DEVICE_SCALE,
                color_scheme="light",
            )
            page = context.new_page()
            page.goto(file_url, wait_until="networkidle")
            page.evaluate("() => document.fonts.ready")
            page.wait_for_timeout(120)
            page.screenshot(path=str(png_path), full_page=True, type="png")
            context.close()
            compress_png(png_path)
        finally:
            browser.close()


def write_jpg(png_path: Path, jpg_path: Path) -> None:
    from PIL import Image

    Image.open(png_path).convert("RGB").save(jpg_path, quality=88, optimize=True)


def main() -> None:
    if len(sys.argv) != 3:
        print(
            "usage: python render.py input.json out_dir",
            file=sys.stderr,
        )
        raise SystemExit(2)
    src = Path(sys.argv[1]).expanduser().resolve()
    out_dir = Path(sys.argv[2]).expanduser().resolve()
    if not src.is_file():
        raise SystemExit(f"input not found: {src}")
    out_dir.mkdir(parents=True, exist_ok=True)

    data = load_json(src)
    html_text = render_html(data)
    html_path = out_dir / "grid.html"
    png_path = out_dir / "grid.png"
    jpg_path = out_dir / "grid.jpg"
    html_path.write_text(html_text, encoding="utf-8")
    screenshot(html_path, png_path)
    try:
        write_jpg(png_path, jpg_path)
        print(html_path)
        print(jpg_path)
        print(png_path)
    except Exception as exc:
        print(html_path)
        print(f"jpg skipped: {exc}")
        print(png_path)


if __name__ == "__main__":
    ensure_runtime()
    main()
