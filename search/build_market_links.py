"""Save exact PriceCharting links for the static site.

Usage: python search/build_market_links.py --data cache/live-build/published --out search/dist/links

Each catalog set is paired with its PriceCharting set, that set's product list
is downloaded, and every printing goes through the same matcher the local
server uses (market_links.best_product). PriceCharting's index page does not
list every set, so a set it is missing is found by searching for one of its
cards. Requests go one at a time, GAP seconds apart, and set pages are cached
for a day. After a 429 (too many requests) nothing more is asked this run, and
every set that couldn't be read keeps the links it already had.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import threading
import time
import urllib.parse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import market_links as pc  # noqa: E402

CACHE = Path(__file__).resolve().parents[1] / "cache" / "pricecharting-sets"
GAP = 1.0  # seconds between requests
STOP = threading.Event()  # set after a 429: no more requests this run


def polite_fetch(url: str, retries: int = 1) -> str:
    if STOP.is_set():
        raise pc.RateLimited("skipped: PriceCharting asked us to slow down")
    time.sleep(GAP)
    try:
        return pc.fetch_html(url, retries=retries)
    except pc.RateLimited:
        STOP.set()
        raise


def console_products(path: str, name: str) -> list[dict]:
    saved = CACHE / (hashlib.sha256(path.encode()).hexdigest() + ".json")
    if saved.exists() and time.time() - saved.stat().st_mtime < 86400:
        return json.loads(saved.read_text(encoding="utf-8"))
    url, products, seen = pc.PC + path, {}, set()
    while url:
        if url in seen or len(seen) >= 100:
            raise ValueError("Unexpected pagination: " + path)
        seen.add(url)
        body = polite_fetch(url, retries=2)
        parser = pc.ProductParser(console=name)
        parser.feed(body)
        rows = parser.result()
        if not rows and not products:
            raise ValueError("No products parsed: " + path)
        products.update({p["url"]: p for p in rows})
        cursor = re.search(r'name="cursor" value="(\d+)"', body)
        url = pc.PC + path + "?cursor=" + cursor[1] if cursor and rows else ""
    CACHE.mkdir(parents=True, exist_ok=True)
    saved.write_text(json.dumps(list(products.values()), ensure_ascii=False), encoding="utf-8")
    return list(products.values())


def discover(samples: list[dict], failed: list | None = None) -> dict[str, str]:
    """Search for sample cards and return every PriceCharting set seen in the
    results. Samples whose search failed go into `failed`."""
    def search(card):
        try:
            parser = pc.ProductParser()
            parser.feed(polite_fetch(pc.PC + "/search-products?" + urllib.parse.urlencode(
                {"q": pc.search_query(card), "type": "prices"})))
            return parser.result()
        except (OSError, ValueError):
            if failed is not None:
                failed.append(card)
            return []
    found = {}
    with ThreadPoolExecutor(max_workers=1) as pool:
        for i, products in enumerate(pool.map(search, samples), 1):
            for product in products:
                found["/console/" + product["url"].split("/game/", 1)[1].split("/", 1)[0]] = product["set"]
            if i % 25 == 0 or i == len(samples):
                print(f"Searched {i}/{len(samples)} sample cards", flush=True)
    return found


def write_links(catalog: dict, mapping: dict, index: dict, out: Path, failed_consoles: set = frozenset(),
                unknown_sets: set = frozenset()) -> tuple[Counter, int]:
    """Write each Pokémon's PriceCharting links into out/<key>.json, beside
    its other links. A printing whose set couldn't be read this run (a failed
    download, or a search that failed) keeps the link it had."""
    matched, kept = Counter(), 0
    for key, cards in catalog.items():
        file = out / (key + ".json")
        links = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
        for card in cards:
            item = pc.identity(card)
            console = mapping.get((item["lang"], item["set"]), "")
            if console in failed_consoles or (not console and (item["lang"], item["set"]) in unknown_sets):
                if (links.get(card["id"]) or {}).get("pricechartingUrl"):
                    matched[item["lang"]] += 1
                    kept += 1
                continue
            candidates = [p for n in pc.card_numbers(card) for p in index[(console, n)]]
            candidates += index[(console, "name:" + pc.normalize(item["name"]))]
            url = pc.best_product(card, candidates, console) if console else ""
            links.setdefault(card["id"], {}).pop("pricechartingUrl", None)
            if url:
                links[card["id"]]["pricechartingUrl"] = url
                matched[item["lang"]] += 1
        links = {card_id: value for card_id, value in links.items() if value}
        file.write_text(json.dumps(links, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return matched, kept


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    catalog = {p.stem: json.loads(p.read_text(encoding="utf-8"))["cards"]
               for p in args.data.glob("*.json") if p.name != "index.json"}
    sets = defaultdict(list)  # (lang, set name) -> cards
    for cards in catalog.values():
        for card in cards:
            item = pc.identity(card)
            sets[(item["lang"], item["set"])].append(card)

    consoles = pc.known_consoles()
    def mapped():
        names = set(consoles.values())
        return {key: pc.best_console(key[1], key[0], names) for key in sets}
    mapping = mapped()
    samples = [next(c for c in cards if pc.search_number(c)) for key, cards in sets.items()
               if not mapping[key] and any(pc.search_number(c) for c in cards)]
    print(f"{len(sets)} catalog sets; {len(samples)} not on PriceCharting's index, searching for them", flush=True)
    failed_samples: list = []
    consoles.update(discover(samples, failed_samples))
    pc.save_consoles(consoles)
    mapping = mapped()

    wanted = set(mapping.values()) - {""}
    paths = {path: name for path, name in consoles.items() if name in wanted}
    products, errors = defaultdict(list), []
    def download(item):
        try:
            return item, console_products(*item), None
        except (OSError, ValueError) as error:
            return item, [], str(error)
    with ThreadPoolExecutor(max_workers=1) as pool:
        for i, ((path, name), rows, error) in enumerate(pool.map(download, paths.items()), 1):
            products[name].extend(rows)
            if error:
                errors.append({"set": path, "error": error})
            if i % 25 == 0 or i == len(paths):
                print(f"Sets {i}/{len(paths)}; failures {len(errors)}", flush=True)

    # Index each set's products by number (and by name for numberless listings).
    index = defaultdict(list)
    for name, rows in products.items():
        for product in rows:
            title_name, number, _ = pc.title_parts(product["title"])
            index[(name, number or "name:" + title_name)].append(product)

    # Sets that couldn't be read keep the links they have.
    failed_consoles = {paths[e["set"]] for e in errors if e["set"] in paths}
    unknown = {(pc.identity(c)["lang"], pc.identity(c)["set"]) for c in failed_samples}
    matched, kept = write_links(catalog, mapping, index, args.out, failed_consoles, unknown)

    unmapped = Counter({f"{lang} {name}": len(cards) for (lang, name), cards in sets.items() if not mapping[(lang, name)]})
    report = {"matched": sum(matched.values()), "byLanguage": dict(matched), "keptFromBefore": kept,
              "printings": sum(map(len, catalog.values())), "sets": len(wanted), "rateLimited": STOP.is_set(),
              "unmappedSets": dict(unmapped.most_common(60)), "errors": errors}
    (args.out.parent / "market-link-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "unmappedSets"}), flush=True)


if __name__ == "__main__":
    main()
