"""Tests for our own card list: search/build_catalog.py, catalog_model.py
and catalog_sources.py. Nothing here touches the network or the cache."""
import argparse
import gzip
import json
import sys
import tempfile
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "search"))

import build_catalog as bc  # noqa: E402
import catalog_model as cm  # noqa: E402
import catalog_sources as src  # noqa: E402


# ---------------------------------------------------------------- the model

class NumbersAndNames(unittest.TestCase):
    def test_num_key(self):
        self.assertEqual(cm.num_key("023/048"), "23")
        self.assertEqual(cm.num_key("SVP 152"), "SVP152")
        self.assertEqual(cm.num_key("TG01/TG30"), "TG1")
        self.assertEqual(cm.num_key("MEP093"), "MEP93")
        self.assertEqual(cm.num_key("2a"), "2A")
        self.assertEqual(cm.num_key(""), "")
        self.assertEqual(cm.num_total("025/165"), 165)
        self.assertEqual(cm.num_total("SWSH039"), 0)

    def test_fold(self):
        self.assertEqual(cm.fold("Nidoran ♀"), "nidoran f")
        self.assertEqual(cm.fold("Pokémon"), "pokemon")
        self.assertEqual(cm.fold("Umbreon ☆"), "umbreon star")
        self.assertEqual(cm.fold("Mewtwo δ"), "mewtwo delta")


class Labels(unittest.TestCase):
    def test_todays_labels(self):
        cases = [
            ({"finish": "normal"}, {}, "Standard"),
            ({"finish": "holo"}, {}, "Holo"),
            ({"finish": "reverse"}, {}, "Reverse Holo"),
            ({"finish": "normal", "edition": "1st"}, {}, "1st Edition"),
            ({"finish": "holo", "edition": "1st"}, {"has_first_normal": True}, "1st Edition (Holo)"),
            ({"finish": "reverse", "foil": "pokeball"}, {}, "Poké Ball Holo"),
            ({"finish": "holo", "foil": "cosmos"}, {}, "Cosmos Holo"),
            ({"finish": "holo", "size": "jumbo"}, {}, "Jumbo"),
            ({"finish": "normal", "run": "shadowless", "edition": "1st"}, {"set_id": "base1"}, "1st Edition (Shadowless)"),
        ]
        for facts, ctx, label in cases:
            with self.subTest(facts=facts):
                self.assertEqual(cm.label_for(facts, ctx), label)

    def test_prerelease_stamp_follows_the_era(self):
        facts = {"finish": "holo", "stamps": ["pre-release", "staff"]}
        self.assertEqual(cm.label_for(facts, {"year": "2016"}), "Expansion Stamp (Staff)")
        self.assertEqual(cm.label_for(facts, {"year": "2008"}), "PRERELEASE Stamp (Staff)")

    def test_family_and_shape(self):
        self.assertEqual(cm.family("Standard"), "normal")
        self.assertEqual(cm.family("Reverse Holo"), "reverse")
        self.assertEqual(cm.shape("Standard"), ("", "normal", ""))
        self.assertEqual(cm.shape("1st Edition"), ("1st", "normal", ""))
        self.assertEqual(cm.shape("Jumbo")[2], "jumbo")
        self.assertTrue(cm.shape("Expansion Stamp (Staff)")[2].startswith("stamp:"))
        # today's deck labels: the id's last part tells the edition
        self.assertEqual(cm.shape("Water Quarter Deck", suffix="firstEdition"), ("1st", "normal", ""))
        # the energy-symbol reverse is the ordinary reverse holo
        self.assertEqual(cm.shape("Energy Symbol Holo", finish="reverse"), ("", "reverse", ""))

    def test_loose_shape_keeps_reverse_edition_and_mark(self):
        self.assertEqual(cm.loose_shape(("", "holo", "")), cm.loose_shape(("", "normal", "")))
        self.assertNotEqual(cm.loose_shape(("", "reverse", "")), cm.loose_shape(("", "normal", "")))
        self.assertNotEqual(cm.loose_shape(("1st", "holo", "")), cm.loose_shape(("", "holo", "")))

    def test_distinct_words(self):
        self.assertEqual(cm.distinct_words("Holo"), frozenset())
        self.assertEqual(cm.distinct_words("Metal Card"), {"metal"})
        self.assertEqual(cm.distinct_words('Toys "R" Us'), {"toys"})
        self.assertEqual(cm.distinct_words("Expansion Stamp (Staff)"), {"staff"})
        self.assertEqual(cm.distinct_words("Water Quarter Deck", "firstEdition"), {"1st edition"})
        self.assertEqual(cm.distinct_words("HeartGold & SoulSilver Deck"), frozenset())  # no "gold" inside words

    def test_default_finish(self):
        self.assertEqual(cm.default_finish("Holo Rare"), "holo")
        self.assertEqual(cm.default_finish("Common", "Vaporeon ex"), "holo")
        self.assertEqual(cm.default_finish("Common", "Vaporeon"), "normal")

    def test_subtype_for(self):
        self.assertEqual(cm.subtype_for({"finish": "holo", "edition": "1st"}, ["1st Edition Holofoil", "Unlimited Holofoil"]),
                         "1st Edition Holofoil")
        self.assertEqual(cm.subtype_for({"finish": "normal"}, ["Normal", "Reverse Holofoil"]), "Normal")
        self.assertEqual(cm.subtype_for({"finish": "reverse"}, ["Normal"]), "")


class ProductNames(unittest.TestCase):
    def test_pattern(self):
        got = cm.parse_product_name("Bulbasaur - 001/165 (Master Ball Pattern)")
        self.assertEqual(got["base"], "Bulbasaur")
        self.assertEqual(got["facts"], {"foil": "masterball", "finish": "reverse"})

    def test_square_brackets(self):
        got = cm.parse_product_name("Trevenant - XY94 (Prerelease) [Staff]")
        self.assertEqual(got["base"], "Trevenant")
        self.assertEqual(got["facts"]["stamps"], ["pre-release", "staff"])
        self.assertEqual(cm.parse_product_name("Pikachu - 25/102 [Winner]")["facts"], {"stamps": ["winner"]})

    def test_league_place(self):
        got = cm.parse_product_name("Pikachu - SWSH039 (League Challenge) [1st Place]")
        self.assertEqual(got["facts"], {"label": "League Challenge (1st Place)"})

    def test_battle_academy(self):
        got = cm.parse_product_name("Pikachu - 19/68 (#2 Pikachu Stamped)")
        self.assertEqual(got["facts"], {"label": "Pikachu Deck #2"})

    def test_group_facts(self):
        self.assertEqual(cm.group_facts("Prize Pack Series Cards"), {"stamps": ["player-rewards-program"]})
        self.assertEqual(cm.group_facts("Jumbo Cards"), {"size": "jumbo"})
        self.assertEqual(cm.group_facts("World Championship Decks", ["Jimmy Ballard"]),
                         {"label": "World Championships Deck (Jimmy Ballard)"})
        self.assertEqual(cm.group_facts("SWSH04: Vivid Voltage"), {})


