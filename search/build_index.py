#!/usr/bin/env python3
"""Build the site's card list (data/) from PokéCottage's master sets.

The catalog the site uses (again since 2026-11-17, for a friends-and-family,
non-commercial site): every printing PokéCottage lists, in English, Japanese
and Chinese, with PokéCottage's ids and pictures. Our own builder
(build_catalog.py, TCGdex + TCGCSV) stays as a standby; see
docs/OWN-CATALOG-SWITCH.md.

Idempotent: re-running skips downloads whose ETag has not changed and keeps
already-resolved product ids. Downloads go one per worker (4 by default) with
an honest User-Agent; a 429 stops the asking and what's on disk is kept.
Each downloaded species file is also saved, gzipped, to <out>/raw/ so
build_details.py reads it instead of downloading it again.

Usage:
  python search/build_index.py --out search/dist
"""

from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import tcgdex_pictures  # noqa: E402
import tcgplayer_lookup as lookup  # noqa: E402

USER_AGENT = lookup.USER_AGENT  # "Pullfolio-catalog/1.0 (+site link)", not a browser
DATA_URL = "https://pokecottagecdn.com/mastersets/data/{key}.json"
POKEAPI_LIST = "https://pokeapi.co/api/v2/pokemon-species?limit=2000"
CATALOG_URL = "https://pokecottage.com/pokemon-master-sets?format=json"
REGION_LANG = {"International": "ENG", "Japan": "JP", "China": "CN"}


# Set after a 429 from PokéCottage or PokeAPI: nothing more is asked this run.
STOP = threading.Event()


class RateLimited(RuntimeError):
    pass


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def http_open(url: str, timeout: int = 30, headers: dict | None = None, retries: int = 4):
    hdrs = {"User-Agent": USER_AGENT, "Accept": "application/json,text/plain,*/*"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, headers=hdrs)
    last: Exception | None = None
    for attempt in range(retries):
        if STOP.is_set():
            raise RateLimited(f"GET {url}: stopped after a 429")
        try:
            return urllib.request.urlopen(req, timeout=timeout)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = exc
            if isinstance(exc, urllib.error.HTTPError) and exc.code == 429:
                STOP.set()
                raise RateLimited(f"GET {url}: 429") from exc
            if isinstance(exc, urllib.error.HTTPError) and exc.code in {404, 403, 304}:
                raise
            if attempt < retries - 1:
                time.sleep(2.0 * (attempt + 1))
    raise RuntimeError(f"GET {url} failed: {last}") from last


