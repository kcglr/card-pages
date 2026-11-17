"""Downloads and readers for our own card list (search/build_catalog.py).

Two open sources, each saved in its own folder under cache/own-catalog/:

- TCGdex: the whole cards-database as one GitHub zip (about 45 MB, one
  request). Re-runs send the saved ETag, so an unchanged zip costs a 304.
  Only literal fields are read from its TypeScript files; nothing is run.
- TCGplayer, through TCGCSV: group lists, products and prices for
  categories 3 (Pokémon) and 85 (Pokémon Japan). As TCGCSV's guidelines ask
  (tcgcsv.com/docs): last-updated.txt first, at most one sync a day, gzip,
  our own User-Agent, one request at a time 100–350 ms apart, and later runs
  fetch only the groups whose `modifiedOn` changed, with If-Modified-Since.

Every request sends USER_AGENT.
"""
from __future__ import annotations

import gzip
import hashlib
import json
import posixpath
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
# Say who we are, as TCGCSV's guidelines ask, instead of passing for a browser.
USER_AGENT = "Pullfolio-catalog/1.0 (+https://kcglr.github.io/card-pages)"
CACHE = ROOT / "cache" / "own-catalog"
TCGDEX_ZIP_URL = "https://codeload.github.com/tcgdex/cards-database/zip/refs/heads/master"
TCGCSV = "https://tcgcsv.com"
LAST_UPDATED_URL = TCGCSV + "/last-updated.txt"
GROUPS_URL = TCGCSV + "/tcgplayer/{cat}/groups"
PRODUCTS_URL = TCGCSV + "/tcgplayer/{cat}/{group}/products"
PRICES_URL = TCGCSV + "/tcgplayer/{cat}/{group}/prices"
CATEGORIES = (3, 85)
GAP_SECONDS = 0.25  # TCGCSV asks for about 100 ms; we stay inside 100-350 ms
MIN_SYNC_HOURS = 20  # at most one sync a day
PARSER_VERSION = 4


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def read_json(path: Path, default=None):
    try:
        if path.suffix == ".gz":
            return json.loads(gzip.decompress(path.read_bytes()).decode("utf-8"))
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path: Path, data, pretty: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    text = json.dumps(data, ensure_ascii=False, indent=1 if pretty else None,
                      separators=None if pretty else (",", ":")) + "\n"
    if path.suffix == ".gz":
        tmp.write_bytes(gzip.compress(text.encode("utf-8"), mtime=0))
    else:
        tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


class Http:
    """One request at a time, at least `gap` seconds apart, our User-Agent,
    gzip, and conditional GETs. `opener` is swapped out in tests."""

    def __init__(self, gap: float = GAP_SECONDS, opener=None, sleep=time.sleep, clock=time.monotonic):
        self.gap = gap
        self.opener = opener or urllib.request.urlopen
        self.sleep = sleep
        self.clock = clock
        self.last = 0.0
        self.count = 0
        self.log: list[tuple[str, int]] = []

    def get(self, url: str, headers: dict | None = None, timeout: int = 60, retries: int = 4):
        """Returns (status, response headers, body bytes); status 304 has no body.
        404 comes back as a status, other failures raise after `retries`."""
        hdrs = {"User-Agent": USER_AGENT, "Accept-Encoding": "gzip", "Accept": "*/*"}
        hdrs.update(headers or {})
        last_error: Exception | None = None
        backoff = 0.0
        for attempt in range(retries):
            wait = self.last + self.gap - self.clock()
            if wait > 0:
                self.sleep(wait)
            self.count += 1
            try:
                req = urllib.request.Request(url, headers=hdrs)
                with self.opener(req, timeout=timeout) as resp:
                    body = resp.read()
                    if (resp.headers.get("Content-Encoding") or "").lower() == "gzip":
                        body = gzip.decompress(body)
                    status = getattr(resp, "status", 200) or 200
                    self.log.append((url, status))
                    return status, dict(resp.headers.items()), body
            except urllib.error.HTTPError as exc:
                self.log.append((url, exc.code))
                if exc.code in (304, 404):
                    return exc.code, dict(exc.headers.items()) if exc.headers else {}, b""
                last_error = exc
                if exc.code not in (408, 429, 500, 502, 503, 504):
                    raise
                if exc.code == 429:  # too many requests: wait as asked, else long
                    backoff = retry_after(exc.headers, 30.0 * (attempt + 1))
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                self.log.append((url, 0))
                last_error = exc
            finally:
                self.last = self.clock()
            if attempt < retries - 1:
                self.sleep(backoff or 2.0 * (attempt + 1) ** 2)
                backoff = 0.0
        raise RuntimeError(f"GET {url} failed: {last_error}") from last_error