# ---------------------------------------------------------------- downloads

class FakeResponse:
    def __init__(self, status, headers, body):
        self.status, self.headers, self._body = status, headers, body

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class HttpTests(unittest.TestCase):
    def make(self, answers):
        self.requests = []
        self.slept = []
        self.now = 100.0

        def opener(req, timeout=60):
            self.requests.append(req)
            answer = answers.pop(0)
            if isinstance(answer, int):
                raise urllib.error.HTTPError(req.full_url, answer, "x", {}, None)
            return answer

        def sleep(seconds):
            self.slept.append(seconds)
            self.now += seconds

        return src.Http(gap=0.25, opener=opener, sleep=sleep, clock=lambda: self.now)

    def test_user_agent_gzip_and_gap(self):
        body = gzip.compress(b'{"ok": true}')
        http = self.make([FakeResponse(200, {"Content-Encoding": "gzip"}, body), FakeResponse(200, {}, b"plain")])
        status, _h, data = http.get("https://tcgcsv.com/a")
        self.assertEqual((status, data), (200, b'{"ok": true}'))
        self.assertEqual(self.requests[0].get_header("User-agent"), src.USER_AGENT)
        self.assertEqual(self.requests[0].get_header("Accept-encoding"), "gzip")
        http.get("https://tcgcsv.com/b")
        self.assertEqual(self.slept, [0.25])  # one request at a time, a gap apart

    def test_not_modified_and_missing_are_answers(self):
        http = self.make([304, 404])
        self.assertEqual(http.get("https://tcgcsv.com/a", headers={"If-Modified-Since": "x"})[0], 304)
        self.assertEqual(http.get("https://tcgcsv.com/b")[0], 404)
        self.assertEqual(self.requests[0].get_header("If-modified-since"), "x")

    def test_retries_a_busy_server(self):
        http = self.make([503, FakeResponse(200, {}, b"fine")])
        self.assertEqual(http.get("https://tcgcsv.com/a")[2], b"fine")
        self.assertEqual(http.count, 2)
        self.assertIn(2.0, self.slept)

    def test_a_429_waits_long_not_in_a_tight_loop(self):
        http = self.make([429, FakeResponse(200, {}, b"fine")])
        self.assertEqual(http.get("https://tcgcsv.com/a")[2], b"fine")
        self.assertIn(30.0, self.slept)

    def test_gives_up_on_a_bad_request(self):
        http = self.make([400])
        with self.assertRaises(urllib.error.HTTPError):
            http.get("https://tcgcsv.com/a")


class FakeHttp:
    """Answers by URL; records each request's headers."""

    def __init__(self, routes):
        self.routes = routes
        self.count = 0
        self.calls = []

    def get(self, url, headers=None, timeout=60, retries=4):
        self.count += 1
        self.calls.append((url, dict(headers or {})))
        answer = self.routes[url]
        return answer(headers or {}) if callable(answer) else answer


def body(data) -> bytes:
    return json.dumps(data).encode("utf-8")


class SyncTcgcsv(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)
        self.t0 = datetime(2026, 11, 16, 21, 0, tzinfo=timezone.utc)

    def tearDown(self):
        self.tmp.cleanup()

    def routes(self, stamp, modified_1):
        groups = {"results": [{"groupId": 1, "name": "A", "modifiedOn": modified_1},
                              {"groupId": 2, "name": "B", "modifiedOn": "2026-01-01"}]}

        def conditional(data):
            def answer(headers):
                if headers.get("If-Modified-Since") and modified_1 == "2026-01-01":
                    return 304, {}, b""
                return 200, {"Last-Modified": "Mon, 16 Nov 2026 20:00:00 GMT"}, body(data)
            return answer

        return {
            src.LAST_UPDATED_URL: (200, {}, stamp.encode()),
            src.GROUPS_URL.format(cat=3): (200, {"Last-Modified": "Mon, 16 Nov 2026 20:00:00 GMT"}, body(groups)),
            src.PRODUCTS_URL.format(cat=3, group=1): conditional({"results": [{"productId": 11, "name": "Vaporeon"}]}),
            src.PRICES_URL.format(cat=3, group=1): conditional({"results": []}),
            src.PRODUCTS_URL.format(cat=3, group=2): (200, {}, body({"results": [{"productId": 21, "name": "Eevee"}]})),
            src.PRICES_URL.format(cat=3, group=2): (200, {}, body({"results": []})),
        }

    def test_daily_guard_last_updated_and_changed_groups(self):
        first = FakeHttp(self.routes("2026-11-16T20:00:00+0000", "2026-01-01"))
        report = src.sync_tcgcsv(self.folder, first, categories=(3,), now=self.t0)
        self.assertEqual(report["requests"], 6)
        self.assertEqual(sorted(report["changedGroups"]), ["3-1", "3-2"])
        self.assertTrue((self.folder / "products" / "3-1.json.gz").is_file())

        # within a day: nothing is asked
        again = FakeHttp(self.routes("2026-11-16T20:00:00+0000", "2026-01-01"))
        report = src.sync_tcgcsv(self.folder, again, categories=(3,), now=self.t0 + timedelta(hours=1))
        self.assertEqual(again.count, 0)
        self.assertTrue(report["skipped"])

        # a day later, TCGCSV unchanged: only last-updated.txt
        same = FakeHttp(self.routes("2026-11-16T20:00:00+0000", "2026-01-01"))
        report = src.sync_tcgcsv(self.folder, same, categories=(3,), now=self.t0 + timedelta(hours=21))
        self.assertEqual([u for u, _ in same.calls], [src.LAST_UPDATED_URL])
        self.assertEqual(report["skipped"], "last-updated.txt unchanged")

        # TCGCSV updated and group 1 changed: group 2 is not asked for
        changed = FakeHttp(self.routes("2026-11-17T20:00:00+0000", "2026-11-17"))
        report = src.sync_tcgcsv(self.folder, changed, categories=(3,), now=self.t0 + timedelta(hours=42))
        urls = [u for u, _ in changed.calls]
        self.assertNotIn(src.PRODUCTS_URL.format(cat=3, group=2), urls)
        self.assertIn(src.PRODUCTS_URL.format(cat=3, group=1), urls)
        sent = dict(changed.calls)[src.PRODUCTS_URL.format(cat=3, group=1)]
        self.assertEqual(sent.get("If-Modified-Since"), "Mon, 16 Nov 2026 20:00:00 GMT")
        self.assertEqual(report["changedGroups"], ["3-1"])

    def test_tcgdex_zip_revalidates(self):
        def answer(headers):
            if headers.get("If-None-Match") == '"abc"':
                return 304, {}, b""
            return 200, {"ETag": '"abc"', "Last-Modified": "Mon, 16 Nov 2026 20:00:00 GMT"}, b"PK\x03\x04zip"
        http = FakeHttp({src.TCGDEX_ZIP_URL: answer})
        self.assertEqual(src.fetch_tcgdex_zip(self.folder, http)["status"], "new")
        self.assertEqual(src.fetch_tcgdex_zip(self.folder, http)["status"], "same")
        self.assertEqual(http.calls[1][1].get("If-None-Match"), '"abc"')
        self.assertEqual((self.folder / "cards-database.zip").read_bytes(), b"PK\x03\x04zip")


