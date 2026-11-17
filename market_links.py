"""Find a card's exact PriceCharting page.

PriceCharting's search only returns products whose title or set contains every
word of the query, so searches use just the card name, its number and its
language. The set and printing are checked here afterwards. The same matcher
serves the saved links (search/build_market_links.py) and the local server's
live lookups, and it accepts a page only when exactly one candidate is left.
"""

from __future__ import annotations

import difflib
import hashlib
import html
import http.client
import json
import re
import threading
import time
import unicodedata
import urllib.parse
import urllib.error
import urllib.request
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path

PC = "https://www.pricecharting.com"
ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "cache" / "market-links"
CONSOLES = ROOT / "cache" / "pricecharting-consoles.json"
CACHE_VERSION = 3
SEARCH_LANGUAGE = {"JP": "Japanese", "CN": "Chinese"}
CONSOLE_LANGUAGE = {"japanese": "JP", "chinese": "CN", "korean": "KR", "german": "DE",
                    "french": "FR", "italian": "IT", "spanish": "ES", "portuguese": "PT"}
_guard = threading.Lock()
_locks: dict[str, threading.Lock] = {}
_network_slots = threading.BoundedSemaphore(2)


# --- card identity -----------------------------------------------------------

def normalize(value: object) -> str:
    value = str(value or "").replace("☆", " star ").replace("★", " star ").replace("δ", " delta ")
    # Drop accents but keep dashes as separators: "Pokémon" -> "pokemon", "Violet—151" -> "violet 151".
    value = "".join(c if c.isascii() else "" if unicodedata.combining(c) else " "
                    for c in unicodedata.normalize("NFKD", value)).lower()
    return " ".join(re.findall(r"[a-z0-9]+", value))


def identity(card: dict) -> dict:
    raw_set = card.get("set") or ""
    parts = str(raw_set).rsplit(" · ", 1) if not isinstance(raw_set, dict) else []
    set_name = card.get("setName") or card.get("set_name") or (
        raw_set.get("name", "") if isinstance(raw_set, dict) else parts[0]
    )
    number = card.get("displayCardNumber") or card.get("cardNumber") or card.get("card_number") or (parts[1] if len(parts) == 2 else "")
    lang = card.get("lang") or {"International": "ENG", "Japan": "JP", "China": "CN"}.get(card.get("region"), "")
    return {"name": str(card.get("name") or ""), "set": str(set_name), "number": str(number),
            "lang": str(lang).upper(), "variant": str(card.get("variant") or card.get("rarity") or "")}


def card_number(value: object) -> str:
    """Compare numbers the way PriceCharting prints them: '001/165' -> '1', 'TG05' -> 'tg5'.

    Japanese promo eras stay attached ('124/BW-P' -> '124bwp'), because
    PriceCharting keeps every era in one Japanese promo set.
    """
    value = str(value or "").strip()
    if re.fullmatch(r"[RGB]/RGB", value, re.I):
        return value.lower().replace("/", "")
    value = re.sub(r"^([A-Za-z]+)\s+(\d+)", r"\1\2", value)
    head, _, tail = value.partition("/")
    words = head.split()
    head = words[-1] if words else ""
    if re.fullmatch(r"[A-Za-z0-9]+-P", tail.strip(), re.I):
        head += tail
    head = re.sub(r"[^a-z0-9]", "", head.lower())
    return re.sub(r"\d+", lambda m: str(int(m.group())), head)


def card_numbers(card: dict) -> set[str]:
    item = identity(card)
    numbers = {card_number(item["number"])}
    # Chinese 30th artwork uses numbered RGB cards; the source ID preserves the color.
    rgb = re.fullmatch(r"151-scn_30th-([RGB])-holo", str(card.get("id", "")))
    if rgb and item["lang"] == "CN" and "rgb" in normalize(card.get("rarity")):
        numbers.add(rgb[1].lower() + "rgb")
    # PriceCharting's English SV promo listings omit the SVP prefix.
    first = next(iter(numbers))
    if item["lang"] == "ENG" and first.startswith("svp"):
        numbers.add(first[3:])
    return numbers


def search_terms(card: dict) -> str:
    """Full printing description, for marketplaces that rank partial matches (eBay, TCGplayer)."""
    item = identity(card)
    variant = item["variant"] if normalize(item["variant"]) not in {"standard", "normal"} else ""
    language = {"ENG": "English", "JP": "Japanese", "CN": "Chinese"}.get(item["lang"], item["lang"])
    return " ".join(x for x in (item["name"], item["number"], item["set"], variant, language) if x)


