#!/usr/bin/env python3
"""Build the card details the inspect view shows beside a pulled-out card.

The slim catalog files (data/<key>.json) keep what the binder needs. This adds
what a collector reads on the card's file: the illustrator, the set's series,
the product a promo was found in, the catalog's collector note and a better
release date for promos. They come from the same PokéCottage master-set files as
the catalog and are written to dist/details/<key>.json, one small file per
Pokémon:

    {"cards": {"<card id>": {"a": artist, "s": series, "f": found in, "n": note,
                             "d": release date, "m": 1, "x": 1}}}

Promo sets date most of their cards with the day the set began. "d" is the day
the promo first came out, when the catalog knows it. "x" marks a date that is
only the set's start, "m" a date that is right to the month only. Empty fields
are left out. Re-runs send the saved ETag and skip unchanged Pokémon. A
species file build_index.py just downloaded (<dist>/raw/<key>.json.gz, see
--raw) is read from there instead of asked for again.

    python search/build_details.py                 # every Pokémon
    python search/build_details.py --only 658-greninja
    python search/build_details.py --force         # rebuild every file
"""
from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
import urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from build_index import DATA_URL, http_open, load_json, log, write_json  # noqa: E402

RAW_DEFAULT = HERE / "dist" / "raw"

LIVE_INDEX = "https://kcglr.github.io/card-pages/data/index.json"


def clean(value) -> str:
    """Collapse whitespace; text without a single letter (a dash, a stray
    symbol) counts as missing."""
    text = " ".join(str(value or "").split())
    return text if re.search(r"[^\W\d_]", text) else ""


ISO_DAY = re.compile(r"^\d{4}-\d\d-\d\d$")


def day(value) -> str:
    text = str(value or "").strip()[:10]
    return text if ISO_DAY.match(text) else ""


def card_dates(raw: dict, set_info: dict) -> dict:
    """The catalog's release date is the set's start for many promos. A
    protected date was checked by hand and stays; otherwise the day the promo
    was first found wins."""
    released = day(raw.get("releaseDate"))
    reason = clean(raw.get("protectedDateReason"))
    if reason:
        return {"m": 1} if "month" in reason.lower() else {}
    found = day(raw.get("firstFoundReleaseDate"))
    if found and found != released:
        return {"d": found}
    if released and released == day(set_info.get("releaseDate")) and "promo" in str(set_info.get("name") or "").lower():
        return {"x": 1}
    return {}


def card_details(raw: dict) -> dict:
    artist = raw.get("artist")
    name = clean(artist.get("name") if isinstance(artist, dict) else artist)
    set_info = raw.get("set") if isinstance(raw.get("set"), dict) else {}
    series = clean(set_info.get("series"))
    found = clean(raw.get("firstFoundIn"))
    note = clean(raw.get("collectorNote"))
    if note and found and found.lower() in note.lower():
        found = ""  # the note already says where it was found, in a sentence
    out = {}
    if name:
        out["a"] = name
    if series:
        out["s"] = series
    if found:
        out["f"] = found
    if note:
        out["n"] = note
    out.update(card_dates(raw, set_info))
    return out


def species_details(data: dict) -> dict:
    cards = {}
    for raw in data.get("cards") or []:
        if not isinstance(raw, dict):
            continue
        cid = str(raw.get("id") or "").strip()
        details = card_details(raw) if cid else {}
        if details:
            cards[cid] = details
    return {"cards": cards}


def species_keys(index_source: str) -> list[str]:
    if index_source.startswith("http"):
        with http_open(index_source, timeout=60) as resp:
            index = json.loads(resp.read().decode("utf-8"))
    else:
        index = load_json(Path(index_source)) or {}
    return [str(s["key"]) for s in index.get("species") or [] if isinstance(s, dict) and s.get("key")]


def fetch_species(key: str, etag: str) -> tuple[str, dict | None, str]:
    """Returns (status, details, etag); status is "new", "same" or "missing"."""
    headers = {"Accept-Encoding": "gzip"}
    if etag:
        headers["If-None-Match"] = etag
    try:
        with http_open(DATA_URL.format(key=key), timeout=60, headers=headers) as resp:
            body = resp.read()
            if resp.headers.get("Content-Encoding") == "gzip":
                body = gzip.decompress(body)
            data = json.loads(body.decode("utf-8"))
            return "new", species_details(data), resp.headers.get("ETag") or ""
    except urllib.error.HTTPError as exc:
        if exc.code == 304:
            return "same", None, etag
        if exc.code in {403, 404}:
            return "missing", None, ""
        raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", default=str(HERE / "dist" / "details"))
    parser.add_argument("--index", default="", help="index.json path or URL (default: dist/data/index.json, else the live site)")
    parser.add_argument("--only", nargs="*", help="species keys to build")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--force", action="store_true", help="ignore the saved ETags")
    parser.add_argument("--raw", default=str(RAW_DEFAULT), help="species files build_index.py saved (read instead of downloaded)")
    args = parser.parse_args()
    raw = Path(args.raw)
    # the ETag build_index.py got with a saved file, so next week's request can be a 304
    raw_etags = load_json(raw.parent / "data" / "_etags.json") or {}

    out = Path(args.out)
    local_index = HERE / "dist" / "data" / "index.json"
    index_source = args.index or (str(local_index) if local_index.is_file() else LIVE_INDEX)
    keys = args.only or species_keys(index_source)
    etags_path = out / "_etags.json"
    etags = {} if args.force else load_json(etags_path) or {}
    counts = {"new": 0, "same": 0, "missing": 0, "failed": 0}

    def work(key: str):
        saved = raw / f"{key}.json.gz"
        if saved.is_file():
            with gzip.open(saved, "rt", encoding="utf-8") as fh:
                return key, ("new", species_details(json.load(fh)), raw_etags.get(key, ""))
        known = etags.get(key, "") if (out / f"{key}.json").is_file() else ""
        return key, fetch_species(key, known)

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        jobs = [pool.submit(work, key) for key in keys]
        for done, job in enumerate(as_completed(jobs), 1):
            try:
                key, (status, details, etag) = job.result()
            except Exception as exc:  # one Pokémon failing keeps its old file
                log(f"  failed: {exc}")
                counts["failed"] += 1
                continue
            counts[status] += 1
            if status == "new":
                write_json(out / f"{key}.json", details)
                if etag:
                    etags[key] = etag
            if done % 100 == 0:
                log(f"  {done}/{len(keys)}")
    write_json(etags_path, etags, pretty=True)
    log(f"details: {counts['new']} written, {counts['same']} unchanged, {counts['missing']} missing, {counts['failed']} failed")


if __name__ == "__main__":
    main()