# ---------------------------------------------------------------- species

SPECIES = [
    {"key": "25-pikachu", "name": "Pikachu", "slug": "pikachu", "number": 25},
    {"key": "29-nidoran-f", "name": "Nidoran♀", "slug": "nidoran-f", "number": 29},
    {"key": "32-nidoran-m", "name": "Nidoran♂", "slug": "nidoran-m", "number": 32},
    {"key": "122-mr-mime", "name": "Mr. Mime", "slug": "mr-mime", "number": 122},
    {"key": "133-eevee", "name": "Eevee", "slug": "eevee", "number": 133},
    {"key": "134-vaporeon", "name": "Vaporeon", "slug": "vaporeon", "number": 134},
    {"key": "644-zekrom", "name": "Zekrom", "slug": "zekrom", "number": 644},
]


class SpeciesFinder(unittest.TestCase):
    def test_find(self):
        sp = bc.Species(SPECIES)
        self.assertEqual(sp.find("Dark Vaporeon"), [134])
        self.assertEqual(sp.find("Pikachu & Zekrom GX"), [25, 644])
        self.assertEqual(sp.find("Nidoran ♀"), [29])
        self.assertEqual(sp.find("Nidoran"), [])  # which one is unknown
        self.assertEqual(sp.find("Team Rocket's Mr Mime"), [122])
        self.assertEqual(sp.find("Charizard"), [])

    def test_new_pokemon_get_a_key(self):
        sp = bc.Species(SPECIES)
        self.assertTrue(sp.ensure(1025, "Pecharunt ex"))
        self.assertEqual(sp.by_number[1025]["key"], "1025-pecharunt")
        self.assertEqual(sp.added[0]["name"], "Pecharunt")


# ---------------------------------------------------------------- ids

def row(**kw):
    out = {"name": "Vaporeon", "lang": "ENG", "variant": "Standard", "productId": "222", "setName": "Vivid Voltage",
           "cardNumber": "030/185", "_nkey": "30", "_setkeys": ["d:swsh4", "g:2701"], "_setcode": "swsh4",
           "_finish": "normal", "_edition": "", "_from": "tcgdex"}
    out.update(kw)
    out.setdefault("_nk", f"{out['lang']}|d:{out['_setcode']}/{out['_nkey']}|{out['variant']}")
    return out


def old(cid, variant, pid="222", number="030/185", lang="ENG", set_name="Vivid Voltage"):
    return {"id": cid, "name": "Vaporeon", "lang": lang, "variant": variant, "productId": pid,
            "cardNumber": number, "setName": set_name}


