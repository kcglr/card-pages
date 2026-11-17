#!/usr/bin/env python3
"""Build each Pokémon's TCGplayer prices for the site, once a day.

The prices come from a source in search/price_sources.py (today TCGCSV's
daily archive, one download a day). This writes dist/prices/<key>.json for
each Pokémon, with every product id its data file uses:

    {"v": 1, "day": "2026-11-16", "p": {
    "610377": {"Holofoil": [1234, 999], "Reverse Holofoil": [250, null]}}}

Each TCGplayer subtype has two numbers in cents: the market price (from
sales) and the cheapest TCGplayer Direct listing, null when there's none.
The site prices a card with the market price, else the cheapest Direct
listing (search/price-pick.js). One product per line, so a day's update is a
small git diff.

The source's latest day is saved in cache/<source>-prices/<day>.json.gz, so a
re-run on the same day downloads nothing. If today's prices aren't out yet,
the day before is used (up to three days back). --saved-ok uses a saved day
without asking at all: the weekly catalog job reuses the daily job's.

    python search/build_prices.py                  # every Pokémon
    python search/build_prices.py --only 134-vaporeon
    python search/build_prices.py --day 2026-11-16

TCGCSV's archive needs the 7z command (p7zip; GitHub's Ubuntu runners have
it) or the py7zr package.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import build_history as bh  # noqa: E402  (species_pids, write_text)
import price_sources as ps  # noqa: E402

VERSION = 1


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def file_text(day: date, pids: set[str], prices: dict) -> str:
    keys = sorted((p for p in pids if p in prices), key=int)
    head = json.dumps({"v": VERSION, "day": day.isoformat()}, separators=(",", ":"))[:-1]
    lines = [json.dumps(p) + ":" + json.dumps(prices[p], ensure_ascii=False, separators=(",", ":"), sort_keys=True)
             for p in keys]
    return head + ',"p":{\n' + ",\n".join(lines) + ("\n" if lines else "") + "}}\n"


def build(data_dir: Path, out: Path, day: date, prices: dict, only: list[str] | None = None) -> dict:
    pids = bh.species_pids(data_dir, only)
    changed = priced = asked = 0
    for key, mine in pids.items():
        asked += len(mine)
        priced += sum(1 for p in mine if p in prices)
        if bh.write_text(out / f"{key}.json", file_text(day, mine, prices)):
            changed += 1
    return {"day": day.isoformat(), "pokemon": len(pids), "products": asked, "priced": priced, "changed": changed}


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--data", default=str(HERE / "dist" / "data"), help="folder with data/<key>.json")
    parser.add_argument("--out", default=str(HERE / "dist" / "prices"))
    parser.add_argument("--source", default="tcgcsv", choices=sorted(ps.SOURCES))
    parser.add_argument("--cache", default="", help="default: cache/<source>-prices")
    parser.add_argument("--day", default="", help="newest day to try (default: today, UTC)")
    parser.add_argument("--saved-ok", action="store_true", help="use a saved day (up to three back) without downloading")
    parser.add_argument("--only", nargs="*", help="species keys to write")
    args = parser.parse_args(argv)
    today = date.fromisoformat(args.day) if args.day else datetime.now(timezone.utc).date()
    cache = Path(args.cache) if args.cache else ROOT / "cache" / f"{args.source}-prices"
    day, prices = ps.SOURCES[args.source](today, cache, args.saved_ok)
    report = build(Path(args.data), Path(args.out), day, prices, args.only)
    log(json.dumps({"source": args.source, **report}))


if __name__ == "__main__":
    main()