def search_number(card: dict) -> str:
    """The card number as PriceCharting titles print it: '001/165' -> '1', 'TG05' stays."""
    item = identity(card)
    number = item["number"].strip()
    if re.fullmatch(r"[RGB]/RGB", number, re.I):
        return number.upper()
    words = re.sub(r"^([A-Za-z]+)\s+(\d+)", r"\1\2", number).split("/")[0].split()
    number = words[-1] if words else ""
    if item["lang"] == "ENG" and re.fullmatch(r"SVP\d+", number, re.I):
        number = number[3:]
    return str(int(number)) if number.isdigit() else number


def search_query(card: dict) -> str:
    """Name, number and language only: PriceCharting finds nothing if any word is missing."""
    item = identity(card)
    return " ".join(filter(None, [item["name"], search_number(card), SEARCH_LANGUAGE.get(item["lang"], "")]))


def pc_search_url(card: dict) -> str:
    return PC + "/search-products?" + urllib.parse.urlencode({"q": search_query(card), "type": "prices"})


def pc_product_url(value: str) -> str:
    try:
        parsed = urllib.parse.urlsplit(html.unescape(str(value or "")))
        if parsed.scheme == "https" and parsed.hostname in {"www.pricecharting.com", "pricecharting.com"} and re.fullmatch(r"/game/[^/]+/[^/]+/?", parsed.path):
            return urllib.parse.urlunsplit(("https", "www.pricecharting.com", parsed.path.rstrip("/"), "", ""))
    except ValueError:
        pass
    return ""


# --- sets --------------------------------------------------------------------

SET_NOISE = {"pokemon", "japanese", "chinese", "english", "card", "cards", "set", "the", "and", "of", "ex", "tcg"}
SET_ALIASES = {"151": "scarlet violet 151", "collection 151": "151 collect",
               "celebrations classic collection": "celebrations", "expedition base": "expedition"}
SUBSET = re.compile(r" (shiny vault|trainer gallery|galarian gallery|radiant collection)$")
MIN_SET_SCORE = 0.25


def console_language(name: str) -> str:
    return next((code for word, code in CONSOLE_LANGUAGE.items() if word in normalize(name).split()), "ENG")


@lru_cache(maxsize=None)
def set_words(name: str) -> tuple[str, ...]:
    text = SUBSET.sub("", normalize(name))
    text = " ".join(w for w in text.split() if w not in SET_NOISE and (len(w) > 1 or w.isdigit()))
    text = SET_ALIASES.get(text, text)
    return tuple(w[:-1] if len(w) > 3 and w.endswith("s") else w for w in text.split())


def set_score(ours: str, theirs: str) -> float:
    """Share of our set's words that PriceCharting's set name uses.

    Every word of PriceCharting's name must appear in ours, so 'Battle
    Academy 2020: Mewtwo Deck' finds '2020 Battle Academy' but 'EX Battle
    Boost' never becomes 'GX Battle Boost'. Spacing is ignored ('FireRed'
    equals 'Fire Red'). Promo sets only pair with promo sets, because each
    language keeps all of its promo eras in one PriceCharting set.
    """
    a, b = set_words(ours), set_words(theirs)
    if not a or not b:
        return 0.0
    if "".join(a) == "".join(b):
        return 1.0
    a, b = set(a), set(b)
    if not b <= a or ("promo" in a) != ("promo" in b):
        return 0.0
    return len(b) / len(a)


def best_console(set_name: str, lang: str, consoles) -> str:
    """The single PriceCharting set that best matches ours, or "" on a tie or a poor match."""
    scores = sorted(((set_score(set_name, c), c) for c in set(consoles) if console_language(c) == lang), reverse=True)
    if not scores or scores[0][0] < MIN_SET_SCORE or (len(scores) > 1 and scores[1][0] == scores[0][0]):
        return ""
    return scores[0][1]


# --- products and printings ----------------------------------------------------

PRINTINGS = (
    ("1st", r"\b1st edition\b"),
    ("shadowless", r"\bshadowless\b"),
    ("1999-2000", r"\b1999 2000\b|\b4th print\b"),
    ("non-holo", r"\bnon holo\b"),
    ("reverse", r"\breverse\b"),
    ("mirror", r"\bmirror\b"),
    ("poke-ball", r"\bpoke ?ball\b"),
    ("master-ball", r"\bmaster ?ball\b"),
    ("cosmos", r"\bcosmos?\b"),
    ("cracked-ice", r"\bcracked ice\b"),
    ("prize-pack", r"\bprize pack\b|\bplay pokemon\b"),
    ("stamped", r"\b(expansion )?stamp(ed)?\b"),
    ("jumbo", r"\bjumbo\b"),
    ("metal", r"\bmetal\b"),
    ("no-symbol", r"\bno (rarity )?symbol\b|\bno rarity\b"),
    ("unlimited", r"\bunlimited\b"),
    ("holo", r"\bholo(foil)?\b"),
)
PLAIN_WORDS = {"standard", "normal", "print", "2nd", "3rd", "rare", "card"}
# Tags PriceCharting often leaves off its plain listing; only dropped when nothing matches exactly.
IMPLIED_TAGS = {"holo", "unlimited"}


