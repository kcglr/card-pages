#!/usr/bin/env python3
"""Which TCGdex picture stands in for a PokéCottage card's picture.

PokéCottage's master sets don't say which TCGdex card a printing is; our own
card list (build_catalog.py) does, and keeps PokéCottage's ids for the
printings both lists share. This table, search/tcgdex-pictures.json.gz,
maps such an id to its TCGdex picture ("en/swsh/swsh4/030"), and
build_index.py writes it into data/<key>.json as "tcgdex". The page tries it
after PokéCottage's and TCGplayer's pictures (image-fallback.js).

Made from a data/ folder of the own list (the site's while it ran on it,
r14; or a standby build of build_catalog.py):

    python search/tcgdex_pictures.py --data <own data/> --ids <PokéCottage data/>
"""
from __future__ import annotations

import argparse
import gzip
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
TABLE = HERE / "tcgdex-pictures.json.gz"
PICTURE = re.compile(r"^https://assets\.tcgdex\.net/((?:en|ja)/[^/\s]+/[^/\s]+/[^/\s]+)/(?:low|high)\.webp$")


def cards(folder: Path):
    for path in sorted(folder.glob("*-*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        for card in doc.get("cards") or []:
            if isinstance(card, dict) and card.get("id"):
                yield card


def build(own: Path, wanted: set[str] | None = None) -> dict[str, str]:
    """{card id: TCGdex picture path} for the own list's cards with a TCGdex
    picture, limited to `wanted` ids when given."""
    out = {}
    for card in cards(own):
        if wanted is not None and card["id"] not in wanted:
            continue
        for field in ("image", "imageLarge"):
            match = PICTURE.match(str(card.get(field) or ""))
            if match:
                out[card["id"]] = match.group(1)
                break
    return dict(sorted(out.items()))


def load(path: Path = TABLE) -> dict[str, str]:
    if not path.is_file():
        return {}
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        doc = json.load(fh)
    return {str(k): str(v) for k, v in (doc.get("pictures") or {}).items()}


def save(table: dict[str, str], path: Path = TABLE) -> None:
    doc = {"v": 1, "about": "PokéCottage card id -> TCGdex picture path; see search/tcgdex_pictures.py",
           "pictures": table}
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, separators=(",", ":"))


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--data", required=True, help="a data/ folder of the own card list")
    parser.add_argument("--ids", default="", help="a data/ folder of PokéCottage's list: keep only its ids")
    parser.add_argument("--out", default=str(TABLE))
    args = parser.parse_args(argv)
    wanted = {c["id"] for c in cards(Path(args.ids))} if args.ids else None
    table = build(Path(args.data), wanted)
    save(table, Path(args.out))
    print(f"{len(table)} pictures -> {args.out}")


if __name__ == "__main__":
    main()