def retry_after(headers, default: float, cap: float = 300.0) -> float:
    """Seconds a 429 asks us to wait (Retry-After), else `default`."""
    try:
        value = float((headers or {}).get("Retry-After") or 0)
    except (TypeError, ValueError):
        value = 0
    return min(cap, value if value > 0 else default)


# ---------------------------------------------------------------- TCGdex zip

def fetch_tcgdex_zip(folder: Path, http: Http, force: bool = False) -> dict:
    """Download (or revalidate) the TCGdex zip into `folder`. Returns
    {"path", "status": "new"|"same", "etag"}."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "cards-database.zip"
    meta_path = folder / "zip-meta.json"
    meta = read_json(meta_path, {}) or {}
    headers = {}
    if path.is_file() and not force:
        if meta.get("etag"):
            headers["If-None-Match"] = meta["etag"]
        if meta.get("lastModified"):
            headers["If-Modified-Since"] = meta["lastModified"]
    status, resp_headers, body = http.get(TCGDEX_ZIP_URL, headers=headers, timeout=300)
    if status == 304:
        meta["checked"] = now_iso()
        write_json(meta_path, meta, pretty=True)
        return {"path": path, "status": "same", "etag": meta.get("etag", "")}
    if status != 200 or not body.startswith(b"PK"):
        raise RuntimeError(f"TCGdex zip: unexpected answer {status}")
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(body)
    tmp.replace(path)
    meta = {"etag": resp_headers.get("ETag") or resp_headers.get("Etag") or "",
            "lastModified": resp_headers.get("Last-Modified") or "",
            "sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body),
            "fetched": now_iso(), "checked": now_iso()}
    write_json(meta_path, meta, pretty=True)
    return {"path": path, "status": "new", "etag": meta["etag"]}


def _literal(source: str, key: str, default=None):
    """One top-level JSON5 literal of a TCGdex file, or `default`. Expressions
    (an imported Set, a variable) are refused, never evaluated."""
    import json5

    matches = list(re.finditer(r"(?m)^\t" + re.escape(key) + r"\s*:", source))
    if not matches:
        return default
    if len(matches) != 1:
        raise ValueError("duplicate field " + key)
    if re.match(r"\s*undefined\s*(?:,|\}|$)", source[matches[0].end():]):
        return default
    value, error, end = json5.parse(source, start=matches[0].end(), consume_trailing=False,
                                   allow_duplicate_keys=False)
    if error or not re.match(r"\s*(?:,|\}|$)", source[end:]):
        raise ValueError("not a literal: " + key)
    return value


def _import_path(source: str, name: str, here: str) -> str:
    match = re.search(r"import\s+" + name + r"\s+from\s+((?:\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'))", source)
    if not match:
        return ""
    import json5

    ref = json5.loads(match.group(1))
    path = posixpath.normpath(posixpath.join(posixpath.dirname(here), ref))
    return path if path.endswith(".ts") else path + ".ts"


CARD_FIELDS = ("name", "illustrator", "rarity", "category", "dexId", "variants", "thirdParty", "suffix", "stage")
SET_FIELDS = ("id", "name", "cardCount", "releaseDate", "thirdParty", "abbreviations", "tcgOnline")


def parse_tcgdex_zip(zip_path: Path, cache_path: Path | None = None) -> dict:
    """Every English and Japanese card of the zip as plain dicts:
    {"sha256", "sets": {set_key: {...}}, "cards": [...], "errors": [...]}.
    The result is cached beside the zip and reused while the zip is the same."""
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    cache_path = cache_path or zip_path.with_name("parsed.json.gz")
    saved = read_json(cache_path)
    if isinstance(saved, dict) and saved.get("sha256") == digest and saved.get("parser") == PARSER_VERSION:
        return saved
    sets: dict[str, dict] = {}
    series: dict[str, dict] = {}
    cards: list[dict] = []
    errors: list[dict] = []
    with ZipFile(zip_path) as z:
        names = z.namelist()
        files = [n for n in names if re.match(r"[^/]+/data(?:-asia)?/[^/]+/[^/]+/[^/]+\.ts$", n)]
        for n, path in enumerate(files, 1):
            if n % 5000 == 0:
                log(f"  TCGdex: read {n}/{len(files)} card files")
            source = z.read(path).decode("utf-8")
            if "const card" not in source:
                continue
            asia = "/data-asia/" in path
            try:
                set_path = _import_path(source, "Set", path)
                if not set_path:
                    continue
                if set_path not in sets:
                    set_source = z.read(set_path).decode("utf-8")
                    meta = {k: _literal(set_source, k) for k in SET_FIELDS}
                    serie_path = _import_path(set_source, "serie", set_path)
                    if serie_path and serie_path not in series:
                        serie_source = z.read(serie_path).decode("utf-8")
                        series[serie_path] = {"id": _literal(serie_source, "id"),
                                              "name": _literal(serie_source, "name", {})}
                    serie = series.get(serie_path) or {}
                    meta["serie"] = {"id": serie.get("id") or "", "name": serie.get("name") or {}}
                    meta["asia"] = asia
                    meta["folder"] = posixpath.dirname(set_path).split("/", 1)[-1]
                    sets[set_path] = meta
                card = {}
                for k in CARD_FIELDS:  # one odd field loses that field, not the card
                    try:
                        card[k] = _literal(source, k)
                    except ValueError as exc:
                        errors.append({"file": path, "error": str(exc)})
                card["localId"] = urllib.parse.unquote(posixpath.basename(path)[:-3])
                card["set"] = set_path
                card["asia"] = asia
                cards.append({k: v for k, v in card.items() if v not in (None, "", [], {})})
            except (ValueError, KeyError, TypeError, IndexError) as exc:
                errors.append({"file": path, "error": str(exc)})
        license_name = next((n for n in names if n.endswith("/LICENSE")), None)
        license_text = z.read(license_name).decode("utf-8", "replace") if license_name else ""
    result = {"sha256": digest, "parser": PARSER_VERSION, "sets": sets, "cards": cards,
              "errors": errors, "license": license_text}
    write_json(cache_path, result)
    return result


# ---------------------------------------------------------------- TCGdex live API

TCGDEX_API = "https://api.tcgdex.net/v2"
LIVE_DAYS = 180  # sets released this recently that the zip lacks come from the live API


def _safe_name(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", str(text or "")) or "_"


def fetch_tcgdex_live(folder: Path, http: "Http | None", tdx: dict, lang: str = "en",
                      today=None, days: int = LIVE_DAYS) -> dict:
    """Sets on TCGdex's live API that the zip lacks, or has fewer cards of.
    The zip can trail the API by days when a set comes out.

    One request for the set list (with the saved ETag), then one per such
    set, saved under `folder` and asked again only when the list shows a
    different card count. With `http` None nothing is asked and the saved
    answers are used. Sets released in the last `days` days are returned for
    the build; older ones (odd extras such as TCGdex's "Jumbo cards") are only
    listed. Returns {"sets": [set], "older": [...], "requests", "failed"}."""
    folder = folder / lang
    folder.mkdir(parents=True, exist_ok=True)
    meta_path = folder / "meta.json"
    list_path = folder / "sets.json"
    meta = read_json(meta_path, {}) or {}
    start = http.count if http else 0
    listing = read_json(list_path, []) or []
    if http:
        headers = {"If-None-Match": meta["etag"]} if meta.get("etag") and list_path.is_file() else {}
        status, resp_headers, body = http.get(f"{TCGDEX_API}/{lang}/sets", headers=headers, timeout=60)
        if status == 200:
            listing = json.loads(body.decode("utf-8"))
            write_json(list_path, listing)
            # the API spells it "Etag"
            meta["etag"] = next((v for k, v in resp_headers.items() if k.lower() == "etag"), "")
        elif status != 304:
            raise RuntimeError(f"TCGdex API: set list answered {status}")
        meta["checked"] = now_iso()
        write_json(meta_path, meta, pretty=True)
    asia = lang != "en"
    zip_ids = {m.get("id"): path for path, m in tdx["sets"].items() if bool(m.get("asia")) == asia}
    in_zip: dict[str, int] = {}
    for card in tdx["cards"]:
        in_zip[card["set"]] = in_zip.get(card["set"], 0) + 1
    today = today or datetime.now(timezone.utc).date()
    out = {"sets": [], "older": [], "requests": 0, "failed": []}
    for entry in listing if isinstance(listing, list) else []:
        sid = str(entry.get("id") or "")
        total = int((entry.get("cardCount") or {}).get("total") or 0)
        have = in_zip.get(zip_ids.get(sid, ""), 0)
        if not sid or (sid in zip_ids and total <= have):
            continue
        path = folder / "sets" / f"{_safe_name(sid)}.json"
        saved = read_json(path)
        if http and not (isinstance(saved, dict) and saved.get("_listedTotal") == total):
            status, _h, body = http.get(f"{TCGDEX_API}/{lang}/sets/{urllib.parse.quote(sid, safe='')}", timeout=60)
            if status != 200:
                out["failed"].append(sid)
                continue
            saved = json.loads(body.decode("utf-8"))
            saved["_listedTotal"] = total
            write_json(path, saved)
        if not isinstance(saved, dict):
            continue
        released = str(saved.get("releaseDate") or "")[:10]
        try:
            age = (today - datetime.strptime(released, "%Y-%m-%d").date()).days
        except ValueError:
            age = None
        info = {"id": sid, "name": saved.get("name") or "", "released": released,
                "cards": len(saved.get("cards") or []), "inZip": have, "zipPath": zip_ids.get(sid, "")}
        if age is not None and age <= days:
            out["sets"].append({**saved, "_zipPath": zip_ids.get(sid, ""), "_lang": lang})
        else:
            out["older"].append(info)
    out["requests"] = (http.count - start) if http else 0
    return out


# ---------------------------------------------------------------- TCGCSV

def _meta_path(folder: Path) -> Path:
    return folder / "sync-meta.json"


def sync_tcgcsv(folder: Path, http: Http, categories=CATEGORIES, with_prices: bool = True,
                force: bool = False, now=None) -> dict:
    """Bring cache/own-catalog/tcgcsv up to date. Returns a small report."""
    folder.mkdir(parents=True, exist_ok=True)
    meta = read_json(_meta_path(folder), {}) or {}
    meta.setdefault("urls", {})
    meta.setdefault("groups", {})
    now = now or datetime.now(timezone.utc)
    report = {"requests": 0, "skipped": False, "changedGroups": [], "notModified": 0, "missing": []}
    start = http.count

    def have_all() -> bool:
        for cat in categories:
            if not (folder / f"groups-{cat}.json").is_file():
                return False
        return all((folder / "products" / f"{key}.json.gz").is_file() for key in meta["groups"])

    last_sync = meta.get("synced")
    if last_sync and not force and have_all():
        age = now - datetime.strptime(last_sync, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        if age.total_seconds() < MIN_SYNC_HOURS * 3600:
            report["skipped"] = "synced less than a day ago"
            return report

    status, _h, body = http.get(LAST_UPDATED_URL, timeout=30)
    stamp = body.decode("utf-8", "replace").strip() if status == 200 else ""
    report["lastUpdated"] = stamp
    if stamp and stamp == meta.get("lastUpdated") and not force and have_all():
        meta["synced"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        write_json(_meta_path(folder), meta, pretty=True)
        report["skipped"] = "last-updated.txt unchanged"
        report["requests"] = http.count - start
        return report

    def conditional(url: str, path: Path):
        """GET with If-Modified-Since; saves a 200 to `path`. Returns status."""
        headers = {}
        saved = meta["urls"].get(url) or {}
        if path.is_file() and not force and saved.get("lastModified"):
            headers["If-Modified-Since"] = saved["lastModified"]
        status, resp_headers, body = http.get(url, headers=headers)
        if status == 304:
            report["notModified"] += 1
            return 304
        if status == 404:
            report["missing"].append(url)
            return 404
        data = json.loads(body.decode("utf-8"))
        write_json(path, data)
        meta["urls"][url] = {"lastModified": resp_headers.get("Last-Modified") or ""}
        return 200

    for cat in categories:
        groups_path = folder / f"groups-{cat}.json"
        conditional(GROUPS_URL.format(cat=cat), groups_path)
        groups = (read_json(groups_path, {}) or {}).get("results") or []
        for group in groups:
            gid = int(group.get("groupId") or 0)
            if not gid:
                continue
            key = f"{cat}-{gid}"
            modified = str(group.get("modifiedOn") or "")
            known = meta["groups"].get(key) or {}
            products_path = folder / "products" / f"{key}.json.gz"
            prices_path = folder / "prices" / f"{key}.json.gz"
            need_prices = with_prices and not prices_path.is_file()
            if not force and known.get("modifiedOn") == modified and products_path.is_file() and not need_prices:
                continue
            got = conditional(PRODUCTS_URL.format(cat=cat, group=gid), products_path)
            if with_prices and got != 404:
                conditional(PRICES_URL.format(cat=cat, group=gid), prices_path)
            if got == 200:
                report["changedGroups"].append(key)
            meta["groups"][key] = {"modifiedOn": modified, "name": group.get("name") or ""}
            if (http.count - start) % 50 == 0:
                write_json(_meta_path(folder), meta, pretty=True)
                log(f"  TCGCSV: {http.count - start} requests")
    meta["lastUpdated"] = stamp
    meta["synced"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    write_json(_meta_path(folder), meta, pretty=True)
    report["requests"] = http.count - start
    return report


def load_tcgcsv(folder: Path, categories=CATEGORIES) -> dict:
    """{"groups": {cat: [group]}, "products": {(cat, gid): [product]},
    "subtypes": {productId: {subtype: has_market_price}}}"""
    out = {"groups": {}, "products": {}, "subtypes": {}}
    for cat in categories:
        groups = (read_json(folder / f"groups-{cat}.json", {}) or {}).get("results") or []
        out["groups"][cat] = groups
        for group in groups:
            gid = int(group.get("groupId") or 0)
            data = read_json(folder / "products" / f"{cat}-{gid}.json.gz", {}) or {}
            out["products"][(cat, gid)] = list(data.get("results") or [])
            for row in (read_json(folder / "prices" / f"{cat}-{gid}.json.gz", {}) or {}).get("results") or []:
                pid = str(row.get("productId") or "")
                sub = str(row.get("subTypeName") or "")
                if pid and sub:
                    priced = any(row.get(k) for k in ("marketPrice", "lowPrice", "midPrice", "directLowPrice"))
                    out["subtypes"].setdefault(pid, {})[sub] = bool(priced) or out["subtypes"].get(pid, {}).get(sub, False)
    return out


def history_subtypes(folder: Path, weeks: int = 0, out: dict[str, set[str]] | None = None) -> dict[str, set[str]]:
    """Subtypes that had a market price, from either kind of history
    search/build_history.py writes:
    - the weekly extracts it keeps (cache/tcgcsv-history/<day>.json.gz);
    - the published files (history/<key>.json), whose series are keyed
      "pid|subtype". These are on the site, so a cold cache still has them.
    `weeks` keeps only the newest extracts."""
    out = {} if out is None else out

    def add(key) -> None:
        pid, _, sub = str(key).partition("|")
        if pid and sub:
            out.setdefault(pid, set()).add(sub)

    if not folder.is_dir():
        return out
    files = sorted(folder.glob("*.json.gz"))
    if weeks:
        files = files[-weeks:]
    for path in files:
        for key in ((read_json(path, {}) or {}).get("prices") or {}):
            add(key)
    for path in sorted(folder.glob("*.json")):
        data = read_json(path, {}) or {}
        series = data.get("s") if isinstance(data, dict) else None
        for key, values in (series or {}).items():
            if isinstance(values, list) and any(v is not None for v in values[1:]):
                add(key)
    return out


def extended(product: dict, name: str) -> str:
    for item in product.get("extendedData") or []:
        if isinstance(item, dict) and str(item.get("name") or "").lower() == name.lower():
            return str(item.get("value") or "")
    return ""
