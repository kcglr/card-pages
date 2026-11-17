# Our own card list: the dry run (2026-11-17)

This is the first full build of our own card list, made from TCGdex and
TCGplayer (via TCGCSV), as planned in `CARD-LIST-OPTIONS.md` §6–§8. It runs
beside the live catalog. Nothing on the site changed, `catalog.yml` publishes
what it did before, and nothing was published.

## How to run it

```
.venv/Scripts/python.exe -I -X utf8 search/build_catalog.py --out cache/own-catalog/dry-run
.venv/Scripts/python.exe -X utf8 search/check_catalog_binder.py --new cache/own-catalog/dry-run
.venv/Scripts/python.exe -m unittest discover -s tests
```

- **Without `--offline`, the builder fetches first.**
  - TCGdex sends its GitHub zip only when it has changed (one request, 304 when it hasn't).
  - TCGCSV is synced at most once a day, and only when its `last-updated.txt`
    has changed. Then only groups whose `modifiedOn` changed are fetched, with
    `If-Modified-Since`, one request at a time 250 ms apart, sending our User-Agent.
  - The first full sync took 1,369 requests and about 18 minutes. The second
    run made 1 request.
  - TCGdex's live API is asked for its English set list once (with its ETag),
    then once for each set the zip lacks or has fewer cards of; answers are
    saved in `cache/own-catalog/tcgdex-api/` and asked again only when a set's
    card count changes. The first run made 9 requests, the next ones 1.
- **The build** takes about 45 s. It never writes into `cache/pages-repo`.
- **Downloads** are cached in `cache/own-catalog/tcgdex/` and `cache/own-catalog/tcgcsv/`.
- **Options:**
  - `--only 134-vaporeon …` does a trial run.
  - `--carry-chinese` keeps today's Chinese printings.
  - `--save-ids` writes the id crosswalk.

## What it makes

It makes the same files as today: `data/<key>.json`, `data/index.json` and
`details/<key>.json`, with the same 14 card fields. Next to them it writes:

- `compare-report.json`: kept, lost and new, by language, kind and Pokémon, and which rule kept each id.
- `lost-printings.csv`: every printing of today's catalog that the new list doesn't have.
- `product-id-differences.csv`: kept printings whose TCGplayer product changed.
- `build-report.json`: fetch counts, how each set was matched, unplaced sets, the newest releases, and the guards.
- `binder-check.json`: what saved binder cards would do.
- `pairing.json.gz`: every new printing with the rule that gave its id.
- `catalog-ids.json`: the crosswalk this build would save.
- `THIRD_PARTY_NOTICES.txt`: the TCGdex licence and the TCGCSV credit.

## Results

Today's catalog has 81,659 printings of 1,025 Pokémon. The new list has
64,786 printings of the same 1,025 Pokémon: 35,884 English and 28,902
Japanese. 62,130 of them (95.9%) have a TCGplayer product, against 95.5% today.

| | Today | Kept (same id) | Lost | New |
|---|---:|---:|---:|---:|
| English | 35,747 | 33,504 (93.7%) | 2,243 | 2,380 |
| Japanese | 29,310 | 25,476 (86.9%) | 3,834 | 3,426 |
| Chinese | 16,602 | 0 | 16,602 | 0 |

(Second run, with the pictures and the live API. The first run had 64,705
printings. The difference comes mostly from TCGdex cards with no Dex
number, whose Pokémon now comes from the name: 114 English, all of ME06
Delta Reign's, and 387 Japanese.)

- **Print codes.** 1,933 of the lost printings (1,293 English, 640 Japanese)
  are PokéCottage's print-code versions of EX-era and ADV-era cards (labels like
  "3AP-WH8-431"). Neither TCGdex nor TCGplayer lists them. Without them, 97.2%
  of English and 88.9% of Japanese printings are kept.
- **Saved binder cards.** Today's 81,659 printings were each saved as a binder
  copy and run through the site's own `reconcile()`:
  - Every kept printing finds its card by id: 33,504 English and 25,476 Japanese.
  - 52 copies would move to another card by a fallback rule.
  - The rest are marked "not in the catalog" and kept. None is removed.
- **New releases arrive on their own.** ME06 Delta Reign has 204
  printings, all with TCGdex's names, numbers and pictures: the zip had its
  141 cards but no Dex numbers, so the Pokémon now comes from the card name.
  McDonald's Promos 2026 (15) and November's Japanese special deck set come
  in from TCGplayer alone. TCGdex's live API had no newer English set on
  2026-11-17; the 8 sets it has and the zip lacks (or has fewer cards of) are
  older extras such as "Jumbo cards" and "Mega Evolution Energy", listed in
  the report and not added. Of the TCGdex sets, 182 are matched by their own TCGplayer
  group id, 116 by product ids, 58 by Japanese set code, 18 by release date
  and 1 by name.
- **Product ids.** 30,999 English and 24,098 Japanese kept printings have
  the same product as today. Most of the 1,497 that differ point at a more
  exact product: TCGplayer's separate "(Cosmos Holo)", "(Mirror Holofoil)"
  and Shadowless 1st Edition products.

### Pictures

The rule decided on 2026-11-17 (`CARD-LIST-OPTIONS.md` §6.4): English takes
TCGdex's picture first, then TCGplayer's; Japanese takes TCGplayer's first,
then TCGdex's.

| | TCGdex | TCGplayer | None |
|---|---:|---:|---:|
| English | 31,593 | 4,291 | 0 |
| Japanese | 1,339 | 27,563 | 0 |

- 3,151 of the English TCGplayer pictures are on printings that are a
  TCGplayer product of their own (stamps, Poké Ball patterns, jumbos), whose
  picture shows them. The other 1,140 are cards TCGdex doesn't have.
- English printings use 22,109 different pictures (29,563 today); Japanese
  24,077 (22,233 today).
- **A sample of 88 TCGdex addresses** (headers only, one at a time):
  - English: 3 of 64 missing, all on printings with a TCGplayer product.
  - Japanese: 21 of 24 missing. The 1,339 Japanese printings with a TCGdex
    picture come from 20 old sets TCGplayer doesn't sell (E1, VS1, PCG2–9,
    SM1p, SM2p, neo2–4…), and TCGdex has few pictures for those. Most would
    show a card back.
