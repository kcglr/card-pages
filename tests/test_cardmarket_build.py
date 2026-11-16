import unittest

from search.build_cardmarket_links import literal, index_catalog, match_card


class StaticCardmarketTests(unittest.TestCase):
    def test_literal_reader_handles_comments_without_executing_source(self):
        source = "const card: Card = {\n\tname: {en: 'Mew'},\n\tvariants: [/* note */{type:'holo',thirdParty:{cardmarket:123}}],\n}"
        self.assertEqual(literal(source, "name"), {"en": "Mew"})
        self.assertEqual(literal(source, "variants")[0]["thirdParty"]["cardmarket"], 123)
        for value in ("runCode()", "1 + 2", "{'en':'Mew','en':'Pikachu'}"):
            with self.assertRaises(ValueError):
                literal("const card = {\n\tname: " + value + ",\n}", "name")

    def test_static_rgb_matching_preserves_language_species_and_finish(self):
        variant = {"type": "holo", "thirdParty": {"cardmarket": 123}}
        source = {"lang": "en", "name": "Mew", "localId": "B", "set": {"id": "me05.5", "name": "30th Celebration"}, "dexId": [151], "variants_detailed": [variant]}
        jp = {**source, "lang": "ja", "set": {"id": "M6a", "name": "Japanese set"}}
        indexed = index_catalog([source, jp])
        card = {"id": "151-me55-B-holo", "name": "Mew", "setName": "30th Celebration", "cardNumber": "B/RGB", "lang": "ENG", "variant": "Holo"}
        self.assertIn("idProduct=123&language=1", match_card(card, indexed))
        self.assertIn("language=7", match_card({**card, "id": "151-jpn_m6a-B-holo", "lang": "JP"}, indexed))
        for changes in ({"lang": "CN"}, {"cardNumber": "G/RGB"}, {"variant": "Metal Card"}, {"name": "Pikachu"}, {"id": "25-jpn_m6a-B-holo", "lang": "JP"}):
            self.assertEqual(match_card({**card, **changes}, indexed), "")


if __name__ == "__main__":
    unittest.main()
