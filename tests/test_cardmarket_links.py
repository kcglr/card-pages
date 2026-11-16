import unittest
from unittest.mock import patch

import cardmarket_links as cm


def card(**overrides):
    return {"name": "Mew ex", "setName": "151", "cardNumber": "205/165", "lang": "ENG", "variant": "Holo", **overrides}


def variant(kind="holo", pid=733800, **extra):
    return {"type": kind, "size": "standard", "thirdParty": {"cardmarket": pid}, **extra}


def candidate(variants=None, **extra):
    return {"name": "Mew ex", "localId": "205", "set": {"name": "151"}, "variants_detailed": variants or [variant()], **extra}


class CardmarketTests(unittest.TestCase):
    def test_exact_identity_is_required(self):
        self.assertEqual(cm.select_product(card(), candidate()), "733800")
        for data in (candidate(name="Charizard ex"), candidate(localId="151"), candidate(set={"name": "Paldean Fates"})):
            self.assertEqual(cm.select_product(card(), data), "")

    def test_known_promo_and_ex_set_aliases_keep_number_and_finish(self):
        self.assertEqual(cm.select_product(card(setName="Sword & Shield Promos", cardNumber="SWSH 001"), candidate(localId="SWSH001", set={"name":"SWSH Black Star Promos"})), "733800")
        self.assertEqual(cm.select_product(card(setName="EX Sandstorm"), candidate(set={"name":"Sandstorm"})), "733800")
        self.assertTrue(cm.variant_matches("Expansion Stamp", variant(stamp=["set-logo"])))
        self.assertFalse(cm.variant_matches("Expansion Stamp", variant(stamp=["set-logo", "staff"])))

    def test_regular_metal_and_jumbo_use_different_products(self):
        data = candidate([variant(pid=720951), variant(foil="gold"), variant("metal", 720951, foil="gold"), variant(pid=814545, size="jumbo")])
        self.assertEqual(cm.select_product(card(), data), "733800")
        self.assertEqual(cm.select_product(card(variant="Metal Card"), data), "720951")
        self.assertEqual(cm.select_product(card(variant="Jumbo"), data), "814545")

    def test_stamped_and_special_printings_do_not_get_base_link(self):
        for finish in ("Play! Pokémon", "No Symbol", "Cosmos Holo", "Unrecognized finish", "1st Edition"):
            self.assertEqual(cm.select_product(card(variant=finish), candidate()), "")

    def test_ambiguous_variant_does_not_choose_first(self):
        self.assertEqual(cm.select_product(card(), candidate([variant(pid=111), variant(pid=222)])), "")

    def test_first_edition_and_reverse_match_their_own_variant(self):
        self.assertTrue(cm.variant_matches("1st Edition (Holo)", variant(stamp=["1st-edition"])))
        self.assertFalse(cm.variant_matches("Holo", variant(stamp=["1st-edition"])))
        self.assertTrue(cm.variant_matches("Reverse Holo", variant("reverse")))
        self.assertFalse(cm.variant_matches("Reverse Holo", variant("reverse", foil="masterball")))

    def test_resolution_returns_product_not_search(self):
        with patch.object(cm, "fetch_json", side_effect=[[{"id": "sv03.5-205", "name": "Mew ex", "localId": "205"}], candidate()]):
            result = cm.resolve_cardmarket(card())
        self.assertEqual(result["status"], "matched")
        self.assertEqual(result["url"], "https://www.cardmarket.com/en/Pokemon/Products?idProduct=733800&language=1")

    def test_japanese_identity_is_checked_before_matching(self):
        jp = card(id="151-jpn_sv2a-205-holo", lang="JP")
        data = candidate(set={"id": "SV2a"}, dexId=[151])
        with patch.object(cm, "fetch_json", return_value=data):
            self.assertIn("language=7", cm.resolve_cardmarket(jp)["url"])
        with patch.object(cm, "fetch_json", return_value={**data, "dexId": [6]}):
            self.assertEqual(cm.resolve_cardmarket(jp)["url"], "")

    def test_unavailable_or_unsupported_never_falls_back_to_english(self):
        with patch.object(cm, "fetch_json", side_effect=OSError("offline")):
            self.assertEqual(cm.resolve_cardmarket(card())["status"], "unavailable")
        with patch.object(cm, "fetch_json") as fetch:
            self.assertEqual(cm.resolve_cardmarket(card(lang="CN"))["url"], "")
            fetch.assert_not_called()

    def test_product_url_validation(self):
        self.assertTrue(cm.product_url("https://www.cardmarket.com/en/Pokemon/Products?idProduct=733746"))
        for url in ("https://www.cardmarket.com/en/Pokemon/Products/Search?searchString=Mew", "https://www.cardmarket.com.evil.test/en/Pokemon/Products?idProduct=1", "javascript:alert(1)"):
            self.assertEqual(cm.product_url(url), "")


if __name__ == "__main__":
    unittest.main()