- `build-report.json` has `pictures` (these counts), `tcgdexLive` (sets added
  and older ones listed) and `dexFromName`.

### What is still missing

- **Chinese.** Neither source has Chinese cards. `--carry-chinese` kept
  today's 16,602 printings, which are PokéCottage data. Since the switch
  (2026-11-17) the option is gone and Chinese goes (docs/OWN-CATALOG-SWITCH.md).
- **Japanese Unlimited prints of 2007–2016 sets.** About 1,100 printings are
  lost (729 Standard, 338 Holo): PokéCottage lists both 1st Edition and
  Unlimited, while TCGplayer only sells "1st Edition" for these products and
  TCGdex has no Japanese cards for these sets.
- **PokéCottage-only versions.**
  - English: pre-release, staff, regional and league stamps with no
    TCGplayer product (296), deck and product exclusives (226), special
    foils (114), jumbo cards (96), error cards (60).
  - Japanese: deck exclusives (485), 1st Edition variants (620),
    reverse-holo patterns (145).
  - These can come back one by one through `search/catalog-overrides.json`,
    from our own checking.
- **Japanese sets TCGdex has but TCGplayer doesn't match:** 11
  (PCG2, PCG5, PCG9, SM1p, SM2p, SVLN, SVLS, VS1, E1, neo2, neo3).
- **TCGplayer groups with no TCGdex set:** 334, mostly Japanese, with 14,337
  card products. Their cards are in the list from TCGplayer alone, with
  TCGplayer's names and numbers.
- **Guards.** Two of the four guards fail against today's catalog:
  - The overall shrink fails because of Chinese.
  - 55 Pokémon lose more than 20%, almost all because of the EX-era print codes.

  Once the site switches, the previous catalog is our own, and the guards
  stop a bad weekly build.

## Before the switch

**Done on 2026-11-17, not live yet** (docs/OWN-CATALOG-SWITCH.md): pictures (1),
prices (3), the crosswalk saved in the switching build (4), and `catalog.yml`
rewritten for the new builder (5; waiting for your OK to push). The moves in
(2) are listed there and still need a look.

1. **Pictures.**
   - `collection-core.js` keeps saved pictures only from PokéCottage (`IMAGE_HOST`).
   - `image-fallback.js` only knows PokéCottage addresses. It needs to swap a
     TCGdex picture that fails for the printing's TCGplayer picture
     (`productId`), then the card back.
   - Both need TCGplayer's CDN and `assets.tcgdex.net`.
   - The TCGdex addresses of zip cards are built from the series, set and
     number. Only the live API says which cards have a picture. For the
     Japanese ones, a one-time look at those 20 sets on the API (20
     requests, saved) would leave out the missing ones.
2. **Find its printing.** In 52 cases, findCard's product or set fallback moves
   a lost copy onto a card that shares its label (for example, a lost Silver
   Deck Kit 1st Edition moves onto the Unlimited one). Worth a look before
   the switch.
3. **Prices.** The PokéCottage price helper and its credits stay until then.
4. **The crosswalk.** Save `search/catalog-ids.json` with `--save-ids` in the
   build that switches, not before. Pairings still improve until then, and
   saved entries would freeze them.
5. **A dry-run step in `catalog.yml`** needs your OK first; it isn't added.

## Files

- `search/catalog_sources.py`: downloads, caches and parsing.
- `search/catalog_model.py`: labels, stamps and product names.
- `search/build_catalog.py`: the builder, ids, comparison and guards.
- `search/check_catalog_binder.py`: the binder check.
- `search/catalog-overrides.json`: hand fixes, empty for now.
- `tests/test_build_catalog.py`: 48 tests.
