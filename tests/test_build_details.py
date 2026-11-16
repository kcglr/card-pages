import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "search"))

import build_details  # noqa: E402


class CardDetailsTests(unittest.TestCase):
    def test_keeps_artist_series_and_found_in(self):
        raw = {
            "id": "658-xy0-14-normal",
            "artist": {"id": "x", "name": "  5ban   Graphics "},
            "set": {"name": "Kalos Starter Set", "series": "XY"},
            "firstFoundIn": "Ash-Greninja-EX Box",
        }
        self.assertEqual(build_details.card_details(raw), {"a": "5ban Graphics", "s": "XY", "f": "Ash-Greninja-EX Box"})

    def test_text_without_letters_is_missing(self):
        raw = {"artist": {"name": "—"}, "set": {"series": " "}, "collectorNote": "?"}
        self.assertEqual(build_details.card_details(raw), {})

    def test_note_that_names_the_product_replaces_found_in(self):
        raw = {
            "firstFoundIn": "Celebrations Elite Trainer Box",
            "collectorNote": "This promo was originally available in the Celebrations Elite Trainer Box.",
        }
        self.assertEqual(build_details.card_details(raw), {"n": raw["collectorNote"]})

    def test_promo_takes_the_day_it_was_first_found(self):
        raw = {
            "releaseDate": "2013-11-08",
            "firstFoundReleaseDate": "2015-12-24",
            "set": {"name": "XY Promos", "releaseDate": "2013-11-08"},
        }
        self.assertEqual(build_details.card_details(raw), {"d": "2015-12-24"})

    def test_protected_date_stays_and_month_only_is_marked(self):
        kept = {
            "releaseDate": "2014-06-12",
            "firstFoundReleaseDate": "2014-06-11",
            "protectedDateReason": "XY promo release date",
            "set": {"name": "XY Promos", "releaseDate": "2014-06-12"},
        }
        self.assertEqual(build_details.card_details(kept), {})
        month = dict(kept, protectedDateReason="Pokemon Center promo month confirmed; first day used for sorting")
        self.assertEqual(build_details.card_details(month), {"m": 1})

    def test_promo_dated_with_the_set_start_is_marked(self):
        raw = {"releaseDate": "2014-05-03", "set": {"name": "XY Unnumbered Promos", "releaseDate": "2014-05-03"}}
        self.assertEqual(build_details.card_details(raw), {"x": 1})
        boxed = {"releaseDate": "2014-05-03", "set": {"name": "XY", "releaseDate": "2014-05-03"}}
        self.assertEqual(build_details.card_details(boxed), {})

    def test_species_skips_cards_without_id_or_details(self):
        data = {"cards": [
            {"id": "a", "artist": {"name": "Ken Sugimori"}},
            {"id": "b"},
            {"artist": {"name": "No Id"}},
            "not a card",
        ]}
        self.assertEqual(build_details.species_details(data), {"cards": {"a": {"a": "Ken Sugimori"}}})


if __name__ == "__main__":
    unittest.main()
