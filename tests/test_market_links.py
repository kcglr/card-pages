import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

import market_links as links


def card(**overrides):
    return {"name": "Mew ex", "setName": "151", "cardNumber": "151/165", "lang": "ENG", "variant": "Holo", **overrides}


def product(title="Mew ex #151", set_name="Pokemon Scarlet & Violet 151", slug="mew-ex-151"):
    return {"title": title, "set": set_name, "url": links.PC + "/game/pokemon-scarlet-&-violet-151/" + slug}


class IdentityMatchingTests(unittest.TestCase):
    def test_rgb_number_without_hash_is_an_exact_color_and_language_match(self):
        for color in "RGB":
            data = card(name="Mew", setName="30th Celebration", cardNumber=color + "/RGB")
            actual = product("Mew " + color + "/RGB", "Pokemon 30th Celebration")
            self.assertTrue(links.matches(data, actual))
            self.assertFalse(links.matches({**data, "lang": "JP"}, actual))
            self.assertFalse(links.matches({**data, "cardNumber": "X/RGB"}, actual))
        self.assertEqual(links.product_identity("30th Celebration Booster Box"), ("", ""))

    def test_chinese_rgb_uses_the_source_color_not_an_english_card(self):
        data = card(id="151-scn_30th-B-holo", name="Mew", setName="30th Celebration", cardNumber="168/103", lang="CN", rarity="RGB Rare")
        self.assertTrue(links.matches(data, product("Mew B/RGB", "Pokemon Chinese 30th Celebration")))
        self.assertFalse(links.matches(data, product("Mew R/RGB", "Pokemon Chinese 30th Celebration")))
        self.assertFalse(links.matches(data, product("Mew B/RGB", "Pokemon 30th Celebration")))

    def test_promo_prefix_and_gallery_numbers(self):
        self.assertEqual(links.card_number("SVP 046"), "svp46")
        self.assertTrue(links.matches(card(setName="Scarlet & Violet Promos", cardNumber="SVP 053"), product("Mew ex #53", "Pokemon Promo")))
        self.assertTrue(links.matches(card(name="Mew", setName="Crown Zenith: Galarian Gallery", cardNumber="GG10/GG70"), product("Mew #GG10", "Pokemon Crown Zenith")))
        self.assertFalse(links.matches(card(name="Mew", setName="Crown Zenith: Galarian Gallery", cardNumber="GG10/GG70"), product("Mew #10", "Pokemon Crown Zenith")))

    def test_fallback_search_uses_only_words_pricecharting_titles_contain(self):
        # PriceCharting returns "no results found" when any query word is absent,
        # so set names and printing words are never part of the search.
        self.assertEqual(links.search_query(card(name="Mew", setName="30th Celebration", cardNumber="B/RGB")), "Mew B/RGB")
        self.assertEqual(links.search_query(card(name="Charizard", setName="FireRed & LeafGreen", cardNumber="4/112")), "Charizard 4")
        self.assertEqual(links.search_query(card(name="Bulbasaur", setName="Pokémon Card 151", cardNumber="001/165", lang="JP", variant="Poké Ball Holo")), "Bulbasaur 1 Japanese")
        self.assertEqual(links.search_query(card(setName="Scarlet & Violet Promos", cardNumber="SVP 053")), "Mew ex 53")
        self.assertEqual(links.search_query(card(name="Vaporeon", setName="Brilliant Stars: Trainer Gallery", cardNumber="TG02/TG30")), "Vaporeon TG02")
        self.assertEqual(links.search_query(card(lang="JP", setName="Scarlet & Violet Promos", cardNumber="098/SV-P")), "Mew ex 98 Japanese")

    def test_search_result_relative_rgb_link_is_parsed(self):
        parser = links.ProductParser()
        parser.feed('<tr data-product="1"><td class="title"><a href="/game/pokemon-30th-celebration/mew-brgb">Mew B/RGB</a></td><td class="console"><a href="/console/pokemon-30th-celebration">Pokemon 30th Celebration</a></td></tr>')
        self.assertEqual(parser.result()[0]["url"], links.PC + "/game/pokemon-30th-celebration/mew-brgb")

    def test_console_page_relative_urls_use_known_set(self):
        parser = links.ProductParser(console="Pokemon Scarlet & Violet 151")
        parser.feed('<tr data-product="123"><td class="title"><a href="/game/pokemon-scarlet-&amp;-violet-151/mew-ex-151">Mew ex #151</a></td></tr>')
        self.assertEqual(parser.result(), [product()])

    def test_console_page_does_not_accept_offsite_products(self):
        parser = links.ProductParser(console="Pokemon Scarlet & Violet 151")
        parser.feed('<tr data-product="123"><td class="title"><a href="https://example.com/game/set/card">Mew ex #151</a></td></tr>')
        self.assertEqual(parser.result(), [])

    def test_mew_example_matches_exact_card(self):
        self.assertTrue(links.matches(card(), product()))
        self.assertFalse(links.matches(card(), product("Mew ex #205")))
        self.assertFalse(links.matches(card(), product("Charizard ex #151")))

    def test_language_and_set_are_required(self):
        japanese = product(set_name="Pokemon Japanese Scarlet & Violet 151")
        self.assertFalse(links.matches(card(), japanese))
        self.assertTrue(links.matches(card(lang="JP", setName="Pokémon Card 151"), japanese))
        self.assertFalse(links.matches(card(), product(set_name="Pokemon Korean Scarlet & Violet 151")))
        self.assertFalse(links.matches(card(), product(set_name="Pokemon Paldean Fates")))

    def test_chinese_catalog_alias(self):
        self.assertTrue(links.matches(card(lang="CN", setName="Collection 151"), product(set_name="Pokemon Chinese 151 Collect")))

    def test_english_promo_alias_does_not_merge_japanese_promo_eras(self):
        self.assertTrue(links.matches(card(setName="XY Promos", cardNumber="XY126"), product("Mew ex #XY126", "Pokemon Promo")))
        self.assertFalse(links.matches(card(lang="JP", setName="XY Promos", cardNumber="126/XY-P"), product("Mew ex #126", "Pokemon Japanese Promo")))

    def test_variant_never_substituted(self):
        base = card(cardNumber="205/165")
        metal = product("Mew Ex [Metal] #205")
        jumbo = product("Mew ex [Jumbo] #205")
        self.assertFalse(links.matches(base, metal))
        self.assertFalse(links.matches(base, jumbo))
        self.assertTrue(links.matches({**base, "variant": "Metal Card"}, metal))
        self.assertFalse(links.matches({**base, "variant": "Metal Card"}, jumbo))
        self.assertTrue(links.matches(card(variant="Play! Pokémon"), product("Mew Ex [Prize Pack] #151")))

    def test_first_edition_and_reverse_are_separate(self):
        base = card(name="Vaporeon", setName="Jungle", cardNumber="012/064")
        first = product("Vaporeon [1st Edition] #12", "Pokemon Jungle")
        self.assertFalse(links.matches(base, first))
        self.assertTrue(links.matches({**base, "variant": "1st Edition"}, first))
        self.assertFalse(links.matches({**base, "variant": "Reverse Holo"}, first))

    def test_custom_variant_does_not_become_base_printing(self):
        for variant in ("No Symbol", "Cosmos Holo", "Expansion Stamp", "Unrecognized special printing"):
            self.assertFalse(links.matches(card(variant=variant), product()))