def http_json(url: str, timeout: int = 30) -> dict:
    with http_open(url, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if not isinstance(data, dict):
        raise RuntimeError(f"expected JSON object from {url}")
    return data


def write_json(path: Path, data, pretty: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    if pretty:
        text = json.dumps(data, ensure_ascii=False, indent=1) + "\n"
    else:
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n"
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def load_json(path: Path):
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def pokeapi_species() -> list[tuple[int, str]]:
    cache = lookup.cache_dir() / "pokeapi-species.json"
    cached = load_json(cache)
    if isinstance(cached, list) and cached:
        return [(int(a), str(b)) for a, b in cached]
    data = http_json(POKEAPI_LIST, timeout=60)
    out: list[tuple[int, str]] = []
    for item in data.get("results") or []:
        url = str(item.get("url") or "")
        match = re.search(r"/pokemon-species/(\d+)/?", url)
        name = str(item.get("name") or "")
        if match and name:
            out.append((int(match.group(1)), name))
    write_json(cache, out)
    return out


def catalog_slugs() -> list[str]:
    cache = lookup.cache_dir() / "pokecottage-catalog-slugs.json"
    cached = load_json(cache)
    if isinstance(cached, list) and cached:
        return [str(s) for s in cached]
    slugs: list[str] = []
    url = CATALOG_URL
    seen_offsets = set()
    while url:
        data = http_json(url, timeout=60)
        for item in data.get("items") or []:
            slug = str(item.get("urlId") or "").strip().lower()
            if slug and slug not in slugs:
                slugs.append(slug)
        pag = data.get("pagination") or {}
        nxt = pag.get("nextPageUrl") or ""
        if not pag.get("nextPage") or not nxt:
            break
        if nxt in seen_offsets:
            break
        seen_offsets.add(nxt)
        if nxt.startswith("http"):
            url = nxt
        else:
            url = "https://pokecottage.com" + nxt
        if "format=" not in url:
            url += ("&" if "?" in url else "?") + "format=json"
        time.sleep(0.2)
    write_json(cache, slugs)
    return slugs


def candidate_keys() -> list[str]:
    species = pokeapi_species()
    by_slug = {slug: dex for dex, slug in species}
    keys: list[str] = []
    seen: set[str] = set()

    def add(key: str) -> None:
        key = key.strip().lower()
        if key and key not in seen and re.fullmatch(r"\d+-[a-z0-9-]+", key):
            seen.add(key)
            keys.append(key)

    for dex, slug in species:
        add(f"{dex}-{slug}")
        # nidoran-f already hyphenated; also try without gender etc. later on 404.

    for slug in catalog_slugs():
        if slug in by_slug:
            add(f"{by_slug[slug]}-{slug}")
        else:
            # Try to extract a leading number from rare catalog ids.
            match = re.fullmatch(r"(\d+)-([a-z0-9-]+)", slug)
            if match:
                add(slug)

    # PokéCottage spells some slugs differently: nidoran-f -> nidoran-female, sirfetchd -> sirfetch-d.
    for dex, slug in species:
        if slug.endswith("-f"):
            add(f"{dex}-{slug[:-2]}-female")
        if slug.endswith("-m"):
            add(f"{dex}-{slug[:-2]}-male")
        if slug.endswith("d") and not slug.endswith("-d"):
            add(f"{dex}-{slug[:-1]}-d")

    return keys


def slim_card(raw: dict, product_id: str) -> dict:
    region = raw.get("region") or ""
    lang = REGION_LANG.get(region, "")
    set_info = raw.get("set") if isinstance(raw.get("set"), dict) else {}
    set_name = str(set_info.get("name") or "").strip()
    number = str(raw.get("displayCardNumber") or raw.get("cardNumber") or "").strip()
    variant = str(raw.get("variant") or "").strip()
    official = str(raw.get("rarity") or "").strip()
    if official and official.lower() != variant.lower():
        rarity = f"{variant} · {official}" if variant else official
    else:
        rarity = variant
    thumb = str(raw.get("thumbnailUrl") or raw.get("imageUrl") or "").strip()
    large = str(raw.get("lightboxImageUrl") or raw.get("imageUrl") or thumb).strip()
    tcg = str(raw.get("tcgplayerUrl") or "").strip()
    if product_id and not tcg:
        tcg = f"https://www.tcgplayer.com/product/{product_id}"
    released = str(raw.get("releaseDate") or set_info.get("releaseDate") or "").strip()
    card = {
        "id": str(raw.get("id") or "").strip(),
        "name": str(raw.get("name") or "Unknown").strip() or "Unknown",
        "lang": lang,
        "variant": variant,
        "rarity": rarity,
        "set": " · ".join(x for x in (set_name, number) if x),
        "released": released,
        "image": thumb,
        "imageLarge": large,
        "productId": product_id,
        "tcgUrl": tcg,
        "pricechartingUrl": str(raw.get("pricechartingUrl") or ""),
        "cardmarketUrl": str(raw.get("cardmarketUrl") or ""),
        "collectrUrl": str(raw.get("collectrUrl") or ""),
        # kept for later refreshes of product ids; not used by the page much
        "region": region,
        "setName": set_name,
        "cardNumber": number,
    }
    # The market links live in links/<key>.json; a card keeps one here only
    # when PokéCottage gave it. Empty ones are left out (about 5 MB over the
    # list), as in the files the site had before the own list.
    for field in ("pricechartingUrl", "cardmarketUrl", "collectrUrl"):
        if not card[field]:
            del card[field]
    return card


def resolve_product_id(raw: dict, existing: str = "") -> str:
    if existing:
        return existing
    pid = lookup.product_id_from_url(str(raw.get("tcgplayerUrl") or ""))
    if pid:
        return pid
    region = raw.get("region") or ""
    set_info = raw.get("set") if isinstance(raw.get("set"), dict) else {}
    card = {
        "name": raw.get("name") or "",
        "variant": raw.get("variant") or "",
        "rarity": raw.get("rarity") or "",
        "region": region,
        "set_name": (set_info.get("name") if set_info else "") or "",
        "card_number": raw.get("displayCardNumber") or raw.get("cardNumber") or "",
    }
    try:
        found = lookup.find_product_id(card)
    except Exception as exc:
        log(f"    tcgcsv lookup failed for {card.get('name')}: {exc}")
        return ""
    if found:
        return str(found[0])
    return ""


def slim_species(data: dict, key: str, prev: dict | None) -> dict:
    raw_cards = [c for c in (data.get("cards") or []) if isinstance(c, dict)]
    prev_ids = {}
    prev_links = {}
    if isinstance(prev, dict):
        for card in prev.get("cards") or []:
            cid = (card or {}).get("id")
            pid = (card or {}).get("productId")
            if cid and pid:
                prev_ids[cid] = str(pid)
            if cid:
                prev_links[cid] = {k: card[k] for k in ("pricechartingUrl", "cardmarketUrl", "collectrUrl") if card.get(k)}
    out_cards = []
    missing = 0
    for raw in raw_cards:
        existing = prev_ids.get(str(raw.get("id") or "")) or lookup.product_id_from_url(
            str(raw.get("tcgplayerUrl") or "")
        )
        if existing:
            pid = existing
        else:
            pid = resolve_product_id(raw)
            if not pid:
                missing += 1
        out_cards.append(slim_card({**prev_links.get(str(raw.get("id") or ""), {}), **raw}, pid))
    pokemon = data.get("pokemon") if isinstance(data.get("pokemon"), dict) else {}
    name = str(pokemon.get("name") or "").strip()
    slug = str(pokemon.get("slug") or key.split("-", 1)[-1]).strip()
    number = pokemon.get("number")
    if not name:
        name = slug.replace("-", " ").title()
    if not isinstance(number, int):
        try:
            number = int(key.split("-", 1)[0])
        except ValueError:
            number = 0
    counts = data.get("counts") if isinstance(data.get("counts"), dict) else {}
    unique = counts.get("cards") or len({c.get("id") or i for i, c in enumerate(raw_cards)})
    # Prefer unique cardId count when present
    card_ids = {c.get("cardId") or c.get("id") for c in raw_cards}
    if card_ids:
        unique = len(card_ids)
    return {
        "key": key,
        "name": name,
        "slug": slug,
        "number": number,
        "counts": {"cards": unique, "variants": len(out_cards)},
        "cards": out_cards,
        "_missingIds": missing,
    }


def attach_tcgdex(cards: list[dict], pictures: dict[str, str]) -> bool:
    """Give each card its TCGdex stand-in picture ("tcgdex": "en/swsh/swsh4/030",
    search/tcgdex_pictures.py) or take a stale one away. True if any changed."""
    changed = False
    for card in cards:
        path = pictures.get(str(card.get("id") or ""), "")
        if path and card.get("tcgdex") != path:
            card["tcgdex"] = path
            changed = True
        elif not path and "tcgdex" in card:
            del card["tcgdex"]
            changed = True
    return changed


def build(out_dir: Path, force: bool, workers: int) -> None:
    data_dir = out_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    raw_dir = out_dir / "raw"
    etag_path = data_dir / "_etags.json"
    etags = load_json(etag_path) if not force else {}
    if not isinstance(etags, dict):
        etags = {}

    keys = candidate_keys()
    log(f"Probing {len(keys)} candidate data files…")

    # Skip probe if we already have a slim file and an etag and not force:
    # still revalidate with If-None-Match would be ideal; for weekly refresh we
    # re-GET and let the CDN be fast. To stay gentle, use If-None-Match.
    to_probe = keys[:]

    def fetch_one(key: str):
        url = DATA_URL.format(key=key)
        headers = {}
        prev_etag = etags.get(key) or ""
        slim_path = data_dir / f"{key}.json"
        if prev_etag and slim_path.is_file() and not force:
            headers["If-None-Match"] = prev_etag
        try:
            with http_open(url, timeout=25, headers=headers, retries=3) as resp:
                if getattr(resp, "status", 200) == 304:
                    return key, "cached", prev_etag, None
                etag = resp.headers.get("ETag") or prev_etag
                data = json.loads(resp.read().decode("utf-8"))
                if not isinstance(data, dict) or not isinstance(data.get("cards"), list):
                    return key, "bad", etag, None
                # for build_details.py, so it doesn't download the file again
                raw_dir.mkdir(parents=True, exist_ok=True)
                with gzip.open(raw_dir / f"{key}.json.gz", "wt", encoding="utf-8") as fh:
                    json.dump(data, fh, ensure_ascii=False)
                return key, "fresh", etag, data
        except urllib.error.HTTPError as exc:
            if exc.code == 304:
                return key, "cached", prev_etag, None
            if exc.code == 404:
                return key, "miss", "", None
            return key, f"http{exc.code}", "", None
        except RateLimited:
            return key, "stopped", "", None
        except Exception as exc:
            return key, f"err:{exc}", "", None

    hits = 0
    misses = 0
    cached_n = 0
    errors = 0
    stopped = 0
    fresh_data: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futs = [pool.submit(fetch_one, key) for key in to_probe]
        done = 0
        for fut in as_completed(futs):
            key, status, etag, data = fut.result()
            done += 1
            if done % 100 == 0 or done == len(to_probe):
                log(f"  probed {done}/{len(to_probe)} (found {hits + cached_n}, miss {misses})")
            if status == "miss":
                misses += 1
                etags.pop(key, None)
                continue
            if status == "cached":
                cached_n += 1
                if etag:
                    etags[key] = etag
                continue
            if status == "fresh" and data is not None:
                hits += 1
                fresh_data[key] = data
                if etag:
                    etags[key] = etag
                continue
            if status == "stopped":
                stopped += 1
                continue
            errors += 1
            log(f"  {key}: {status}")

    log(f"Probe done: {hits} downloaded, {cached_n} unchanged, {misses} missing, {errors} errors.")
    if stopped:
        log(f"  PokéCottage answered 429: {stopped} not asked; their files stay as they were.")

    # Slim every species we have (fresh + already on disk).
    all_keys = sorted(set(fresh_data) | {p.stem for p in data_dir.glob("*-*.json")})
    log(f"Writing slim files for {len(all_keys)} species (resolving missing TCGplayer ids)…")
    pictures = tcgdex_pictures.load()
    with_tcgdex = 0
    index_species = []
    total_cards = 0
    total_priced_ids = 0
    for i, key in enumerate(all_keys, 1):
        slim_path = data_dir / f"{key}.json"
        prev = load_json(slim_path)
        source = fresh_data.get(key)  # None: already slimmed and unchanged upstream
        if source is not None:
            slim = slim_species(source, key, prev if isinstance(prev, dict) else None)
            missing = slim.pop("_missingIds", 0)
            attach_tcgdex(slim["cards"], pictures)
            write_json(slim_path, slim)
            if missing:
                log(f"  {key}: {missing} cards still have no product id")
        else:
            slim = prev if isinstance(prev, dict) else None
            if not slim:
                continue
            if attach_tcgdex(slim.get("cards") or [], pictures):
                write_json(slim_path, slim)
        cards = slim.get("cards") or []
        with_tcgdex += sum(1 for c in cards if c.get("tcgdex"))
        total_cards += len(cards)
        total_priced_ids += sum(1 for c in cards if c.get("productId"))
        index_species.append(
            {
                "key": slim.get("key") or key,
                "name": slim.get("name") or key,
                "slug": slim.get("slug") or key.split("-", 1)[-1],
                "number": slim.get("number") or 0,
                "cards": (slim.get("counts") or {}).get("cards") or len(cards),
                "variants": len(cards),
            }
        )
        if i % 50 == 0 or i == len(all_keys):
            log(f"  slimmed {i}/{len(all_keys)}")

    index_species.sort(key=lambda s: (s.get("number") or 9999, s.get("name") or ""))
    index = {
        "updated": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "species": index_species,
        "counts": {
            "species": len(index_species),
            "variants": total_cards,
            "withProductId": total_priced_ids,
            "withTcgdexPicture": with_tcgdex,
        },
    }
    write_json(data_dir / "index.json", index, pretty=True)
    write_json(etag_path, etags)
    bytes_total = sum(p.stat().st_size for p in data_dir.glob("*.json") if p.name != "_etags.json")
    log(
        f"Done: {len(index_species)} species, {total_cards} variants, "
        f"{total_priced_ids} with a product id, data/ {bytes_total/1024/1024:.2f} MB"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the site's card list from PokéCottage's master sets.")
    parser.add_argument("--out", default=str(HERE / "dist"), help="output folder (data/ and raw/ go in it)")
    parser.add_argument("--force", action="store_true", help="Ignore ETags and rebuild everything")
    parser.add_argument("--workers", type=int, default=4, help="Parallel download workers (default 4)")
    args = parser.parse_args()
    out_dir = Path(args.out).expanduser().resolve()
    if (ROOT / "cache" / "pages-repo") in out_dir.parents or out_dir == ROOT / "cache" / "pages-repo":
        raise SystemExit("refusing to write into cache/pages-repo")
    out_dir.mkdir(parents=True, exist_ok=True)
    build(out_dir, force=args.force, workers=args.workers)


if __name__ == "__main__":
    main()
