"""Tests for PokéCottage's card list: search/build_index.py, the product-id
lookup (search/tcgplayer_lookup.py) and the TCGdex stand-in pictures
(search/tcgdex_pictures.py). Nothing here touches the network."""
import gzip
import io
import json
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "search"))

import build_index  # noqa: E402
import tcgdex_pictures  # noqa: E402
import tcgplayer_lookup as lookup  # noqa: E402


def http_error(code):
    return urllib.error.HTTPError("https://example.org", code, "x", {}, io.BytesIO(b""))


class TcgdexPictures(unittest.TestCase):
    def write(self, folder: Path, key: str, cards: list[dict]):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{key}.json").write_text(json.dumps({"key": key, "cards": cards}), encoding="utf-8")

    def test_the_table_takes_the_own_lists_tcgdex_pictures_for_shared_ids(self):
        with tempfile.TemporaryDirectory() as tmp:
            own, pc = Path(tmp, "own"), Path(tmp, "pc")
            self.write(own, "134-vaporeon", [
                {"id": "134-sm115-18-normal", "image": "https://assets.tcgdex.net/en/sm/sm115/18/low.webp"},
                {"id": "134-jpn_x-1-normal", "image": "https://tcgplayer-cdn.tcgplayer.com/product/1_in_400x400.jpg"},
                {"id": "134-own-only-normal", "image": "https://assets.tcgdex.net/en/a/b/1/low.webp"},
            ])
            self.write(pc, "134-vaporeon", [{"id": "134-sm115-18-normal"}, {"id": "134-jpn_x-1-normal"}])
            wanted = {c["id"] for c in tcgdex_pictures.cards(pc)}
            table = tcgdex_pictures.build(own, wanted)
            self.assertEqual(table, {"134-sm115-18-normal": "en/sm/sm115/18"})
            path = Path(tmp, "t.json.gz")
            tcgdex_pictures.save(table, path)
            self.assertEqual(tcgdex_pictures.load(path), table)
            self.assertEqual(tcgdex_pictures.load(Path(tmp, "missing.json.gz")), {})

    def test_cards_get_their_stand_in_and_lose_a_stale_one(self):
        cards = [{"id": "a"}, {"id": "b", "tcgdex": "en/x/y/1"}, {"id": "c", "tcgdex": "en/old/old/1"}]
        changed = build_index.attach_tcgdex(cards, {"a": "en/sm/sm115/18", "c": "en/new/new/1"})
        self.assertTrue(changed)
        self.assertEqual(cards, [{"id": "a", "tcgdex": "en/sm/sm115/18"}, {"id": "b"}, {"id": "c", "tcgdex": "en/new/new/1"}])
        self.assertFalse(build_index.attach_tcgdex(cards, {"a": "en/sm/sm115/18", "c": "en/new/new/1"}))

    def test_the_committed_table_loads(self):
        table = tcgdex_pictures.load()
        self.assertGreater(len(table), 20000)
        self.assertTrue(all(v.startswith(("en/", "ja/")) for v in list(table.values())[:100]))


class PoliteDownloads(unittest.TestCase):
    def tearDown(self):
        build_index.STOP.clear()
        lookup.STOPPED = False

    def test_a_429_from_pokecottage_stops_every_later_request(self):
        calls = []

        def opener(req, timeout=0):
            calls.append(req.full_url)
            raise http_error(429)

        with patch("urllib.request.urlopen", opener):
            with self.assertRaises(build_index.RateLimited):
                build_index.http_open("https://pokecottagecdn.com/mastersets/data/1-bulbasaur.json")
            with self.assertRaises(build_index.RateLimited):
                build_index.http_open("https://pokecottagecdn.com/mastersets/data/2-ivysaur.json")
        self.assertEqual(len(calls), 1, "no retry after a 429, and nothing asked after it")

    def test_downloads_say_who_we_are(self):
        seen = {}

        def opener(req, timeout=0):
            seen["ua"] = req.get_header("User-agent")
            return io.BytesIO(b"{}")

        with patch("urllib.request.urlopen", opener):
            build_index.http_open("https://pokecottagecdn.com/mastersets/data/1-bulbasaur.json")
        self.assertTrue(seen["ua"].startswith("Pullfolio-catalog/1.0"))

    def test_a_429_from_tcgcsv_stops_the_product_id_lookup(self):
        calls = []

        def opener(req, timeout=0):
            calls.append(req.full_url)
            raise http_error(429)

        with patch("urllib.request.urlopen", opener):
            with self.assertRaises(lookup.RateLimited):
                lookup._http_get("https://tcgcsv.com/tcgplayer/3/groups")
            with self.assertRaises(lookup.RateLimited):
                lookup._http_get("https://tcgcsv.com/tcgplayer/85/groups")
        self.assertEqual(len(calls), 1)

    def test_the_lookup_reads_the_own_lists_tcgcsv_cache_first(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp)
            (cache / "products").mkdir()
            (cache / "groups-3.json").write_text(json.dumps({"results": [{"groupId": 1379, "name": "Holon Phantoms"}]}), encoding="utf-8")
            with gzip.open(cache / "products" / "3-1379.json.gz", "wt", encoding="utf-8") as fh:
                json.dump({"results": [{"productId": 85364, "name": "Exeggutor",
                                        "extendedData": [{"name": "Number", "value": "41/110"}]}]}, fh)

            def no_network(*a, **k):
                raise AssertionError("asked the network")

            with patch.object(lookup, "OWN_TCGCSV", cache), patch("urllib.request.urlopen", no_network):
                found = lookup.find_product_id({"name": "Exeggutor", "region": "International",
                                                "set_name": "Holon Phantoms", "card_number": "41/110"})
            self.assertEqual(found, ("85364", 3, 1379))

    def test_chinese_cards_are_not_looked_up(self):
        self.assertIsNone(lookup.find_product_id({"name": "Vaporeon", "region": "China", "set_name": "x", "card_number": "1"}))


class SlimCards(unittest.TestCase):
    def test_a_card_keeps_pokecottages_id_picture_and_product(self):
        raw = {"id": "134-sm115-18-normal", "name": "Vaporeon", "region": "International", "variant": "Normal",
               "rarity": "Rare", "set": {"name": "Hidden Fates", "releaseDate": "2019-08-23"}, "cardNumber": "18/68",
               "thumbnailUrl": "https://pokecottagecdn.com/x__thumb.webp", "lightboxImageUrl": "https://pokecottagecdn.com/x__large.webp",
               "tcgplayerUrl": "https://www.tcgplayer.com/product/197662"}
        card = build_index.slim_card(raw, "197662")
        self.assertEqual((card["id"], card["lang"], card["productId"]), ("134-sm115-18-normal", "ENG", "197662"))
        self.assertEqual(card["image"], "https://pokecottagecdn.com/x__thumb.webp")
        self.assertEqual(card["imageLarge"], "https://pokecottagecdn.com/x__large.webp")
        self.assertEqual(card["set"], "Hidden Fates · 18/68")
        self.assertNotIn("pricechartingUrl", card, "empty market links are left out")
        self.assertEqual(build_index.slim_card({**raw, "collectrUrl": "https://app.getcollectr.com/x"}, "1")["collectrUrl"],
                         "https://app.getcollectr.com/x")
        self.assertEqual(build_index.slim_card({**raw, "region": "China", "tcgplayerUrl": ""}, "")["lang"], "CN")


if __name__ == "__main__":
    unittest.main()