class SetAndPrintingToleranceTests(unittest.TestCase):
    """Real catalog names that PriceCharting spells differently."""

    def test_set_names_match_by_words_not_exact_spelling(self):
        pairs = [("FireRed & LeafGreen", "Pokemon Fire Red & Leaf Green", "ENG"),
                 ("EX Team Magma vs Team Aqua", "Pokemon Team Magma & Team Aqua", "ENG"),
                 ("Expedition Base Set", "Pokemon Expedition", "ENG"),
                 ("Battle Academy 2020: Mewtwo Deck", "Pokemon 2020 Battle Academy", "ENG"),
                 ("Scarlet & Violet—151", "Pokemon Scarlet & Violet 151", "ENG"),
                 ("Pokémon VS", "Pokemon Japanese VS", "JP"),
                 ("Terastal Festival ex", "Pokemon Japanese Terastal Festival", "JP"),
                 ("Crown Zenith: Galarian Gallery", "Pokemon Crown Zenith", "ENG")]
        for ours, theirs, lang in pairs:
            data = card(name="Pikachu", setName=ours, cardNumber="25/100", lang=lang, variant="Standard")
            self.assertTrue(links.matches(data, product("Pikachu #25", theirs)), ours)

    def test_unrelated_or_tied_sets_never_match(self):
        data = card(name="Bulbasaur", setName="Shining Darkness", cardNumber="001/119", lang="JP", variant="Standard")
        self.assertFalse(links.matches(data, product("Bulbasaur #1", "Pokemon Japanese Shining Legends")))
        # A set name with an extra distinguishing word is a different product.
        for ours, theirs, lang in [("EX Battle Boost", "Pokemon Japanese GX Battle Boost", "JP"),
                                   ("MEGA Starter Set ex Deck Eevee ex", "Pokemon Japanese Mega Starter Deck Gengar Ex", "JP"),
                                   ("Happy Set 4 — Happy Pack", "Pokemon Chinese Gem Pack 4", "CN"),
                                   ("Scarlet & Violet", "Pokemon Scarlet & Violet 151", "ENG"),
                                   ("Sun & Moon Promos", "Pokemon Sun & Moon", "ENG")]:
            data = card(name="Pikachu", setName=ours, cardNumber="25/100", lang=lang, variant="Standard")
            self.assertFalse(links.matches(data, product("Pikachu #25", theirs)), ours)
        # The exact set wins when it is known, even if this card's number is only found elsewhere.
        data = card(name="Caterpie", setName="Expansion Pack", cardNumber="002/102", lang="JP", variant="Standard")
        other = product("Caterpie #2", "Pokemon Japanese Expedition Expansion Pack")
        self.assertEqual(links.best_match(data, [other], ["Pokemon Japanese Expansion Pack"]), "")
        tied = [product("Pikachu #25", "Pokemon Legends Awakened", "a"), product("Pikachu #25", "Pokemon Hidden Legends", "b")]
        self.assertEqual(links.best_match(card(name="Pikachu", setName="Legends", cardNumber="25"), tied), "")

    def test_dashes_separate_words(self):
        self.assertEqual(links.normalize("Scarlet & Violet—151"), "scarlet violet 151")
        self.assertEqual(links.normalize("Unlimited (1999–2000) Pokémon"), "unlimited 1999 2000 pokemon")

    def test_printing_words_are_compared_as_tags(self):
        base = dict(name="Bulbasaur", setName="Base Set", cardNumber="44/102")
        listings = [product("Bulbasaur #44", "Pokemon Base Set", "plain"),
                    product("Bulbasaur [1st Edition] #44", "Pokemon Base Set", "first"),
                    product("Bulbasaur [Shadowless] #44", "Pokemon Base Set", "shadowless"),
                    product("Bulbasaur [1999-2000] #44", "Pokemon Base Set", "late")]
        expected = {"3rd Print (Unlimited)": "plain", "1st Edition (Shadowless)": "first",
                    "2nd Print (Shadowless)": "shadowless", "4th Print (1999-2000)": "late",
                    "Unlimited (1999–2000)": "late", "Sunbeam Misprint": ""}
        for variant, slug in expected.items():
            url = links.best_match(card(variant=variant, **base), listings)
            self.assertEqual(url.rsplit("/", 1)[-1] if url else "", slug, variant)
        self.assertTrue(links.matches(card(variant="Reverse Holo", lang="JP", setName="Pokémon Card 151"),
                                      product("Mew ex [Reverse] #151", "Pokemon Japanese Scarlet & Violet 151")))
        self.assertFalse(links.matches(card(variant="Standard"), product("Mew ex [Holo] #151")))
        # "Mirror" is its own printing on both sides, and Non-Holo is not the plain listing.
        mirror = product("Mew ex [Mirror Holo] #151", "Pokemon Japanese Start Deck 100 Battle Collection")
        self.assertTrue(links.matches(card(variant="Mirror Holo", lang="JP", setName="Start Deck 100 Battle Collection"), mirror))
        self.assertFalse(links.matches(card(variant="Reverse Holo", lang="JP", setName="Start Deck 100 Battle Collection"), mirror))
        holo_and_non = [product("Azumarill #1", "Pokemon Team Rocket Returns", "holo"),
                        product("Azumarill [Non Holo] #1", "Pokemon Team Rocket Returns", "non")]
        rocket = dict(name="Azumarill", setName="EX Team Rocket Returns", cardNumber="1/109")
        self.assertTrue(links.best_match(card(variant="Holo", **rocket), holo_and_non).endswith("/holo"))
        self.assertTrue(links.best_match(card(variant="Non-Holo", **rocket), holo_and_non).endswith("/non"))

    def test_duplicate_misspelled_listing_does_not_hide_the_exact_name(self):
        listings = [product("Flaaffy #15", "Pokemon Promo", "right"), product("Flaafy #15", "Pokemon Promo", "typo")]
        data = card(name="Flaaffy", setName="Scarlet & Violet Promos", cardNumber="SVP015", variant="Standard")
        self.assertTrue(links.best_match(data, listings).endswith("/right"))

    def test_japanese_promo_era_is_part_of_the_number(self):
        data = card(lang="JP", setName="Black & White Promos", cardNumber="144/BW-P", name="Rayquaza", variant="Standard")
        self.assertTrue(links.matches(data, product("Rayquaza #144/BW-P", "Pokemon Japanese Promo")))
        self.assertFalse(links.matches(data, product("Rayquaza #144/XY-P", "Pokemon Japanese Promo")))

    def test_numberless_vintage_listing_matches_only_a_unique_name(self):
        data = card(lang="JP", setName="Shining Darkness", cardNumber="001/119", name="Bulbasaur", variant="Standard")
        listing = product("Bulbasaur", "Pokemon Japanese Shining Darkness", "bulbasaur")
        self.assertTrue(links.matches(data, listing))
        self.assertEqual(links.best_match(data, [listing, product("Bulbasaur", "Pokemon Japanese Shining Darkness", "other")]), "")
        self.assertFalse(links.matches({**data, "name": "Ivysaur"}, listing))

    def test_pricecharting_spelling_differences_in_names(self):
        data = card(lang="JP", setName="Snow Hazard", cardNumber="097/071", name="Chien-Pao ex")
        self.assertTrue(links.matches(data, product("Chien-Pai ex #97", "Pokemon Japanese Snow Hazard")))
        self.assertFalse(links.matches({**data, "name": "Caterpie"}, product("Ivysaur #97", "Pokemon Japanese Snow Hazard")))


