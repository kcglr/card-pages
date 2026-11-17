#!/usr/bin/env python3
"""Build each printing's TCGplayer market price history, week by week.

The price service the site uses has only today's prices. TCGCSV (tcgcsv.com)
keeps a 7z archive of every TCGplayer price for each day since 2024-02-08,
and permission to use it is implicit (their FAQ). This takes one day a week,
Mondays from 2024-02-12, keeps the two Pokémon categories (3 English, 85
Japanese) and writes dist/history/<key>.json for each Pokémon, with every
product id its data file uses:

    {"v": 1, "start": "2024-02-12", "step": 7, "n": 145,
     "s": {"610377|Holofoil": [96, 31, 30, null, 32, ...], ...}}

A series is keyed by product id and TCGplayer subtype, so the site can pick
the same row it prices the card with today. Its first number is the week it
starts on (an index into the Mondays), and the rest are the market price in
cents, null for a week without one. Only TCGplayer's market price (from
sales) is kept: the mid price can be a single listing ($989.99 for a new
card, $100,000 for a Base Set Charizard). One series per line, so a week's
update is a small git diff.

Each Monday's prices are kept in cache/tcgcsv-history/<date>.json.gz, so a
re-run downloads only the new weeks. If a Monday's archive is missing, the
day before stands in (up to three days back).

    python search/build_history.py                  # every Pokémon
    python search/build_history.py --only 134-vaporeon
    python search/build_history.py --until 2026-11-16

Extracting needs the 7z command (p7zip; GitHub's Ubuntu runners have it) or
the py7zr package.
"""
from __future__ import annotations

import argparse
import gzip
from array import array
import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

FIRST = date(2024, 2, 12)  # the first Monday in TCGCSV's archive (it starts 2024-02-08)
ARCHIVE_URL = "https://tcgcsv.com/archive/tcgplayer/prices-{day}.ppmd.7z"
CATEGORIES = ("3", "85")  # Pokémon, Pokémon Japan
USER_AGENT = "Pullfolio-history/1.0 (+https://kcglr.github.io/card-pages)"
STAND_IN_DAYS = 3
VERSION = 1
CACHE_VERSION = 2  # 1 kept the mid price when there was no market price


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def mondays(until: date, first: date = FIRST) -> list[date]:
    """Every Monday from `first` up to and including `until`."""
    out = []
    d = first
    while d <= until:
        out.append(d)
        d += timedelta(days=7)
    return out


def cents(row: dict) -> int | None:
    """The market price in cents, else None."""
    try:
        value = float(row.get("marketPrice") or 0)
    except (TypeError, ValueError):
        value = 0
    return max(1, round(value * 100)) if value > 0 else None


def read_prices(root: Path) -> dict[str, int]:
    """{"<productId>|<subTypeName>": cents} from an extracted archive day:
    <root>/<date>/<category>/<group>/prices, Pokémon categories only."""
    out: dict[str, int] = {}
    for day_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        for cat in CATEGORIES:
            for path in sorted((day_dir / cat).glob("*/prices")):
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                for row in (data.get("results") or []) if isinstance(data, dict) else []:
                    pid = str(row.get("productId") or "") if isinstance(row, dict) else ""
                    if not pid.isdigit():
                        continue
                    value = cents(row)
                    if value is not None:
                        out[f'{int(pid)}|{row.get("subTypeName") or ""}'] = value
    return out


def seven_zip() -> str | None:
    """The 7z command: on the PATH, else where 7-Zip installs on Windows."""
    for name in ("7z", "7za", "7zz"):
        found = shutil.which(name)
        if found:
            return found
    for folder in (r"C:\Program Files\7-Zip", r"C:\Program Files (x86)\7-Zip"):
        exe = Path(folder) / "7z.exe"
        if exe.is_file():
            return str(exe)
    return None


def has_prices(root: Path) -> bool:
    return any(next(root.glob(f"*/{cat}/*/prices"), None) for cat in CATEGORIES)


def extract(archive: Path, dest: Path) -> None:
    """Unpack a .7z archive with the 7z command, else py7zr. With 7z, only
    the Pokémon categories (a third of the time); everything if that
    pattern ever matches nothing."""
    tool = seven_zip()
    if tool:
        base = [tool, "x", "-y", "-bso0", "-bsp0", f"-o{dest}", str(archive)]
        subprocess.run(base + ["-r"] + [f"*/{cat}/*" for cat in CATEGORIES], check=True)
        if not has_prices(dest):
            subprocess.run(base, check=True)
        return
    try:
        import py7zr  # type: ignore
    except ImportError as exc:
        raise SystemExit("Extracting needs the 7z command or the py7zr package") from exc
    with py7zr.SevenZipFile(archive) as z:
        z.extractall(path=dest)


