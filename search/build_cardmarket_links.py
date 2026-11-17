"""Build static exact Cardmarket links from TCGdex's official cards-database ZIP.

Download https://codeload.github.com/tcgdex/cards-database/zip/refs/heads/master
to cache/cardmarket/tcgdex-source.zip, then run this with --data and --out.
Only literal metadata is parsed; TypeScript is never executed. Chinese printings
are not substituted with the source's Japanese or Traditional Chinese cards.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import posixpath
import re
import sys
import urllib.parse
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile

import json5

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from cardmarket_links import catalog_number, select_product
from market_links import identity, normalize


def literal(source: str, key: str, default=None):
    """Read one top-level JSON5 literal; reject expressions and duplicate fields."""
    matches = list(re.finditer(r"(?m)^\t" + re.escape(key) + r"\s*:", source))
    if not matches:
        return default
    if len(matches) != 1:
        raise ValueError("Duplicate field: " + key)
    value, error, end = json5.parse(source, start=matches[0].end(), consume_trailing=False,
                                   allow_duplicate_keys=False)
    if error or not re.match(r"\s*(?:,|\})", source[end:]):
        raise ValueError("Not a literal: " + key)
    return value


def read_catalog(archive: Path):
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    cached = archive.with_suffix(".parsed.json")
    if cached.exists():
        saved = json.loads(cached.read_text(encoding="utf-8"))
        if saved.get("sha256") == digest and saved.get("parserVersion") == 2:
            return saved
    cards, sets, errors = [], {}, []
    with ZipFile(archive) as z:
        for path in z.namelist():
            if not re.match(r"[^/]+/data(?:-asia)?/.+/.+/.+\.ts$", path):
                continue
            source = z.read(path).decode("utf-8")
            if "const card" not in source or "cardmarket:" not in source:
                continue
            try:
                variants = literal(source, "variants", [])
                if not isinstance(variants, list):
                    continue
                match = re.search(r'import Set from ((?:"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'))', source)
                if not match:
                    continue
                reference = json5.loads(match[1])
                set_path = posixpath.normpath(posixpath.join(posixpath.dirname(path), reference))
                if not set_path.endswith(".ts"):
                    set_path += ".ts"
                if set_path not in sets:
                    set_source = z.read(set_path).decode("utf-8")
                    sets[set_path] = {"id": literal(set_source, "id"), "names": literal(set_source, "name", {})}
                meta = sets[set_path]
                names = literal(source, "name", {})
                lang = "ja" if "/data-asia/" in path else "en"
                if not names.get(lang) or not meta["names"].get(lang):
                    continue
                cards.append({"lang": lang, "name": names[lang],
                    "localId": urllib.parse.unquote(Path(path).stem),
                    "set": {"id": meta["id"], "name": meta["names"][lang]},
                    "dexId": literal(source, "dexId", []), "variants_detailed": variants})
            except (ValueError, KeyError, TypeError) as error:
                errors.append({"file": path, "error": str(error)})
        license_name = next((n for n in z.namelist() if n.endswith("/LICENSE")), None)
        if license_name:
            archive.with_suffix(".LICENSE.txt").write_bytes(z.read(license_name))
    result = {"sha256": digest, "parserVersion": 2, "cards": cards, "errors": errors}
    cached.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return result


def index_catalog(cards):
    indexed = defaultdict(list)
    for card in cards:
        key = ("JP", str(card["set"]["id"]).lower(), catalog_number(card["localId"])) if card["lang"] == "ja" else (
            "ENG", normalize(card["name"]), catalog_number(card["localId"]))
        indexed[key].append(card)
    return indexed


def match_card(card, indexed):
    item = identity(card)
    if item["lang"] == "ENG":
        candidates = indexed.get(("ENG", normalize(item["name"]), catalog_number(item["number"])), [])
    elif item["lang"] == "JP":
        match = re.fullmatch(r"(\d+)-jpn_([a-zA-Z0-9]+)-[^-]+-.+", str(card.get("id") or ""))
        if not match:
            return ""
        candidates = [c for c in indexed.get(("JP", match[2].lower(), catalog_number(item["number"])), [])
                      if int(match[1]) in c["dexId"]]
    else:
        return ""
    ids = {pid for c in candidates if (pid := select_product(card, c, item["lang"] == "JP"))}
    if len(ids) != 1:
        return ""
    params = {"idProduct": ids.pop(), "language": "7" if item["lang"] == "JP" else "1"}
    if "1st edition" in normalize(item["variant"]).replace("first edition", "1st edition"):
        params["isFirstEd"] = "Y"
    if normalize(item["variant"]) == "reverse holo":
        params["isReverseHolo"] = "Y"
    return "https://www.cardmarket.com/en/Pokemon/Products?" + urllib.parse.urlencode(params)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--archive", type=Path, default=Path("cache/cardmarket/tcgdex-source.zip"))
    args = parser.parse_args()
    source = read_catalog(args.archive)
    print(f"Read {len(source['cards'])} source cards; parse failures {len(source['errors'])}", flush=True)
    indexed = index_catalog(source["cards"])
    args.out.mkdir(parents=True, exist_ok=True)
    license_path = args.archive.with_suffix(".LICENSE.txt")
    notices = args.out.parent / "THIRD_PARTY_NOTICES.txt"
    # The card list's build (search/build_catalog.py) writes a fuller notice
    # with the same TCGdex licence; keep it.
    if license_path.exists() and not notices.exists():
        notices.write_text(
            "Cardmarket product mappings: https://github.com/tcgdex/cards-database\n\n" + license_path.read_text(encoding="utf-8"), encoding="utf-8")
    counts = defaultdict(int)
    total = 0
    for file in args.data.glob("*.json"):
        if file.name == "index.json":
            continue
        target = args.out / file.name
        saved = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
        for card in json.loads(file.read_text(encoding="utf-8"))["cards"]:
            total += 1
            saved.setdefault(card["id"], {}).pop("cardmarketUrl", None)
            url = match_card(card, indexed)
            if url:
                saved[card["id"]]["cardmarketUrl"] = url
                counts[identity(card)["lang"]] += 1
        saved = {key: value for key, value in saved.items() if value}
        target.write_text(json.dumps(saved, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    report = {"matched": sum(counts.values()), "byLanguage": dict(counts), "printings": total,
              "sourceSha256": source["sha256"], "sourceCards": len(source["cards"]), "errors": source["errors"]}
    (args.out.parent / "cardmarket-link-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({**report, "errors": len(report["errors"])}), flush=True)


if __name__ == "__main__":
    main()
