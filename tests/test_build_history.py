import gzip
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "search"))

import build_history as bh  # noqa: E402


def write_prices(root: Path, day: str, cat: str, group: str, rows: list) -> None:
    path = root / day / cat / group / "prices"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"success": True, "errors": [], "results": rows}), encoding="utf-8")


class HistoryBuildTests(unittest.TestCase):
    def test_mondays_from_the_first_archive_week(self):
        self.assertEqual(bh.mondays(date(2024, 2, 11)), [])
        weeks = bh.mondays(date(2024, 2, 26))
        self.assertEqual(weeks, [date(2024, 2, 12), date(2024, 2, 19), date(2024, 2, 26)])
        self.assertTrue(all(d.weekday() == 0 for d in bh.mondays(date(2026, 11, 17))))

    def test_market_price_only_in_cents(self):
        self.assertEqual(bh.cents({"marketPrice": 1.234, "midPrice": 9}), 123)
        self.assertEqual(bh.cents({"marketPrice": None, "lowPrice": 989.98, "midPrice": 989.99}), None,
                         "a lone listing isn't a market price")
        self.assertEqual(bh.cents({"marketPrice": 0, "midPrice": 2.5}), None)
        self.assertEqual(bh.cents({"marketPrice": "x"}), None)
        self.assertEqual(bh.cents({"marketPrice": 0.001}), 1, "a price never rounds down to nothing")

    def test_reads_only_the_pokemon_categories(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_prices(root, "2026-11-16", "3", "23821", [
                {"productId": 610377, "subTypeName": "Holofoil", "marketPrice": 0.32, "midPrice": 0.4},
                {"productId": 610377, "subTypeName": "Reverse Holofoil", "marketPrice": 0, "midPrice": 0.39},
                {"productId": 610378, "subTypeName": "Normal", "marketPrice": 0, "midPrice": 0},
                {"productId": "bad", "subTypeName": "Normal", "marketPrice": 1},
            ])
            write_prices(root, "2026-11-16", "85", "604", [{"productId": 576650, "subTypeName": "Holofoil", "marketPrice": 41}])
            write_prices(root, "2026-11-16", "1", "1", [{"productId": 1, "subTypeName": "Normal", "marketPrice": 5}])
            (root / "2026-11-16" / "3" / "999").mkdir()
            (root / "2026-11-16" / "3" / "999" / "prices").write_text("not json", encoding="utf-8")
            self.assertEqual(bh.read_prices(root), {
                "610377|Holofoil": 32,
                "576650|Holofoil": 4100,
            })

    def test_series_start_at_their_first_price_and_keep_gaps(self):
        weeks = [
            {"1|Holofoil": 100, "9|Normal": 5},
            {},
            lambda: {"1|Holofoil": 120, "1|Reverse Holofoil": 30, "2|Normal": 7},
            {"1|Holofoil": 110, "2|Normal": 8},
        ]
        table = bh.collect(weeks, {"1", "2"})
        self.assertNotIn("9|Normal", table, "only the wanted product ids")
        index = bh.by_product(table)
        series = bh.species_series({"1", "2"}, table, index)
        self.assertEqual(series, {
            "1|Holofoil": [0, 100, None, 120, 110],
            "1|Reverse Holofoil": [2, 30],
            "2|Normal": [2, 7, 8],
        })
        self.assertEqual(bh.species_series({"2"}, table, index, n=3), {"2|Normal": [2, 7]})
        text = bh.file_text(bh.FIRST, 4, series)
        data = json.loads(text)
        self.assertEqual(data, {"v": 1, "start": "2024-02-12", "step": 7, "n": 4, "s": series})
        self.assertEqual(len(text.strip().splitlines()), 2 + len(series), "one series per line")
        self.assertEqual(json.loads(bh.file_text(bh.FIRST, 0, {})), {"v": 1, "start": "2024-02-12", "step": 7, "n": 0, "s": {}})

    def test_a_missing_monday_uses_the_day_before_and_is_cached(self):
        asked = []

        def fetch(url, path):
            asked.append(url.rsplit("prices-", 1)[1][:10])
            if "2026-11-16" in url:
                return False
            path.write_bytes(b"7z")
            return True

        def unpack(archive, dest):
            write_prices(dest, "2026-11-15", "3", "1", [{"productId": 5, "subTypeName": "Normal", "marketPrice": 1.5}])

        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            week = bh.fetch_week(date(2026, 11, 16), cache, sleep=0, fetch=fetch, unpack=unpack)
            self.assertEqual(asked, ["2026-11-16", "2026-11-15"])
            self.assertEqual(week["used"], "2026-11-15")
            self.assertEqual(week["prices"], {"5|Normal": 150})
            again = bh.fetch_week(date(2026, 11, 16), cache, sleep=0, fetch=fetch, unpack=unpack)
            self.assertEqual(again["prices"], {"5|Normal": 150})
            self.assertEqual(len(asked), 2, "the second time comes from the cache")

            # A day saved before market-only prices is read again.
            with gzip.open(bh.day_file(cache, date(2026, 11, 16)), "wt", encoding="utf-8") as f:
                json.dump({"day": "2026-11-16", "used": "2026-11-15", "prices": {"5|Normal": 99999}}, f)
            again = bh.fetch_week(date(2026, 11, 16), cache, sleep=0, fetch=fetch, unpack=unpack)
            self.assertEqual(again["prices"], {"5|Normal": 150})
            self.assertEqual(len(asked), 4)

            nothing = bh.fetch_week(date(2026, 11, 23), cache, sleep=0, fetch=lambda url, path: False, unpack=unpack)
            self.assertEqual(nothing["prices"], {})
            self.assertFalse(bh.day_file(cache, date(2026, 11, 23)).exists(), "a week without an archive is tried again later")

    def test_an_archive_without_pokemon_prices_is_not_kept(self):
        def fetch(url, path):
            path.write_bytes(b"7z")
            return True

        def unpack(archive, dest):
            if fetch.calls == 0:
                write_prices(dest, "2026-11-16", "1", "1", [{"productId": 1, "subTypeName": "Normal", "marketPrice": 5}])
            else:
                write_prices(dest, "2026-11-15", "3", "1", [{"productId": 5, "subTypeName": "Normal", "marketPrice": 2}])
            fetch.calls += 1

        fetch.calls = 0
        with tempfile.TemporaryDirectory() as tmp:
            week = bh.fetch_week(date(2026, 11, 16), Path(tmp), sleep=0, fetch=fetch, unpack=unpack)
            self.assertEqual(week["used"], "2026-11-15", "the day before stands in")
            self.assertEqual(week["prices"], {"5|Normal": 200})

    def test_unchanged_files_are_not_rewritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history" / "134-vaporeon.json"
            self.assertTrue(bh.write_text(path, "a\n"))
            self.assertFalse(bh.write_text(path, "a\n"))
            self.assertTrue(bh.write_text(path, "b\n"))

    def test_product_ids_per_pokemon(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "134-vaporeon.json").write_text(json.dumps({"cards": [
                {"productId": "610377"}, {"productId": "610377"}, {"productId": ""}, {"productId": "x1"}]}), encoding="utf-8")
            (data / "133-eevee.json").write_text(json.dumps({"cards": [{"productId": ""}]}), encoding="utf-8")
            (data / "index.json").write_text("{}", encoding="utf-8")
            self.assertEqual(bh.species_pids(data, None), {"134-vaporeon": {"610377"}})
            self.assertEqual(bh.species_pids(data, ["133-eevee"]), {})


class FromThePublishedHistory(unittest.TestCase):
    """The weekly Action starts from the site's history/ and downloads only
    the weeks after it, a few at most, and stops on a 429."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.data, self.base, self.out, self.cache = root / "data", root / "site", root / "out", root / "cache"
        self.data.mkdir()
        self.base.mkdir()
        (self.data / "134-vaporeon.json").write_text(json.dumps({"cards": [{"productId": "5"}, {"productId": "6"}]}),
                                                     encoding="utf-8")
        # Two weeks published: 2024-02-12 and 2024-02-19.
        (self.base / "134-vaporeon.json").write_text(
            bh.file_text(bh.FIRST, 2, {"5|Normal": [0, 100, 110], "9|Normal": [0, 1, 1]}), encoding="utf-8")
        self.asked = []

    def tearDown(self):
        self.tmp.cleanup()

    def fetch(self, answer):
        def fetch(url, path):
            self.asked.append(url.rsplit("prices-", 1)[1][:10])
            if answer == 429:
                raise bh.RateLimited(url + ": 429 Too Many Requests")
            path.write_bytes(b"7z")
            return True
        return fetch

    @staticmethod
    def unpack(archive, dest):
        write_prices(dest, "2024-02-26", "3", "1", [{"productId": 5, "subTypeName": "Normal", "marketPrice": 1.2},
                                                    {"productId": 6, "subTypeName": "Holofoil", "marketPrice": 3}])

    def series(self):
        return json.loads((self.out / "134-vaporeon.json").read_text(encoding="utf-8"))

    def test_only_the_new_week_is_downloaded(self):
        report = bh.build(self.data, self.out, self.cache, date(2024, 2, 26), base=self.base, sleep=0,
                          fetch=self.fetch(200), unpack=self.unpack)
        self.assertEqual(self.asked, ["2024-02-26"])
        self.assertEqual((report["weeks"], report["fromBase"], report["downloads"]), (3, 2, 1))
        got = self.series()
        self.assertEqual(got["n"], 3)
        self.assertEqual(got["s"], {"5|Normal": [0, 100, 110, 120], "6|Holofoil": [2, 300]},
                         "the base is kept, the new week added, other products' series left out")

    def test_a_429_keeps_what_was_built(self):
        report = bh.build(self.data, self.out, self.cache, date(2024, 3, 11), base=self.base, sleep=0,
                          fetch=self.fetch(429), unpack=self.unpack)
        self.assertEqual(self.asked, ["2024-02-26"], "one 429, then no more requests")
        self.assertIn("429", report["stopped"])
        self.assertEqual(self.series()["s"], {"5|Normal": [0, 100, 110]})
        self.assertEqual(self.series()["n"], 2)

    def test_at_most_a_few_downloads_a_run(self):
        report = bh.build(self.data, self.out, self.cache, date(2024, 4, 1), base=self.base, max_downloads=2,
                          sleep=0, fetch=self.fetch(200), unpack=self.unpack)
        self.assertEqual(len(self.asked), 2)
        self.assertEqual(report["weeks"], 4)
        self.assertIn("limit", report["stopped"])

    def test_no_published_history_writes_nothing(self):
        with self.assertRaises(SystemExit):
            bh.build(self.data, self.out, self.cache, date(2024, 2, 26), base=self.base / "missing", sleep=0,
                     fetch=self.fetch(200), unpack=self.unpack)
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