@lru_cache(maxsize=None)
def printing_tags(text: str) -> frozenset[str]:
    """Describe a printing as tags, so 'Play! Pokémon' equals '[Prize Pack]'.

    Words that no tag explains become a tag of their own, so an unknown
    printing never matches a different one.
    """
    words = normalize(text).replace("first edition", "1st edition")
    tags = set()
    for tag, pattern in PRINTINGS:
        if re.search(pattern, words):
            tags.add(tag)
            words = re.sub(pattern, " ", words)
    rest = " ".join(w for w in words.split() if w not in PLAIN_WORDS)
    if rest:
        tags.add(rest)
    if "1st" in tags:
        tags.discard("shadowless")  # Base Set 1st Edition is always shadowless
    return frozenset(tags)


def title_parts(title: str) -> tuple[str, str, str]:
    """'Mew ex [Reverse Holo] #151' -> ('mew ex', '151', 'Reverse Holo')."""
    match = re.search(r"\s+#([A-Za-z]+\s+\d+|\S+)", title) or re.search(r"\s+([RGB]/RGB)$", title, re.I)
    head = title[:match.start()] if match else title
    qualifiers = " ".join(re.findall(r"\[([^]]+)\]", head))
    return normalize(re.sub(r"\[[^]]*\]", "", head)), card_number(match[1]) if match else "", qualifiers


def product_identity(title: str) -> tuple[str, str]:
    name, number, _ = title_parts(title)
    return (name, number) if number else ("", "")


def similar_name(ours: str, theirs: str) -> bool:
    """PriceCharting misspellings such as 'Chien-Pai ex'; only used when no title has the exact name."""
    return difflib.SequenceMatcher(None, ours, theirs).ratio() >= 0.85


def best_product(card: dict, products: list[dict], console: str) -> str:
    """The one product in `console` with this card's number, name and printing."""
    item = identity(card)
    name, numbers = normalize(item["name"]), card_numbers(card)
    exact, similar, numberless = [], [], []
    for product in products:
        if product.get("set") != console:
            continue
        title_name, number, _ = title_parts(product.get("title", ""))
        if number in numbers:
            if title_name == name:
                exact.append(product)
            elif similar_name(name, title_name):
                similar.append(product)
        elif not number and title_name == name:
            numberless.append(product)  # vintage Japanese sets are listed without numbers
    variant = item["variant"]
    if normalize(variant) == normalize(item["set"]):
        variant = ""  # deck products repeat the set name as the variant
    want = printing_tags(variant)
    for loose in (False, True):
        found = {p["url"] for p in exact or similar or numberless
                 if (have := printing_tags(title_parts(p["title"])[2])) == want or (loose and want - IMPLIED_TAGS == have)}
        if found:
            return found.pop() if len(found) == 1 else ""
    return ""


def best_match(card: dict, products: list[dict], consoles=()) -> str:
    """Pick the product for this card; `consoles` lists other known set names to compare against."""
    item = identity(card)
    console = best_console(item["set"], item["lang"], {*consoles, *(p.get("set", "") for p in products)})
    return best_product(card, products, console) if console else ""


def matches(card: dict, product: dict) -> bool:
    return bool(product.get("url")) and best_match(card, [product]) == product["url"]


# --- PriceCharting pages ---------------------------------------------------------