class Pairing(unittest.TestCase):
    def test_product_and_label_keep_ids(self):
        rows = [row(), row(variant="Reverse Holo", _finish="reverse")]
        olds = [old("134-swsh4-30-normal", "Standard"), old("134-swsh4-30-reverseHolo", "Reverse Holo")]
        paired, lost = bc.pair(rows, olds, {}, {})
        self.assertEqual({i: p[0]["id"] for i, p in paired.items()},
                         {0: "134-swsh4-30-normal", 1: "134-swsh4-30-reverseHolo"})
        self.assertEqual(paired[0][1], "product+label")
        self.assertEqual(lost, {})

    def test_a_stamped_card_never_takes_the_plain_one(self):
        # today's staff card shares the plain card's product; the new list has
        # only the plain card, which is already paired, and nothing else
        rows = [row()]
        olds = [old("134-swsh4-30-normal", "Standard"), old("134-swsh4-30-setStampStaff", "Expansion Stamp (Staff)")]
        paired, lost = bc.pair(rows, olds, {}, {})
        self.assertEqual(paired[0][0]["id"], "134-swsh4-30-normal")
        self.assertIn("134-swsh4-30-setStampStaff", lost)
        # nor when the plain card is not there today
        paired, lost = bc.pair([row()], [old("134-swsh4-30-setStampStaff", "Expansion Stamp (Staff)")], {}, {})
        self.assertEqual(paired, {})

    def test_product_alone(self):
        promo = dict(productId="900", cardNumber="SM108", _nkey="SM108", _setcode="smp", _setkeys=["d:smp"])
        paired, _ = bc.pair([row(**promo)], [old("25-smp-SM108-movieStamp", "Movie Stamp", pid="900", number="SM108")], {}, {})
        self.assertEqual(paired[0], (paired[0][0], "product alone"))
        # but a metal card is not the holo, even alone
        paired, _ = bc.pair([row(variant="Holo", _finish="holo", productId="901")],
                            [old("25-base1-58-metalCard", "Metal Card", pid="901")], {}, {})
        self.assertEqual(paired, {})

    def test_finish_guess_pairs_deck_cards(self):
        # today's id says "-normal" for a holo deck card; TCGplayer says holo
        rows = [row(lang="JP", variant="Holon Research Tower Water Quarter Deck", _finish="holo", productId="611255",
                    _setkeys=["g:24088"], _setcode="")]
        olds = [old("134-jpn_hrtw-3-normal", "Water Quarter Deck", pid="611255", lang="JP")]
        paired, _ = bc.pair(rows, olds, {}, {})
        self.assertEqual(paired[0][1], "product+edition")

    def test_crosswalk_wins(self):
        r = row(variant="Standard")
        paired, _ = bc.pair([r], [old("134-swsh4-30-normal", "Standard"), old("134-x-1-old", "Old Name", pid="")],
                            {}, {r["_nk"]: "134-x-1-old"})
        self.assertEqual(paired[0][0]["id"], "134-x-1-old")
        self.assertEqual(paired[0][1], "crosswalk")

    def test_a_renamed_label_keeps_its_id(self):
        # a 2005 prerelease promo was "Expansion Stamp" while its group's date
        # was TCGCSV's build time; with no date it is "PRERELEASE Stamp"
        r = row(variant="PRERELEASE Stamp", productId="286614", _nk="ENG|p:286614|PRERELEASE Stamp",
                _setkeys=["g:1423"], _setcode="", cardNumber="41/110", _nkey="41")
        olds = [old("103-ex3-41-setStamp", "Expansion Stamp", pid="286614", number="41/110")]
        paired, lost = bc.pair([r], olds, {}, {"ENG|p:286614|Expansion Stamp": "103-ex3-41-setStamp"})
        self.assertEqual(paired[0], (olds[0], "crosswalk"))
        self.assertEqual(lost, {})

    def test_a_renamed_label_is_not_guessed_among_several(self):
        # the card had two printings last time: which one it now is isn't known
        r = row(variant="PRERELEASE Stamp", _nk="ENG|d:swsh4/30|PRERELEASE Stamp")
        walk = {"ENG|d:swsh4/30|Standard": "134-swsh4-30-normal",
                "ENG|d:swsh4/30|Expansion Stamp": "134-swsh4-30-setStamp"}
        paired, _ = bc.pair([r], [old("134-swsh4-30-normal", "Standard"), old("134-swsh4-30-setStamp", "Expansion Stamp")],
                            {}, walk)
        self.assertNotEqual((paired.get(0) or ({}, ""))[1], "crosswalk")

    def test_assign_ids_mints_unique_new_ids(self):
        species = bc.Species(SPECIES)
        rows = {134: [row(), row(variant="Standard", productId="333", _nk="ENG|p:333|Standard",
                                 _setkeys=["g:3000"], _setcode=""),
                      row(variant="Cosmos Holo", productId="444", _finish="holo")]}
        # a lost card holds the id the Cosmos Holo would get (here a Japanese one)
        previous = {"134-vaporeon": {"cards": [old("134-swsh4-30-normal", "Standard"),
                                               old("134-swsh4-30-cosmosHolo", "Holo", pid="", lang="JP")]}}
        cards, pairs, walk = bc.assign_ids(rows, species, previous, {})
        ids = [c["id"] for c in cards["134-vaporeon"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ids[0], "134-swsh4-30-normal")
        # a lost id is never given to another printing
        self.assertNotIn("134-swsh4-30-cosmosHolo", ids)
        self.assertIn("134-swsh4-30-cosmosHolo2", ids)
        self.assertEqual([c["id"] for c in pairs["134-vaporeon"]["lost"]], ["134-swsh4-30-cosmosHolo"])
        self.assertEqual(set(walk["134-vaporeon"].values()), set(ids))
        self.assertTrue(all(i.startswith("134-") for i in ids))

    def test_votes_learn_old_set_codes(self):
        species = bc.Species(SPECIES)
        # TCGdex calls it "sm3.5", today's catalog "sm35"
        rows = {25: [row(name="Pikachu", productId="146682", _setcode="sm3.5", _setkeys=["d:sm3.5"], _nkey="28",
                         cardNumber="28/73", setName="Shining Legends"),
                     row(name="Pikachu", variant="Cosmos Holo", _finish="holo", productId="247390", _setcode="sm3.5",
                         _setkeys=["d:sm3.5"], _nkey="28", cardNumber="28/73", setName="Shining Legends")]}
        previous = {"25-pikachu": {"cards": [
            {**old("25-sm35-28-normal", "Standard", pid="146682", number="28/73"), "name": "Pikachu"},
            {**old("25-sm35-28-cosmosHolo", "Cosmos Holo", pid="146682", number="28/73"), "name": "Pikachu"}]}}
        cards, _, _ = bc.assign_ids(rows, species, previous, {})
        self.assertEqual([c["id"] for c in cards["25-pikachu"]], ["25-sm35-28-normal", "25-sm35-28-cosmosHolo"])


class Overrides(unittest.TestCase):
    def test_each_needs_a_reason(self):
        species = bc.Species(SPECIES)
        cards = {"134-vaporeon": [dict(row(), id="134-swsh4-30-normal"), dict(row(variant="Holo"), id="134-swsh4-30-holo")]}
        notes = bc.apply_overrides(cards, {
            "remove": [{"id": "134-swsh4-30-holo"}, {"id": "134-swsh4-30-normal", "why": "checked: no such card"}],
            "change": [],
            "add": [{"species": "134-vaporeon", "id": "134-swsh4-30-staff", "lang": "ENG", "variant": "Staff",
                     "setName": "Vivid Voltage", "cardNumber": "030/185", "why": "card in hand"},
                    {"species": "134-vaporeon", "id": "134-x"}],
        }, species)
        ids = [c["id"] for c in cards["134-vaporeon"]]
        self.assertEqual(ids, ["134-swsh4-30-holo", "134-swsh4-30-staff"])
        self.assertEqual(len(notes), 2)  # the remove and the add without a reason
        self.assertEqual(cards["134-vaporeon"][1]["set"], "Vivid Voltage · 030/185")
        self.assertEqual(cards["134-vaporeon"][1]["region"], "International")

    def test_the_shipped_file_is_valid_and_empty(self):
        data = json.loads((ROOT / "search" / "catalog-overrides.json").read_text(encoding="utf-8"))
        for part in ("remove", "change", "add"):
            self.assertEqual(data[part], [])


class Safety(unittest.TestCase):
    def test_never_writes_into_the_live_pages_folder(self):
        args = argparse.Namespace(out=str(ROOT / "cache" / "pages-repo" / "data"))
        with self.assertRaises(SystemExit):
            bc.run(args)


# ---------------------------------------------------------------- a small build

def ext(**kw):
    names = {"number": "Number", "rarity": "Rarity", "ctype": "Card Type", "jtype": "CardType"}
    return [{"name": names[k], "value": v} for k, v in kw.items()]


def fixture():
    vivid = "cards-database-master/data/Sword & Shield/Vivid Voltage.ts"
    newest = "cards-database-master/data/Mega Evolution/Brand New.ts"
    tdx = {
        "sets": {
            vivid: {"id": "swsh4", "name": {"en": "Vivid Voltage"}, "cardCount": {"official": 185},
                    "releaseDate": "2020-11-13", "thirdParty": {"tcgplayer": 2701},
                    "serie": {"id": "swsh", "name": {"en": "Sword & Shield"}}, "asia": False, "folder": "Sword & Shield"},
            newest: {"id": "me9", "name": {"en": "Brand New"}, "cardCount": {"official": 100},
                     "releaseDate": "2026-12-01", "thirdParty": {"tcgplayer": 9999},
                     "serie": {"id": "me", "name": {"en": "Mega Evolution"}}, "asia": False, "folder": "Mega Evolution"},
        },
        "cards": [
            {"name": {"en": "Vaporeon"}, "illustrator": "Artist A", "rarity": "Rare", "category": "Pokemon",
             "dexId": [134], "variants": [{"type": "normal"}, {"type": "reverse"}], "thirdParty": {"tcgplayer": 222},
             "localId": "030", "set": vivid, "asia": False},
            {"name": {"en": "Eevee"}, "illustrator": "Artist B", "rarity": "Common", "category": "Pokemon",
             "dexId": [133], "variants": {"normal": True, "reverse": True}, "localId": "001", "set": newest,
             "asia": False},
            {"name": {"en": "Potion"}, "category": "Trainer", "localId": "090", "set": newest, "asia": False},
        ],
        "errors": [], "license": "MIT",
    }
    tcg = {
        "groups": {3: [{"groupId": 2701, "name": "SWSH04: Vivid Voltage", "publishedOn": "2020-11-13T00:00:00"},
                       {"groupId": 3000, "name": "Prize Pack Series Cards", "publishedOn": "2022-01-01T00:00:00"},
                       {"groupId": 9999, "name": "ME09: Brand New", "publishedOn": "2026-12-01T00:00:00"}],
                   85: [{"groupId": 5000, "name": "SV9: Battle Partners", "publishedOn": "2025-01-24T00:00:00"}]},
        "products": {
            (3, 2701): [{"productId": 222, "name": "Vaporeon", "extendedData": ext(number="030/185", rarity="Rare", ctype="Water")}],
            (3, 3000): [{"productId": 333, "name": "Vaporeon - 030/185",
                         "extendedData": ext(number="030/185", rarity="Rare", ctype="Water")}],
            (3, 9999): [{"productId": 777, "name": "Eevee", "extendedData": ext(number="001/100", rarity="Common", ctype="Colorless")},
                        {"productId": 778, "name": "Potion", "extendedData": ext(number="090/100", rarity="Common", ctype="Trainer")}],
            (85, 5000): [{"productId": 444, "name": "Vaporeon", "extendedData": ext(number="025/100", rarity="Common", jtype="Water")}],
        },
        "subtypes": {"222": {"Normal": True, "Reverse Holofoil": True}, "333": {"Holofoil": True},
                     "777": {"Normal": True, "Reverse Holofoil": True}, "444": {"Normal": True}},
    }
    return tdx, tcg


class SmallBuild(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tdx, tcg = fixture()
        cls.species = bc.Species(SPECIES)
        cls.builder = bc.Builder(tdx, tcg, {}, cls.species)
        cls.units = cls.builder.build()

    def printings(self, lang, name):
        return {p["label"]: p["pid"] for u in self.units if u["lang"] == lang and u["name"] == name
                for p in u["printings"]}

    def test_tcgdex_card_with_tcgplayer_products(self):
        got = self.printings("ENG", "Vaporeon")
        self.assertEqual(got["Standard"], "222")
        self.assertEqual(got["Reverse Holo"], "222")
        # the Prize Pack product is filed under its own card, as a stamped printing
        prize = [label for label, pid in got.items() if pid == "333"]
        self.assertEqual(len(prize), 1)
        self.assertNotIn(prize[0], ("Standard", "Holo"))

    def test_a_new_release_arrives_on_its_own(self):
        newest = next(p for path, p in self.builder.setmap.items() if path.endswith("Brand New.ts"))
        self.assertEqual(newest["gids"], [9999])
        self.assertEqual(self.printings("ENG", "Eevee"), {"Standard": "777", "Reverse Holo": "777"})
        self.assertEqual(self.builder.report["unplacedSets"], [])

    def test_japanese_from_tcgplayer_alone(self):
        self.assertEqual(self.printings("JP", "Vaporeon"), {"Standard": "444"})
        self.assertIn(5000, {g["group"] for g in self.builder.report["unplacedGroups"]})

    def test_trainers_are_left_out(self):
        self.assertEqual(self.printings("ENG", "Potion"), {})
        self.assertEqual(self.builder.report["skippedCards"]["ENG not a Pokémon"], 1)

    def test_rows_have_the_site_fields(self):
        rows = bc.printing_rows(self.units)
        r = next(x for x in rows[134] if x["variant"] == "Standard" and x["lang"] == "ENG")
        self.assertEqual(r["set"], "Vivid Voltage · 030/185")
        self.assertEqual(r["tcgUrl"], "https://www.tcgplayer.com/product/222")
        self.assertEqual(r["region"], "International")
        self.assertEqual(r["_artist"], "Artist A")

    def test_english_pictures_come_from_tcgdex_first(self):
        rows = bc.printing_rows(self.units)
        eng = {x["variant"]: x for x in rows[134] if x["lang"] == "ENG"}
        folder = "https://assets.tcgdex.net/en/swsh/swsh4/030/"
        self.assertEqual((eng["Standard"]["image"], eng["Standard"]["imageLarge"]),
                         (folder + "low.webp", folder + "high.webp"))
        # a reverse holo on the card's own product shows the plain card
        self.assertEqual(eng["Reverse Holo"]["image"], folder + "low.webp")
        # the Prize Pack printing is a TCGplayer product of its own, whose picture shows its stamp
        prize = next(x for x in eng.values() if x["productId"] == "333")
        self.assertEqual((prize["image"], prize["imageLarge"]),
                         (bc.CDN + "333_in_400x400.jpg", bc.CDN + "333_in_1000x1000.jpg"))

    def test_japanese_pictures_come_from_tcgplayer_first(self):
        rows = bc.printing_rows(self.units)
        jp = next(x for x in rows[134] if x["lang"] == "JP")
        self.assertEqual((jp["image"], jp["imageLarge"]),
                         (bc.CDN + "444_in_400x400.jpg", bc.CDN + "444_in_1000x1000.jpg"))


class GroupDates(unittest.TestCase):
    """TCGCSV dates groups TCGplayer never dated with its own build time."""
    BUILD_TIME = "2026-11-16T20:00:05.7404829Z"

    def test_a_real_date_is_kept(self):
        self.assertEqual(bc.group_date("2009-02-10T00:00:00"), "2009-02-10")
        self.assertEqual(bc.group_date("2025-09-05"), "2025-09-05")

    def test_the_build_time_is_no_date(self):
        self.assertEqual(bc.group_date(self.BUILD_TIME), "")
        self.assertEqual(bc.group_date("2026-11-16T20:00:05.740154Z"), "")
        self.assertEqual(bc.group_date(None), "")
        self.assertEqual(bc.group_date(""), "")

    def test_undated_promos_get_no_release_date(self):
        tdx, tcg = fixture()
        tcg["groups"][85].append({"groupId": 24206, "name": "Vending Machine cards Series 1 (Blue)",
                                  "publishedOn": self.BUILD_TIME})
        tcg["products"][(85, 24206)] = [{"productId": 555, "name": "Vaporeon",
                                         "extendedData": ext(number="134", rarity="Common", jtype="Water")}]
        tcg["groups"][3].append({"groupId": 2175, "name": "Burger King Promos", "publishedOn": self.BUILD_TIME})
        tcg["products"][(3, 2175)] = [{"productId": 666, "name": "Vaporeon (Burger King)",
                                       "extendedData": ext(number="9/12", rarity="Promo", ctype="Water")}]
        tcg["subtypes"].update({"555": {"Normal": True}, "666": {"Holofoil": True}})
        builder = bc.Builder(tdx, tcg, {}, bc.Species(SPECIES))
        rows = bc.printing_rows(builder.build())[134]
        dated = {x["productId"]: x["released"] for x in rows}
        self.assertEqual(dated.get("555"), "")
        self.assertEqual(dated.get("666"), "")
        # a dated group keeps its day, and the undated ones sort after it
        self.assertEqual(dated["444"], "2025-01-24")
        row = {x["productId"]: {**x, "id": x["productId"]} for x in rows}
        self.assertGreater(bc.sort_key(row["555"]), bc.sort_key(row["444"]))


class PublishedHistory(unittest.TestCase):
    """A run with an empty price-history cache (a fresh GitHub runner) must
    still know the subtypes the site's own history/ files have seen."""

    def test_cold_cache_keeps_the_1st_edition_printings(self):
        with tempfile.TemporaryDirectory() as tmp:
            site, cold = Path(tmp) / "history", Path(tmp) / "cache"
            site.mkdir()
            (site / "134-vaporeon.json").write_text(
                '{"v":1,"start":"2024-02-12","step":7,"n":2,"s":{\n'
                '"444|1st Edition":[0,500,null],\n"444|Holofoil":[1,null]\n}}\n', encoding="utf-8")
            history: dict = {}
            for folder in (cold, site):  # as the weekly Action passes them
                src.history_subtypes(folder, out=history)
        self.assertEqual(history, {"444": {"1st Edition"}}, "a series with no price says nothing")
        tdx, tcg = fixture()

        def jp(hist):
            units = bc.Builder(tdx, tcg, hist, bc.Species(SPECIES)).build()
            return {p["label"]: p["pid"] for u in units if u["lang"] == "JP" for p in u["printings"]}

        self.assertEqual(jp({}), {"Standard": "444"})
        self.assertEqual(jp(history), {"1st Edition": "444", "Standard": "444"})


class Pictures(unittest.TestCase):
    def unit(self, lang, image=None, local="030"):
        code = "en" if lang == "ENG" else "ja"
        return {"lang": lang, "tcgdex": {"lang": code, "serie": "swsh", "set": "swsh4", "local": local, "image": image}}

    def test_order_by_language(self):
        folder = "https://assets.tcgdex.net/ja/swsh/swsh4/030/"
        self.assertEqual(bc.picture(self.unit("JP"), "9", "9"),
                         (bc.CDN + "9_in_400x400.jpg", bc.CDN + "9_in_1000x1000.jpg"))
        self.assertEqual(bc.picture(self.unit("JP"), ""), (folder + "low.webp", folder + "high.webp"))
        self.assertEqual(bc.picture({"lang": "ENG", "tcgdex": None}, "9"),
                         (bc.CDN + "9_in_400x400.jpg", bc.CDN + "9_in_1000x1000.jpg"))
        self.assertEqual(bc.picture({"lang": "ENG", "tcgdex": None}, ""), ("", ""))

    def test_live_cards_say_whether_tcgdex_has_a_picture(self):
        live = self.unit("ENG", image="https://assets.tcgdex.net/en/me/me06/001")
        self.assertEqual(bc.picture(live, "5", "5")[1], "https://assets.tcgdex.net/en/me/me06/001/high.webp")
        # the API gave no picture: TCGplayer's, else none
        self.assertEqual(bc.picture(self.unit("ENG", image=""), "5", "5")[0], bc.CDN + "5_in_400x400.jpg")
        self.assertEqual(bc.picture(self.unit("ENG", image=""), ""), ("", ""))


# ---------------------------------------------------------------- the TCGdex live API

def live_routes(listing, details, etag='"v1"'):
    def answer_list(headers):
        if headers.get("If-None-Match") == etag:
            return 304, {}, b""
        return 200, {"Etag": etag}, body(listing)  # as the API spells it
    routes = {f"{src.TCGDEX_API}/en/sets": answer_list}
    for sid, data in details.items():
        routes[f"{src.TCGDEX_API}/en/sets/{sid}"] = (200, {}, body(data))
    return routes


class LiveApi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self.tmp.name)
        self.today = datetime(2026, 11, 17).date()
        self.tdx = {
            "sets": {
                "data/Sword & Shield/Vivid Voltage.ts": {"id": "swsh4", "asia": False},
                "data/Mega Evolution/Delta Reign.ts": {"id": "me06", "asia": False},
            },
            "cards": [
                {"set": "data/Sword & Shield/Vivid Voltage.ts", "localId": "030", "name": {"en": "Vaporeon"}},
                {"set": "data/Mega Evolution/Delta Reign.ts", "localId": "001", "name": {"en": "Bulbasaur"}},
            ],
        }
        self.listing = [{"id": "swsh4", "name": "Vivid Voltage", "cardCount": {"total": 1, "official": 185}},
                        {"id": "me06", "name": "Delta Reign", "cardCount": {"total": 2, "official": 141}},
                        {"id": "me10", "name": "Newer Still", "cardCount": {"total": 1, "official": 90}},
                        {"id": "jumbo", "name": "Jumbo cards", "cardCount": {"total": 1, "official": 1}}]
        brief = lambda sid, local, name: {"id": f"{sid}-{local}", "localId": local, "name": name,
                                          "image": f"https://assets.tcgdex.net/en/me/{sid}/{local}"}
        self.details = {
            "me06": {"id": "me06", "name": "Delta Reign", "releaseDate": "2026-11-07",
                     "cardCount": {"official": 141, "total": 2}, "serie": {"id": "me", "name": "Mega Evolution"},
                     "cards": [brief("me06", "001", "Bulbasaur"), brief("me06", "002", "Ivysaur")]},
            "me10": {"id": "me10", "name": "Newer Still", "releaseDate": "2026-11-14",
                     "cardCount": {"official": 90, "total": 1}, "serie": {"id": "me", "name": "Mega Evolution"},
                     "cards": [brief("me10", "005", "Pikachu")]},
            "jumbo": {"id": "jumbo", "name": "Jumbo cards", "releaseDate": "2014-01-01",
                      "cardCount": {"official": 1, "total": 1}, "serie": {"id": "misc", "name": "Misc"},
                      "cards": [brief("jumbo", "1", "Pikachu")]},
        }

    def tearDown(self):
        self.tmp.cleanup()

    def test_one_request_per_new_set_then_the_cache(self):
        http = FakeHttp(live_routes(self.listing, self.details))
        live = src.fetch_tcgdex_live(self.folder, http, self.tdx, "en", today=self.today)
        urls = [u for u, _ in http.calls]
        # the list, then me06 (more cards than the zip), me10 (not in it) and jumbo; never swsh4
        self.assertEqual(len(urls), 4)
        self.assertNotIn(f"{src.TCGDEX_API}/en/sets/swsh4", urls)
        self.assertEqual(live["requests"], 4)
        self.assertEqual(sorted(s["id"] for s in live["sets"]), ["me06", "me10"])
        self.assertEqual([s["id"] for s in live["older"]], ["jumbo"])
        me06 = next(s for s in live["sets"] if s["id"] == "me06")
        self.assertEqual(me06["_zipPath"], "data/Mega Evolution/Delta Reign.ts")

        # next week: the list answers 304 and no set is asked again
        again = FakeHttp(live_routes(self.listing, self.details))
        live = src.fetch_tcgdex_live(self.folder, again, self.tdx, "en", today=self.today)
        self.assertEqual(again.calls[0][1].get("If-None-Match"), '"v1"')
        self.assertEqual(again.count, 1)
        self.assertEqual(sorted(s["id"] for s in live["sets"]), ["me06", "me10"])

        # offline: the saved answers, nothing asked
        live = src.fetch_tcgdex_live(self.folder, None, self.tdx, "en", today=self.today)
        self.assertEqual((live["requests"], len(live["sets"])), (0, 2))

    def test_a_set_whose_count_changes_is_asked_again(self):
        src.fetch_tcgdex_live(self.folder, FakeHttp(live_routes(self.listing, self.details)), self.tdx, "en",
                              today=self.today)
        self.listing[2]["cardCount"]["total"] = 2
        http = FakeHttp(live_routes(self.listing, self.details, etag='"v2"'))
        src.fetch_tcgdex_live(self.folder, http, self.tdx, "en", today=self.today)
        self.assertEqual([u for u, _ in http.calls][1:], [f"{src.TCGDEX_API}/en/sets/me10"])

    def test_merge_adds_new_sets_and_missing_cards_only(self):
        live = src.fetch_tcgdex_live(self.folder, FakeHttp(live_routes(self.listing, self.details)), self.tdx, "en",
                                     today=self.today)
        added = bc.merge_live(self.tdx, live)
        self.assertEqual({a["set"]: a["cardsAdded"] for a in added}, {"me06": 1, "me10": 1})
        delta = [c for c in self.tdx["cards"] if c["set"] == "data/Mega Evolution/Delta Reign.ts"]
        self.assertEqual(sorted(c["localId"] for c in delta), ["001", "002"])
        meta = self.tdx["sets"]["tcgdex-api/en/me10"]
        self.assertEqual((meta["id"], meta["name"], meta["releaseDate"], meta["serie"]["id"], meta["asia"]),
                         ("me10", {"en": "Newer Still"}, "2026-11-14", "me", False))
        # running it twice adds nothing more
        self.assertEqual([a["cardsAdded"] for a in bc.merge_live(self.tdx, live)], [0, 0])


class LiveSetBuild(unittest.TestCase):
    """A set that only the live API has: no Dex numbers, rarity or variants,
    so the Pokémon comes from the name and the printings from TCGplayer."""

    @classmethod
    def setUpClass(cls):
        tdx, tcg = fixture()
        tcg["groups"][3].append({"groupId": 9998, "name": "ME10: Newer Still", "publishedOn": "2026-11-14T00:00:00"})
        tcg["products"][(3, 9998)] = [
            {"productId": 888, "name": "Pikachu", "extendedData": ext(number="005/090", rarity="Common", ctype="Lightning")},
            {"productId": 889, "name": "Zekrom", "extendedData": ext(number="006/090", rarity="Rare", ctype="Lightning")},
            {"productId": 890, "name": "Pikachu's Gift", "extendedData": ext(number="007/090", rarity="Uncommon",
                                                                             ctype="Trainer")},
        ]
        tcg["subtypes"].update({"888": {"Normal": True, "Reverse Holofoil": True}, "889": {"Holofoil": True},
                                "890": {"Normal": True}})
        live = {"sets": [{"id": "me10", "name": "Newer Still", "releaseDate": "2026-11-14",
                          "cardCount": {"official": 90, "total": 3}, "serie": {"id": "me", "name": "Mega Evolution"},
                          "cards": [{"localId": "005", "name": "Pikachu", "image": "https://assets.tcgdex.net/en/me/me10/005"},
                                    {"localId": "006", "name": "Zekrom"},
                                    {"localId": "007", "name": "Pikachu's Gift"}],
                          "_zipPath": "", "_lang": "en"}], "older": []}
        bc.merge_live(tdx, live)
        cls.builder = bc.Builder(tdx, tcg, {}, bc.Species(SPECIES))
        cls.units = cls.builder.build()
        cls.rows = bc.printing_rows(cls.units)

    def test_placed_by_name_and_dex_from_the_name(self):
        placed = self.builder.setmap["tcgdex-api/en/me10"]
        self.assertEqual(placed["gids"], [9998])
        pika = [u for u in self.units if u["name"] == "Pikachu" and u["lang"] == "ENG"]
        self.assertEqual(len(pika), 1)
        self.assertEqual(pika[0]["dex"], [25])
        self.assertTrue(pika[0]["tcgdex"])
        self.assertEqual({p["label"]: p["pid"] for p in pika[0]["printings"]},
                         {"Standard": "888", "Reverse Holo": "888"})
        self.assertGreaterEqual(self.builder.report["dexFromName"]["ENG"], 2)

    def test_a_trainer_named_after_a_pokemon_is_left_out(self):
        self.assertFalse([u for u in self.units if u["name"] == "Pikachu's Gift"])

    def test_live_pictures(self):
        pika = next(r for r in self.rows[25] if r["variant"] == "Standard")
        self.assertEqual(pika["imageLarge"], "https://assets.tcgdex.net/en/me/me10/005/high.webp")
        zekrom = next(r for r in self.rows[644] if r["productId"] == "889")
        self.assertEqual(zekrom["image"], bc.CDN + "889_in_400x400.jpg")


# ---------------------------------------------------------------- saved binder cards

class BinderStillFindsCards(unittest.TestCase):
    """A copy saved against today's catalog still finds its card in the new
    list by id (findCard's first rule), and a printing the new list lost is
    marked unmatched instead of being moved onto another card."""

    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright
            from test_js_modules import launch
        except ImportError:
            raise unittest.SkipTest("Playwright is not installed")
        cls.pw = sync_playwright().start()
        try:
            cls.browser = launch(cls.pw)
        except Exception as exc:
            cls.pw.stop()
            raise unittest.SkipTest(f"no browser: {exc}")

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def test_reconcile(self):
        tdx, tcg = fixture()
        species = bc.Species(SPECIES)
        units = bc.Builder(tdx, tcg, {}, species).build()
        rows = bc.printing_rows(units)
        today = [
            {"id": "134-swsh4-30-normal", "name": "Vaporeon", "lang": "ENG", "variant": "Standard", "rarity": "Standard · Rare",
             "set": "Vivid Voltage · 030/185", "setName": "Vivid Voltage", "cardNumber": "030/185", "released": "2020-11-13",
             "productId": "222", "image": "", "imageLarge": ""},
            {"id": "134-swsh4-30-reverseHolo", "name": "Vaporeon", "lang": "ENG", "variant": "Reverse Holo",
             "rarity": "Reverse Holo · Rare", "set": "Vivid Voltage · 030/185", "setName": "Vivid Voltage",
             "cardNumber": "030/185", "released": "2020-11-13", "productId": "222", "image": "", "imageLarge": ""},
            {"id": "134-swsh4-30-setStampStaff", "name": "Vaporeon", "lang": "ENG", "variant": "Expansion Stamp (Staff)",
             "rarity": "Expansion Stamp (Staff) · Rare", "set": "Vivid Voltage · 030/185", "setName": "Vivid Voltage",
             "cardNumber": "030/185", "released": "2020-11-13", "productId": "222", "image": "", "imageLarge": ""},
        ]
        cards, _, _ = bc.assign_ids({134: rows[134]}, species, {"134-vaporeon": {"cards": today}}, {})
        new_cards = [{k: c[k] for k in bc.CARD_FIELDS} for c in cards["134-vaporeon"]]
        page = self.browser.new_page()
        try:
            result = page.evaluate("""async ([core, today, fresh]) => {
                const module = { exports: {} };
                new Function("module", "exports", core)(module, module.exports);
                const C = module.exports;
                const counts = C.pidCounts(today);
                const copies = today.map((c, i) => ({ uid: "u" + i, card: c.id, species: "134-vaporeon",
                                                      snap: C.snapOf(c, counts) }));
                const found = copies.map(c => { const hit = C.findCard(c, fresh); return hit && [hit.card.id, hit.rule]; });
                const patches = C.reconcile(copies, { key: "134-vaporeon", cards: fresh });
                return { found, kinds: patches.map(p => [p.uid, p.kind]) };
            }""", [(ROOT / "search" / "collection-core.js").read_text(encoding="utf-8"), today, new_cards])
        finally:
            page.close()
        self.assertEqual(result["found"][0], ["134-swsh4-30-normal", "id"])
        self.assertEqual(result["found"][1], ["134-swsh4-30-reverseHolo", "id"])
        self.assertIsNone(result["found"][2])
        self.assertIn(["u2", "unmatched"], result["kinds"])
        self.assertNotIn("moved", [k for _, k in result["kinds"]])


if __name__ == "__main__":
    unittest.main()
