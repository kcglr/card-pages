"""Save exact PriceCharting links for the static site.

Usage: python search/build_market_links.py --data cache/live-build/published --out search/dist/links

Each catalog set is paired with its PriceCharting set, that set's product list
is downloaded, and every printing goes through the same matcher the local
server uses (market_links.best_product). PriceCharting's index page does not
list every set, so a set it is missing is found by searching for one of its
cards. Requests run two at a time and set pages are cached for a day.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import market_links as pc  # noqa: E402

CACHE = Path(__file__).resolve().parents[1] / "cache" / "pricecharting-sets"


def console_products(path: str, name: str) -> list[dict]:
    saved = CACHE / (hashlib.sha256(path.encode()).hexdigest() + ".json")
    if saved.exists() and time.time() - saved.stat().st_mtime < 86400:
        return json.loads(saved.read_text(encoding="utf-8"))
    url, products, seen = pc.PC + path, {}, set()
    while url:
        if url in seen or len(seen) >= 100:
            raise ValueError("Unexpected pagination: " + path)
        seen.add(url)
        body = pc.fetch_html(url, retries=3)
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


def discover(samples: list[dict]) -> dict[str, str]:
    """Search for sample cards and return every PriceCharting set seen in the results."""
    def search(card):
        try:
            return pc._fetch_products(pc.search_query(card))
        except (OSError, ValueError):
            return []
    found = {}
    with ThreadPoolExecutor(max_workers=2) as pool:
        for i, products in enumerate(pool.map(search, samples), 1):
            for product in products:
                found["/console/" + product["url"].split("/game/", 1)[1].split("/", 1)[0]] = product["set"]
            if i % 25 == 0 or i == len(samples):
                print(f"Searched {i}/{len(samples)} sample cards", flush=True)
    return found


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
    consoles.update(discover(samples))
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
    with ThreadPoolExecutor(max_workers=2) as pool:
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

    matched = Counter()
    for key, cards in catalog.items():
        file = args.out / (key + ".json")
        links = json.loads(file.read_text(encoding="utf-8")) if file.exists() else {}
        for card in cards:
            item = pc.identity(card)
            console = mapping[(item["lang"], item["set"])]
            candidates = [p for n in pc.card_numbers(card) for p in index[(console, n)]]
            candidates += index[(console, "name:" + pc.normalize(item["name"]))]
            url = pc.best_product(card, candidates, console) if console else ""
            links.setdefault(card["id"], {}).pop("pricechartingUrl", None)
            if url:
                links[card["id"]]["pricechartingUrl"] = url
                matched[item["lang"]] += 1
        links = {card_id: value for card_id, value in links.items() if value}
        file.write_text(json.dumps(links, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    unmapped = Counter({f"{lang} {name}": len(cards) for (lang, name), cards in sets.items() if not mapping[(lang, name)]})
    report = {"matched": sum(matched.values()), "byLanguage": dict(matched),
              "printings": sum(map(len, catalog.values())), "sets": len(wanted),
              "unmappedSets": dict(unmapped.most_common(60)), "errors": errors}
    (args.out.parent / "market-link-report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "unmappedSets"}), flush=True)


if __name__ == "__main__":
    main()