def download(url: str, path: Path, timeout: int = 120) -> bool:
    """False when the archive doesn't exist (404)."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as res, path.open("wb") as out:
                shutil.copyfileobj(res, out)
            return True
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 404):
                return False
            last: Exception = exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = exc
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"download failed: {url}: {last}")


def day_file(cache: Path, d: date) -> Path:
    return cache / f"{d.isoformat()}.json.gz"


def load_day(cache: Path, d: date) -> dict | None:
    path = day_file(cache, d)
    if not path.is_file():
        return None
    with gzip.open(path, "rt", encoding="utf-8") as f:
        data = json.load(f)
    # A day saved by an older version is read again from its archive.
    return data if data.get("v") == CACHE_VERSION else None


def save_day(cache: Path, d: date, used: date | None, prices: dict[str, int]) -> None:
    cache.mkdir(parents=True, exist_ok=True)
    tmp = day_file(cache, d).with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        json.dump({"v": CACHE_VERSION, "day": d.isoformat(), "used": used.isoformat() if used else None, "prices": prices}, f, separators=(",", ":"))
    tmp.replace(day_file(cache, d))


def fetch_week(d: date, cache: Path, sleep: float = 0.5, fetch=None, unpack=None) -> dict:
    """One Monday's prices, from the cache or TCGCSV. A missing archive is
    stood in for by the day before (up to STAND_IN_DAYS back)."""
    saved = load_day(cache, d)
    if saved is not None:
        return saved
    fetch = fetch or download
    unpack = unpack or extract
    for back in range(STAND_IN_DAYS + 1):
        used = d - timedelta(days=back)
        with tempfile.TemporaryDirectory(prefix="tcgcsv-") as tmp:
            archive = Path(tmp) / "prices.7z"
            ok = fetch(ARCHIVE_URL.format(day=used.isoformat()), archive)
            if sleep:
                time.sleep(sleep)
            if not ok:
                continue
            out = Path(tmp) / "x"
            out.mkdir()
            unpack(archive, out)
            prices = read_prices(out)
        if not prices:
            log(f"{d}: no Pokémon prices in {used}'s archive")
            continue
        log(f"{d}: {len(prices)} prices" + (f" (from {used})" if used != d else ""))
        save_day(cache, d, used, prices)
        return {"day": d.isoformat(), "used": used.isoformat(), "prices": prices}
    log(f"{d}: no archive")
    # Not saved: a later run tries again.
    return {"day": d.isoformat(), "used": None, "prices": {}}


def collect(weeks: list, wanted: set[str]) -> dict[str, array]:
    """Every series for the wanted product ids, one value a week (-1 for a
    week without a price). Each item of `weeks` is a Monday's prices, or a
    function that loads them, so only one week's table is in memory at once."""
    n = len(weeks)
    table: dict[str, array] = {}
    for w, week in enumerate(weeks):
        prices = week() if callable(week) else week
        for key, value in prices.items():
            if key.split("|", 1)[0] in wanted:
                row = table.get(key)
                if row is None:
                    row = table[key] = array("i", [-1]) * n
                row[w] = value
    return table


def by_product(table: dict[str, array]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for key in table:
        out.setdefault(key.split("|", 1)[0], []).append(key)
    return out


def species_series(pids: set[str], table: dict[str, array], index: dict[str, list[str]], n: int | None = None) -> dict[str, list]:
    """{"pid|subtype": [first week, cents, cents|None, ...]} for these product
    ids. A series runs from its first priced week to its last, within the
    first `n` weeks."""
    keys = sorted((k for p in pids for k in index.get(p, ())), key=lambda k: (int(k.split("|", 1)[0]), k))
    out: dict[str, list] = {}
    for key in keys:
        values = table[key][:n] if n is not None else table[key]
        idx = [i for i, v in enumerate(values) if v >= 0]
        if not idx:
            continue
        first, last = idx[0], idx[-1]
        out[key] = [first] + [v if v >= 0 else None for v in values[first:last + 1]]
    return out


def file_text(start: date, n: int, series: dict[str, list]) -> str:
    head = json.dumps({"v": VERSION, "start": start.isoformat(), "step": 7, "n": n}, separators=(",", ":"))[:-1]
    lines = [json.dumps(k, ensure_ascii=False) + ":" + json.dumps(v, separators=(",", ":")) for k, v in series.items()]
    return head + ',"s":{\n' + ",\n".join(lines) + ("\n" if lines else "") + "}}\n"


def write_text(path: Path, text: str) -> bool:
    if path.is_file() and path.read_text(encoding="utf-8") == text:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)
    return True


def species_pids(data_dir: Path, only: list[str] | None) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for path in sorted(data_dir.glob("*.json")):
        key = path.stem
        if key in ("index", "_etags") or (only and key not in only):
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        pids = {str(int(c["productId"])) for c in data.get("cards", []) if str(c.get("productId") or "").isdigit()}
        if pids:
            out[key] = pids
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--data", default=str(HERE / "dist" / "data"), help="folder with data/<key>.json")
    parser.add_argument("--out", default=str(HERE / "dist" / "history"))
    parser.add_argument("--cache", default=str(ROOT / "cache" / "tcgcsv-history"))
    parser.add_argument("--until", default="", help="last day to include (default: yesterday, UTC)")
    parser.add_argument("--only", nargs="*", help="species keys to write")
    parser.add_argument("--sleep", type=float, default=0.5, help="seconds between downloads")
    args = parser.parse_args()

    until = date.fromisoformat(args.until) if args.until else datetime.now(timezone.utc).date() - timedelta(days=1)
    days = mondays(until)
    cache = Path(args.cache)
    # Download what's missing first, then read the weeks back one at a time.
    have = [bool(fetch_week(d, cache, args.sleep)["prices"]) for d in days]
    # Weeks at the end that no archive covers yet are left off.
    n = max((i + 1 for i, ok in enumerate(have) if ok), default=0)
    if not n:
        raise SystemExit("no prices")

    pids = species_pids(Path(args.data), args.only)
    wanted = set().union(*pids.values()) if pids else set()
    table = collect([(lambda d=d: (load_day(cache, d) or {}).get("prices", {})) for d in days[:n]], wanted)
    index = by_product(table)
    out = Path(args.out)
    changed = 0
    for key, mine in pids.items():
        if write_text(out / f"{key}.json", file_text(FIRST, n, species_series(mine, table, index))):
            changed += 1
    log(f"{len(pids)} Pokémon, {n} weeks to {days[n - 1]}, {len(table)} series, {changed} files changed")


if __name__ == "__main__":
    main()