class ParsingAndResolutionTests(unittest.TestCase):
    def test_search_html_entities_and_product_fields(self):
        parser = links.ProductParser()
        parser.feed('''<tr data-product="5809536"><td class="image"><a href="https://www.pricecharting.com/game/pokemon-scarlet-&amp;-violet-151/mew-ex-151"><img></a></td>
          <td class="title"><a href="https://www.pricecharting.com/game/pokemon-scarlet-&amp;-violet-151/mew-ex-151">Mew ex #151</a><div><a href="/console/other">Other</a></div></td>
          <td class="console phone-landscape-hidden"><a href="/console/pokemon-scarlet-&amp;-violet-151">Pokemon Scarlet &amp; Violet 151</a></td></tr>''')
        self.assertEqual(parser.result(), [product()])

    def test_single_product_redirect_is_parsed_and_checked(self):
        parser = links.ProductParser()
        parser.feed('<title>Mew Ex [Metal] #205 Prices | Pokemon Scarlet &amp; Violet 151 | Pokemon Cards</title><link rel="canonical" href="https://www.pricecharting.com/game/pokemon-scarlet-&amp;-violet-151/mew-ex-metal-205">')
        result = parser.result()[0]
        self.assertTrue(links.matches(card(cardNumber="205/165", variant="Metal Card"), result))
        self.assertFalse(links.matches(card(cardNumber="205/165"), result))

    def test_only_valid_product_urls_are_accepted(self):
        for url in ("https://www.pricecharting.com/search-products?q=Mew", "https://pricecharting.com.evil.test/game/a/b", "javascript:alert(1)", "https://www.tcgplayer.com/product/516566"):
            self.assertEqual(links.pc_product_url(url), "")

    def test_resolution_selects_exact_identity_and_caches(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(links, "CACHE", Path(folder)), patch.object(links, "known_consoles", return_value={}), patch.object(links, "_fetch_products", return_value=[product("Charizard ex #199"), product("Mew ex #205"), product()]) as fetch:
            first = links.resolve_pricecharting(card())
            self.assertEqual(first["status"], "matched")
            self.assertEqual(first["url"], product()["url"])
            self.assertEqual(links.resolve_pricecharting(card()), first)
            self.assertEqual(fetch.call_count, 1)

    def test_ambiguous_or_missing_matches_never_guess(self):
        for products in ([], [product(), product(slug="mew-ex-another-151")]):
            with tempfile.TemporaryDirectory() as folder, patch.object(links, "CACHE", Path(folder)), patch.object(links, "known_consoles", return_value={}), patch.object(links, "_fetch_products", return_value=products):
                result = links.resolve_pricecharting(card())
                self.assertEqual(result["status"], "not_found")
                self.assertEqual(result["url"], "")

    def test_network_failure_has_explicit_status(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(links, "CACHE", Path(folder)), patch.object(links, "known_consoles", return_value={}), patch.object(links, "_fetch_products", side_effect=urllib.error.URLError("offline")):
            self.assertEqual(links.resolve_pricecharting(card())["status"], "unavailable")


class PoliteBuildTests(unittest.TestCase):
    """search/build_market_links.py: a 429 stops the asking, and a set that
    couldn't be read keeps the links it had."""

    def setUp(self):
        import sys
        from collections import defaultdict
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "search"))
        import build_market_links as bml
        self.bml = bml
        self.index = defaultdict(list)
        bml.STOP.clear()
        self.addCleanup(bml.STOP.clear)

    def test_a_429_stops_every_later_request(self):
        asked = []

        def fetch(url, retries=1):
            asked.append(url)
            raise links.RateLimited(url + ": 429 Too Many Requests")

        with patch.object(links, "fetch_html", side_effect=fetch), patch.object(self.bml, "GAP", 0):
            with self.assertRaises(links.RateLimited):
                self.bml.polite_fetch(links.PC + "/console/a")
            with self.assertRaises(links.RateLimited):
                self.bml.polite_fetch(links.PC + "/console/b")
        self.assertEqual(len(asked), 1, "nothing is asked after a 429")

    def test_a_429_is_not_retried(self):
        calls = []

        def opener(request, timeout=20):
            calls.append(request.full_url)
            raise urllib.error.HTTPError(request.full_url, 429, "Too Many Requests", {}, None)

        with patch.object(links.urllib.request, "urlopen", side_effect=opener):
            with self.assertRaises(links.RateLimited):
                links.fetch_html(links.PC + "/console/a", retries=3)
        self.assertEqual(len(calls), 1)

    def test_a_failed_set_keeps_its_links(self):
        jungle = card(name="Vaporeon", setName="Jungle", cardNumber="12/64", id="134-base2-12-holo")
        fossil = card(name="Lapras", setName="Fossil", cardNumber="10/62", id="131-base3-10-holo")
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            (out / "134-vaporeon.json").write_text(json.dumps({
                "134-base2-12-holo": {"pricechartingUrl": "https://www.pricecharting.com/game/pokemon-jungle/vaporeon-12"},
                "134-base2-12-old": {"cardmarketUrl": "https://cardmarket.example/x"}}), encoding="utf-8")
            (out / "131-lapras.json").write_text(json.dumps({
                "131-base3-10-holo": {"pricechartingUrl": "https://www.pricecharting.com/game/pokemon-fossil/lapras-10"}}),
                encoding="utf-8")
            catalog = {"134-vaporeon": [jungle], "131-lapras": [fossil]}
            mapping = {("ENG", "Jungle"): "Pokemon Jungle", ("ENG", "Fossil"): "Pokemon Fossil"}
            matched, kept = self.bml.write_links(catalog, mapping, self.index, out, {"Pokemon Jungle"})
            vaporeon = json.loads((out / "134-vaporeon.json").read_text(encoding="utf-8"))
            lapras = json.loads((out / "131-lapras.json").read_text(encoding="utf-8"))
        self.assertEqual(kept, 1)
        self.assertIn("pricechartingUrl", vaporeon["134-base2-12-holo"], "Jungle failed, so its link stays")
        self.assertIn("134-base2-12-old", vaporeon, "other links stay too")
        self.assertNotIn("131-base3-10-holo", lapras, "Fossil was read and has no match, so the link goes")


class CutOffResponses(unittest.TestCase):
    """A response cut off mid-way crashed the whole PriceCharting step
    (run 44134279486); it must count as a failed set instead."""

    def test_an_incomplete_read_becomes_an_oserror_after_the_retries(self):
        import http.client

        calls = []

        class Cut:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def read(self, n=-1):
                raise http.client.IncompleteRead(b"")

        def opener(req, timeout=0):
            calls.append(req.full_url)
            return Cut()

        with patch("urllib.request.urlopen", opener), patch("time.sleep"):
            with self.assertRaises(OSError):
                links.fetch_html(links.PC + "/console/pokemon-base-set", retries=2)
        self.assertEqual(len(calls), 2)

    def test_a_429_still_stops_at_once(self):
        def opener(req, timeout=0):
            raise urllib.error.HTTPError(req.full_url, 429, "x", {}, None)

        with patch("urllib.request.urlopen", opener):
            with self.assertRaises(links.RateLimited):
                links.fetch_html(links.PC + "/console/pokemon-base-set", retries=3)


if __name__ == "__main__":
    unittest.main()