class ProductParser(HTMLParser):
    """Read product rows, or the canonical title after a single-result redirect."""

    def __init__(self, console: str = ""):
        super().__init__(convert_charrefs=True)
        self.console = console
        self.products = []
        self.row = None
        self.cell = ""
        self.anchor = ""
        self.text = []
        self.in_title = False
        self.page_title = []
        self.canonical = ""

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "title":
            self.in_title = True
        if tag == "link" and attrs.get("rel") == "canonical":
            self.canonical = pc_product_url(attrs.get("href", ""))
        if tag == "tr" and attrs.get("data-product"):
            self.row = {"set": self.console} if self.console else {}
        if self.row is None:
            return
        if tag == "td":
            self.cell = (attrs.get("class") or "").split(" ")[0]
        if tag == "a":
            href = attrs.get("href", "")
            href = PC + href if href.startswith("/game/") else href
            if self.cell == "title" and pc_product_url(href):
                self.anchor = "title"
                self.row["url"] = pc_product_url(href)
            else:
                self.anchor = "set" if self.cell == "console" else ""
            self.text = []

    def handle_data(self, data):
        if self.in_title:
            self.page_title.append(data)
        if self.anchor:
            self.text.append(data)

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if tag == "a" and self.row is not None and self.anchor:
            self.row[self.anchor] = " ".join("".join(self.text).split())
            self.anchor = ""
        if tag == "td":
            self.cell = ""
        if tag == "tr" and self.row is not None:
            if all(self.row.get(key) for key in ("title", "set", "url")):
                self.products.append(self.row)
            self.row = None

    def result(self) -> list[dict]:
        if self.products:
            return self.products
        title = " ".join("".join(self.page_title).split())
        parts = title.split(" Prices | ", 1)
        if self.canonical and len(parts) == 2:
            return [{"url": self.canonical, "title": parts[0], "set": parts[1].split(" | ")[0]}]
        return []


class RateLimited(OSError):
    """PriceCharting answered 429 (too many requests): stop asking for now."""


def fetch_html(url: str, retries: int = 1) -> str:
    """A 429 raises RateLimited at once, with no retry. Any other failure,
    including a response cut off mid-way (http.client.IncompleteRead, which
    isn't an OSError), raises OSError after the last try, so callers count it
    as a failed set and keep its links."""
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "text/html"})
    for attempt in range(retries):
        try:
            with _network_slots, urllib.request.urlopen(request, timeout=20) as response:
                return response.read(5_000_000).decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                raise RateLimited(f"{url}: 429 Too Many Requests") from exc
            if attempt == retries - 1:
                raise
            time.sleep(5 * (attempt + 1))
        except (OSError, http.client.HTTPException) as exc:
            if attempt == retries - 1:
                if isinstance(exc, OSError):
                    raise
                raise OSError(f"{url}: {exc!r}") from exc
            time.sleep(5 * (attempt + 1))
    return ""


def _fetch_products(query: str) -> list[dict]:
    parser = ProductParser()
    parser.feed(fetch_html(PC + "/search-products?" + urllib.parse.urlencode({"q": query, "type": "prices"})))
    return parser.result()


def save_consoles(consoles: dict[str, str]) -> None:
    CONSOLES.parent.mkdir(parents=True, exist_ok=True)
    temporary = CONSOLES.with_suffix(".tmp")
    temporary.write_text(json.dumps(consoles, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    temporary.replace(CONSOLES)


def known_consoles() -> dict[str, str]:
    """PriceCharting's Pokémon sets as {path: name}: its index page plus sets found by searching."""
    try:
        saved = json.loads(CONSOLES.read_text(encoding="utf-8"))
        if time.time() - CONSOLES.stat().st_mtime < 7 * 86400:
            return saved
    except (OSError, ValueError):
        saved = {}
    try:
        body = fetch_html(PC + "/category/pokemon-cards", retries=3)
    except OSError:
        return saved
    listed = {html.unescape(path): " ".join(html.unescape(re.sub("<[^>]+>", "", name)).split())
              for path, name in re.findall(r'<a[^>]+href="(/console/[^"]+)"[^>]*>(.*?)</a>', body, re.S)}
    consoles = {**saved, **{path: name for path, name in listed.items() if "pokemon" in path}}
    save_consoles(consoles)
    return consoles


def resolve_pricecharting(card: dict) -> dict:
    result = {"status": "not_found", "url": "", "searchUrl": pc_search_url(card)}
    explicit = pc_product_url(card.get("pricechartingUrl") or (card.get("sources") or {}).get("pricecharting_url") or "")
    if explicit:
        return {**result, "status": "matched", "url": explicit}
    cache_key = hashlib.sha256(json.dumps(identity(card), sort_keys=True).encode()).hexdigest()
    with _guard:
        lock = _locks.setdefault(cache_key, threading.Lock())
    with lock:
        path = CACHE / (cache_key + ".json")
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
            ttl = 30 * 86400 if saved["result"]["status"] == "matched" else 3600
            if saved.get("version") == CACHE_VERSION and time.time() - saved["checked"] < ttl:
                return saved["result"]
        except (OSError, ValueError, KeyError, TypeError):
            pass
        try:
            url = best_match(card, _fetch_products(search_query(card)), known_consoles().values())
        except (OSError, ValueError):
            return {**result, "status": "unavailable"}
        if url:
            result.update(status="matched", url=url)
        CACHE.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps({"version": CACHE_VERSION, "checked": time.time(), "result": result}), encoding="utf-8")
        temporary.replace(path)
        return result
