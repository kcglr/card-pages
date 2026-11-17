"""Where the site's daily prices come from: one adapter per price source.

Every source answers the same question, "the newest day's prices", in one
shape:

    (day, {productId: {subtype: [market cents, direct cents]}})

- productId is TCGplayer's product id, the one each printing carries in
  data/<key>.json.
- subtype is TCGplayer's subtype name ("Holofoil", "Reverse Holofoil",
  "1st Edition Normal" ...), which search/price-pick.js matches to a printing.
- market is the market price from sales; direct is the cheapest TCGplayer
  Direct listing. Either may be None, never both.

search/build_prices.py turns that into the site's files and knows nothing
else about the source, so a licensed feed can replace TCGCSV by adding one
function here and listing it in SOURCES. The browser never calls a source;
it reads only the static files.

Today's only source is TCGCSV's daily archive (tcgcsv.com): one download a
day from a scheduled job, saved in the cache so a re-run downloads nothing.
TCGCSV asks not to be called from user-facing apps; nothing here is. If a
download fails, or TCGCSV answers 429 (too many requests), it stops asking
and uses the newest saved day instead.
"""
from __future__ import annotations

import gzip
import json
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_history as bh  # noqa: E402  (archive URL, download, extract, honest User-Agent)

CACHE_VERSION = 1
DAYS_BACK = 3
KEEP_DAYS = 7  # saved days older than this are removed


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def cents(value) -> int | None:
    try:
        v = float(value or 0)
    except (TypeError, ValueError):
        return None
    return max(1, round(v * 100)) if v > 0 else None


# --- the cache, shared by every source -------------------------------------

def day_file(cache: Path, d: date) -> Path:
    return cache / f"{d.isoformat()}.json.gz"


def load_day(cache: Path, d: date) -> dict | None:
    path = day_file(cache, d)
    if not path.is_file():
        return None
    try:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    return data if data.get("v") == CACHE_VERSION else None


def save_day(cache: Path, d: date, prices: dict) -> None:
    cache.mkdir(parents=True, exist_ok=True)
    tmp = day_file(cache, d).with_suffix(".tmp")
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        json.dump({"v": CACHE_VERSION, "day": d.isoformat(), "prices": prices}, f, separators=(",", ":"))
    tmp.replace(day_file(cache, d))
    for old in cache.glob("*.json.gz"):
        try:
            if (d - date.fromisoformat(old.name[:10])).days > KEEP_DAYS:
                old.unlink()
        except ValueError:
            continue


# --- TCGCSV ----------------------------------------------------------------

def read_tcgcsv(root: Path) -> dict[str, dict[str, list]]:
    """Prices from an extracted TCGCSV archive day
    (<root>/<date>/<category>/<group>/prices), Pokémon categories only."""
    out: dict[str, dict[str, list]] = {}
    for day_dir in sorted(p for p in root.iterdir() if p.is_dir()):
        for cat in bh.CATEGORIES:
            for path in sorted((day_dir / cat).glob("*/prices")):
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                for row in (data.get("results") or []) if isinstance(data, dict) else []:
                    if not isinstance(row, dict):
                        continue
                    pid = str(row.get("productId") or "")
                    if not pid.isdigit():
                        continue
                    pair = [cents(row.get("marketPrice")), cents(row.get("directLowPrice"))]
                    if pair == [None, None]:
                        continue
                    out.setdefault(str(int(pid)), {})[str(row.get("subTypeName") or "")] = pair
    return out


def newest_saved(cache: Path, today: date, days_back: int = DAYS_BACK) -> tuple[date, dict] | None:
    for back in range(days_back + 1):
        d = today - timedelta(days=back)
        saved = load_day(cache, d)
        if saved is not None:
            return d, saved["prices"]
    return None


def tcgcsv(today: date, cache: Path, saved_ok: bool = False, fetch=None, unpack=None,
           days_back: int = DAYS_BACK) -> tuple[date, dict]:
    """The newest day with Pokémon prices, from `today` back `days_back`
    days: saved, else downloaded. With `saved_ok` (the weekly catalog job,
    after the daily one), any saved day in that range is used without asking.
    A failed download stops the asking. Raises SystemExit when there's none."""
    if saved_ok:
        found = newest_saved(cache, today, days_back)
        if found:
            return found
    fetch = fetch or bh.download
    unpack = unpack or bh.extract
    for back in range(days_back + 1):
        d = today - timedelta(days=back)
        saved = load_day(cache, d)
        if saved is not None:
            return d, saved["prices"]
        with tempfile.TemporaryDirectory(prefix="tcgcsv-") as tmp:
            archive = Path(tmp) / "prices.7z"
            try:
                ok = fetch(bh.ARCHIVE_URL.format(day=d.isoformat()), archive)
            except RuntimeError as exc:  # bh.RateLimited included
                log(f"{d}: {exc}; not asking again")
                found = newest_saved(cache, d - timedelta(days=1), days_back - back - 1) if back < days_back else None
                if found:
                    return found
                raise SystemExit(f"no saved prices to fall back on after: {exc}") from exc
            if not ok:
                log(f"{d}: no archive yet")
                continue
            out = Path(tmp) / "x"
            out.mkdir()
            unpack(archive, out)
            prices = read_tcgcsv(out)
        if not prices:
            log(f"{d}: no Pokémon prices in the archive")
            continue
        save_day(cache, d, prices)
        log(f"{d}: {len(prices)} products priced")
        return d, prices
    raise SystemExit(f"no TCGCSV price archive from {today - timedelta(days=days_back)} to {today}")


# A source is called as source(today, cache_folder, saved_ok) and returns
# (day, prices).
SOURCES = {"tcgcsv": tcgcsv}
