"""Tests for search/build_prices.py and search/price_sources.py: the site's
daily TCGplayer prices, today from TCGCSV's archive. Nothing here touches
the network."""
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "search"))

import build_prices as bp  # noqa: E402
import price_sources as ps  # noqa: E402


def write_day(root: Path, day: str, cat: str, group: str, rows: list) -> None:
    folder = root / day / cat / group
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "prices").write_text(json.dumps({"results": rows}), encoding="utf-8")


ROWS = [
    {"productId": 45123, "subTypeName": "Unlimited Holofoil", "marketPrice": 51.86, "directLowPrice": 21.0, "midPrice": 99},
    {"productId": 45123, "subTypeName": "1st Edition Holofoil", "marketPrice": 312.49, "directLowPrice": None},
    {"productId": 777, "subTypeName": "Normal", "marketPrice": 0, "directLowPrice": 0.04},
    {"productId": 778, "subTypeName": "Normal", "marketPrice": None, "directLowPrice": None},
    {"productId": "x", "subTypeName": "Normal", "marketPrice": 1},
]


class ReadPrices(unittest.TestCase):
    def test_market_and_direct_in_cents_pokemon_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_day(root, "2026-11-16", "3", "604", ROWS)
            write_day(root, "2026-11-16", "1", "9", [{"productId": 1, "subTypeName": "Normal", "marketPrice": 5}])
            got = ps.read_tcgcsv(root)
        self.assertEqual(got, {"45123": {"Unlimited Holofoil": [5186, 2100], "1st Edition Holofoil": [31249, None]},
                               "777": {"Normal": [None, 4]}})


class Files(unittest.TestCase):
    def test_one_product_per_line_only_the_pokemons_own(self):
        prices = {"45123": {"Unlimited Holofoil": [5186, 2100]}, "777": {"Normal": [None, 4]}, "9": {"Normal": [1, 1]}}
        text = bp.file_text(date(2026, 11, 16), {"777", "45123", "555"}, prices)
        self.assertEqual(text, '{"v":1,"day":"2026-11-16","p":{\n'
                               '"777":{"Normal":[null,4]},\n'
                               '"45123":{"Unlimited Holofoil":[5186,2100]}\n'
                               '}}\n')
        self.assertEqual(json.loads(text)["p"]["777"], {"Normal": [None, 4]})
        self.assertEqual(bp.file_text(date(2026, 11, 16), {"1"}, prices), '{"v":1,"day":"2026-11-16","p":{\n}}\n')

    def test_build_writes_each_pokemon_and_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            data, out = Path(tmp) / "data", Path(tmp) / "prices"
            data.mkdir()
            (data / "134-vaporeon.json").write_text(json.dumps({"cards": [{"productId": "45123"}, {"productId": "9"},
                                                                           {"productId": ""}]}), encoding="utf-8")
            (data / "index.json").write_text("{}", encoding="utf-8")
            prices = {"45123": {"Holofoil": [100, None]}}
            report = bp.build(data, out, date(2026, 11, 16), prices)
            self.assertEqual(report, {"day": "2026-11-16", "pokemon": 1, "products": 2, "priced": 1, "changed": 1})
            self.assertEqual(json.loads((out / "134-vaporeon.json").read_text(encoding="utf-8"))["p"],
                             {"45123": {"Holofoil": [100, None]}})
            # the same day again changes nothing
            self.assertEqual(bp.build(data, out, date(2026, 11, 16), prices)["changed"], 0)


class LatestDay(unittest.TestCase):
    def test_today_else_the_day_before_then_the_cache(self):
        asked = []

        def fetch(url, path):
            asked.append(url)
            if "2026-11-17" in url:
                return False  # not out yet
            path.write_bytes(b"7z")
            return True

        def unpack(archive, out):
            write_day(out, "2026-11-16", "85", "5000", [{"productId": 444, "subTypeName": "Normal", "marketPrice": 1.5}])

        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            day, prices = ps.tcgcsv(date(2026, 11, 17), cache, False, fetch, unpack)
            self.assertEqual((day, prices), (date(2026, 11, 16), {"444": {"Normal": [150, None]}}))
            self.assertEqual(asked, [ps.bh.ARCHIVE_URL.format(day="2026-11-17"), ps.bh.ARCHIVE_URL.format(day="2026-11-16")])
            # a re-run asks for today's again, then finds the 16th saved
            asked.clear()
            self.assertEqual(ps.tcgcsv(date(2026, 11, 17), cache, False, fetch, unpack)[0], date(2026, 11, 16))
            self.assertEqual(asked, [ps.bh.ARCHIVE_URL.format(day="2026-11-17")])

    def test_no_archive_at_all_stops(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(SystemExit):
            ps.tcgcsv(date(2026, 11, 17), Path(tmp), False, lambda url, path: False, None)

    def test_saved_ok_asks_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            ps.save_day(cache, date(2026, 11, 16), {"444": {"Normal": [150, None]}})

            def fetch(url, path):
                raise AssertionError("no download with a saved day")

            self.assertEqual(ps.tcgcsv(date(2026, 11, 17), cache, True, fetch)[0], date(2026, 11, 16))

    def test_a_429_stops_asking_and_uses_the_saved_day(self):
        asked = []

        def fetch(url, path):
            asked.append(url)
            raise ps.bh.RateLimited(url + ": 429 Too Many Requests")

        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            ps.save_day(cache, date(2026, 11, 15), {"444": {"Normal": [150, None]}})
            self.assertEqual(ps.tcgcsv(date(2026, 11, 17), cache, False, fetch)[0], date(2026, 11, 15))
            self.assertEqual(len(asked), 1, "one 429 and no more requests")
            with self.assertRaises(SystemExit):
                ps.tcgcsv(date(2026, 11, 17), Path(tmp) / "empty", False, fetch)


class Sources(unittest.TestCase):
    def test_build_prices_uses_any_listed_source(self):
        # A new feed is one function in price_sources.SOURCES; the files don't change.
        def other(today, cache, saved_ok):
            return date(2026, 11, 16), {"45123": {"Holofoil": [100, None]}}

        with tempfile.TemporaryDirectory() as tmp:
            data, out = Path(tmp) / "data", Path(tmp) / "prices"
            data.mkdir()
            (data / "134-vaporeon.json").write_text(json.dumps({"cards": [{"productId": "45123"}]}), encoding="utf-8")
            ps.SOURCES["other"] = other
            try:
                bp.main(["--data", str(data), "--out", str(out), "--source", "other", "--cache", str(Path(tmp) / "c")])
            finally:
                del ps.SOURCES["other"]
            self.assertEqual(json.loads((out / "134-vaporeon.json").read_text(encoding="utf-8")),
                             {"v": 1, "day": "2026-11-16", "p": {"45123": {"Holofoil": [100, None]}}})


if __name__ == "__main__":
    unittest.main()
