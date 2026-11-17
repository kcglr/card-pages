# Our own card catalog, without PokéCottage: options and plan

Status (2026-11-17): research and a plan. Nothing here is built. Section 1
has the answer, and section 8 has the open decisions.

Today every printing on the site comes from PokéCottage's master-set files:
the list itself, the variant names, the pictures, and most of the TCGplayer
product ids. Their terms allow personal, non-commercial use only. This plan
builds the same `data/<key>.json` files from open sources instead, so the
site no longer needs anything from PokéCottage.

All numbers below were measured on 2026-11-17 against:

- **ours:** the live catalog, `cache/pages-repo/data/` (1,025 Pokémon, 81,659
  printings);
- **TCGdex:** the `tcgdex/cards-database` GitHub zip from 2026-11-16 (the one
  the catalog job already downloads for Cardmarket links), plus a few live
  calls to `api.tcgdex.net`;
- **TCGplayer via TCGCSV:** every group's products in categories 3 (Pokémon)
  and 85 (Pokémon Japan), downloaded once on 2026-11-17, plus the weekly price
  file from 2026-11-16 for subtypes.

"Printing" means one row on the site: a card in one finish or variant, like
"Hidden Fates 18/68, Reverse Holo".

---

## 1. The answer

- **English: TCGdex for the list, TCGplayer for the gaps and the product
  ids.** Together they reproduce about 90% of today's English printings
  (32,094 of 35,747).
- **Japanese: TCGplayer first, TCGdex second.** For our three test Pokémon,
  TCGdex has only a third of the Japanese cards we show. TCGplayer's Japanese
  category has 28,023 card products and carries most of the rest. Together
  they reproduce about 77% of today's Japanese printings (22,634 of 29,310).
- **Chinese: no source.** We found nothing free and open for Simplified
  Chinese card lists. TCGplayer has no Chinese category, and TCGdex's
  Simplified Chinese sets are empty shells. **The 16,602 Chinese printings
  (20% of the site) go away** unless a source turns up (section 8).
- **Pictures: TCGplayer's (717×1000) for English and Japanese, TCGdex's
  (600×825) where TCGplayer has none.** Linked, not copied.
- **What we'd lose:** about 26,900 of 81,659 printings (33%):
  - all 16,602 Chinese printings;
  - about 10,300 English and Japanese printings that no open source lists or
    tells apart. Most are 1st Editions and print runs (about 3,600, nearly
    all Japanese), stamps and event promos (1,400), odd labels (1,400) and
    deck printings (1,000);
  - and pictures: English and Japanese printings would use about 41,800
    different pictures, one per TCGplayer product, instead of 51,796 today.
- **Effort: about 11–15 working days**, ending with a weekly job that
  replaces `search/build_index.py` (section 7).

## 2. What we have today (the baseline)

| Language | Printings | With a TCGplayer product id | Different pictures | Printings with a picture of their own |
|---|---|---|---|---|
| English | 35,747 | 34,457 (96%) | 29,563 | 24,652 |
| Japanese | 29,310 | 27,700 (95%) | 22,233 | 16,215 |
| Chinese (Simplified) | 16,602 | 0 | 16,541 | 16,480 |
| **All** | **81,659** | **62,157** | **68,328** | **57,347** |

"A picture of their own" means no other printing uses the same image file.
PokéCottage often reuses a picture: Jungle Vaporeon 12/64's unlimited Holo
shows the 1st Edition picture, for example.

Today's printings by variant kind (my grouping of their 2,576 different
variant labels):

| Kind | English | Japanese | Chinese | All |
|---|---|---|---|---|
| Normal or holo | 16,942 | 16,917 | 8,277 | 42,136 |
| Reverse holo | 10,260 | 1,053 | 2,355 | 13,668 |
| 1st Edition and print runs (Shadowless, Unlimited, 1999–2000) | 1,015 | 5,625 | 0 | 6,640 |
| Reverse holo patterns (Poké Ball, Master Ball, other balls, Team Rocket) | 568 | 1,004 | 4,024 | 5,596 |
| Deck and product exclusives (Start Deck 100, starter decks, Gym decks) | 599 | 2,891 | 1,561 | 5,051 |
| Stamps and event promos (expansion, prerelease, staff, League, championships) | 3,207 | 535 | 189 | 3,931 |
| Special foils (Cosmos, Cracked Ice, Starlight, Sheen, Tinsel, Glossy) | 1,242 | 270 | 108 | 1,620 |
| Jumbo | 451 | 63 | 1 | 515 |
| Error cards (No Symbol, No Rarity, misprints) | 70 | 70 | 0 | 140 |
| Other labels (mostly deck names and shop promos) | 1,393 | 882 | 87 | 2,362 |

## 3. The sources

### TCGdex

- **What it is:** an open card database, MIT-licensed, kept on GitHub by
  volunteers. The API at `api.tcgdex.net` is free and needs no key. The whole
  database is one zip (45 MB) from GitHub, so a weekly build needs **one
  request**, and the catalog job downloads that zip already.
- **Size:**

  | Language | Sets | Cards | Printings (variants expanded) |
  |---|---|---|---|
  | English | 215 | 23,776 | 37,941 |
  | Japanese | 130 | 13,490 | 16,428 |
  | Traditional Chinese (Taiwan) | 84 | 7,587 | 8,573 |
  | Simplified Chinese | 57 mainland sets, all empty | 877, from 8 other Asian sets that carry Simplified names | 1,125 |

  - Every one of the 1,025 Pokémon has English cards; 1,021 have Japanese
    cards. Each card carries National Dex numbers (`dexId`), so a card finds
    its Pokémon without guessing from the name.
  - The 57 Simplified Chinese sets are names and card counts only. The set
    "璀璨诡幻" (CSV8C), for example, says 207 cards and lists none.
- **Variants:** a detailed model, but only on part of the cards.
  - Each variant has a finish (`normal`, `holo`, `reverse`), and optionally a
    `subtype` (shadowless, unlimited, 1999–2000 copyright, errors), `stamp`
    (1st Edition, set logo, prerelease, staff, Play! Pokémon, championships,
    winner, about 150 kinds), `foil` (Poké Ball, Master Ball, Cosmos, Cracked
    Ice and 20 more), `size` (jumbo), and its own TCGplayer and Cardmarket ids.
  - 16,315 English and 13,134 Japanese cards have this list. **About 7,200
    English cards have no variant data at all**, and the API then says
    "normal only".
    Hidden Fates Vaporeon 18/68 is one: TCGdex says normal, but it is a holo
    with a reverse holo (TCGplayer prices both, and we list both).
  - In English, 33,438 of the 37,941 printings carry a TCGplayer product id.
    In Japanese only 7,796 of 16,428 do, and Japanese sets have no TCGplayer
    group id at all.
- **Pictures:** one per card, not per variant. `high.webp` is 600×825 (about
  110 KB). Many Japanese cards have none: in our three test Pokémon, 125 of
  161 Japanese cards had no picture, against 63 of 416 English cards.
- **Prices:** the API also returns TCGplayer and Cardmarket prices per
  variant. We don't need them; TCGCSV already gives us TCGplayer's.

### TCGplayer, through TCGCSV

- **What it is:** a free daily copy of TCGplayer's catalog and prices. The
  FAQ says permission is "implicit" and attribution is optional, though a
  thank-you link is welcome.
- **Rules from its usage guidelines** (tcgcsv.com/docs):
  - sync at most once a day, after checking `last-updated.txt`;
  - send a custom User-Agent; sleep about 100 ms between requests;
  - stay well under 10,000 requests a day. A full Pokémon sync is about 690
    requests: 2 group lists plus 221 English and 462 Japanese product lists;
  - don't call it from the browser (its CORS policy blocks that anyway).
  - It serves gzip, `Last-Modified` and `ETag`. All 683 product lists came to
    7.4 MB compressed.
- **Size:**

  | Category | Card products (with a card number) | Printings (product × priced subtype) |
  |---|---|---|
  | 3, Pokémon (English) | 28,280 | 42,236 |
  | 85, Pokémon Japan | 28,023 | 29,052 |
  | **Both** | **56,303** (of 63,923 products; the rest are mostly sealed, plus a few cards with no number, like Japanese Moonlit Pursuit Vaporeon) | **71,288** |

  - Every card product lists a picture URL.
  - Printings count only the subtypes that had a price that week (a product
    with no price counts once), so they are a floor. 472 English and 8,343
    Japanese card products had no price that week.
  - Every TCGplayer product id in our catalog is there, but one: 34,456 of
    34,457 English and all 27,700 Japanese.
  - There is no Chinese category among TCGplayer's 94.
- **Variants:** a product plus a subtype.
  - Subtypes are only these seven: Normal, Holofoil, Reverse Holofoil,
    1st Edition, 1st Edition Holofoil, Unlimited, Unlimited Holofoil.
  - Everything else is its own product, named with a suffix:
    "Vaporeon (Poke Ball Pattern)", "(Master Ball Pattern)", "(Cosmos Holo)",
    "(Prerelease)", "(Staff)", jumbo cards, Prize Pack stamps. Japanese
    reverse holos are separate "(Mirror Holofoil)" products.
  - Each product has the set (group), card number and rarity, but no Dex
    number. The Pokémon comes from the name.
- **Pictures:** one per product, from `tcgplayer-cdn.tcgplayer.com`: 717×1000,
  also 400 and 200 wide (sizes from the site plan's check, §4). A variant that is its own product (patterns, stamps,
  jumbo, Japanese mirror holos) has its own picture. A reverse holo that is
  only a subtype shows the normal card.

### Others looked at

- **Pokémon TCG API (pokemontcg.io):** English only, one picture per card
  (734×1024), no variant detail beyond TCGplayer price keys. TCGdex covers
  the same ground with Japanese added.
- **Simplified Chinese:** one web search found no official or open card
  database, only fan wikis. This needs its own look (section 8).

## 4. Three Pokémon compared

Cards are distinct set + number; printings are rows.

| Pokémon | Language | Ours: cards / printings | TCGdex: cards / printings | TCGplayer: cards / printings |
|---|---|---|---|---|
| Vaporeon (134) | English | 38 / 79 | 44 / 74 | 49 / 76 |
| | Japanese | 41 / 62 | 16 / 25 | 37 / 49 |
| | Chinese | 32 / 39 | 1 / 3 | none |
| Pikachu (25) | English | 256 / 395 | 248 / 345 | 312 / 392 |
| | Japanese | 391 / 449 | 118 / 127 | 333 / 348 |
| | Chinese | 128 / 147 | 1 / 1 | none |
| Charizard (6) | English | 118 / 188 | 125 / 161 | 159 / 182 |
| | Japanese | 122 / 147 | 50 / 58 | 113 / 115 |
| | Chinese | 60 / 65 | 1 / 1 | none |

- **TCGdex** finds a Pokémon's cards by Dex number. **TCGplayer** has no Dex
  number, so I counted card products whose main name (before " - " or a
  bracket) has the Pokémon's English name. That leaves out stamped trainers
  like "Potion (Pikachu Stamped)" and keeps cards like "Pikachu & Zekrom GX".
- TCGplayer has more English cards than we do (Pikachu 312 against 256).
  Of the 75 Pikachu products none of ours links to, most are promos in
  "Miscellaneous Cards & Products" (23), "XY Promos" (11) and "Pikachu World
  Collection Promos" (10), plus trainer-kit and Prize Pack cards. Some
  are printings we have under another product id. Its printings are a floor
  (priced subtypes only).
- Of our 945 product ids for these three, 911 are in TCGplayer's lists above;
  the other 34 exist under another name.
- TCGdex's live API agrees in English (44, 246 and 126 cards by name) and
  has even fewer Japanese cards (11, 100 and 50) than its zip.
- TCGdex also has Traditional Chinese cards we don't show (6, 27 and 15).

By variant kind, ours against TCGdex (English / Japanese):

| Kind | Vaporeon | Pikachu | Charizard |
|---|---|---|---|
| Normal or holo | 35 vs 43 / 33 vs 12 | 183 vs 192 / 252 vs 115 | 107 vs 118 / 87 vs 45 |
| Reverse holo | 15 vs 12 / 4 vs 2 | 41 vs 25 / 6 vs 2 | 15 vs 12 / 1 vs 0 |
| 1st Edition, print runs | 4 vs 4 / 13 vs 8 | 11 vs 13 / 32 vs 7 | 8 vs 8 / 27 vs 12 |
| Reverse patterns | 2 vs 2 / 4 vs 3 | 1 vs 5 / 3 vs 2 | 0 vs 1 / 0 vs 0 |
| Stamps, event promos | 13 vs 8 / 2 vs 0 | 57 vs 89 / 72 vs 0 | 22 vs 10 / 5 vs 0 |
| Special foils | 7 vs 3 / 1 vs 0 | 50 vs 11 / 19 vs 0 | 12 vs 5 / 1 vs 0 |
| Deck exclusives | 0 vs 0 / 5 vs 0 | 19 vs 0 / 26 vs 0 | 4 vs 0 / 19 vs 0 |
| Jumbo | 2 vs 1 / 0 vs 0 | 14 vs 9 / 13 vs 0 | 18 vs 6 / 2 vs 0 |
| Errors | 1 vs 1 / 0 vs 0 | 2 vs 1 / 1 vs 1 | 1 vs 1 / 1 vs 1 |

"Other labels" are left out, so the columns don't add up to the totals.
TCGdex has more English stamps for Pikachu (89 against 57), mostly 36
"30th anniversary" and 8 "Pikachu tail" stamps.

## 5. What only PokéCottage has

Measured over the whole catalog: a printing counts as "reproducible" when
TCGplayer has its product and enough subtypes to tell it from its siblings,
or TCGdex lists that variant. The rest can't be told apart by any open
source. Subtypes count only where TCGplayer had a price that week, so the
"kept" numbers lean low.

| Kind | English today | English kept | Japanese today | Japanese kept |
|---|---|---|---|---|
| Normal or holo | 16,942 | 16,727 | 16,917 | 15,914 |
| Reverse holo | 10,260 | 9,985 | 1,053 | 697 |
| 1st Edition and print runs | 1,015 | 869 | 5,625 | 2,155 |
| Reverse holo patterns | 568 | 562 | 1,004 | 998 |
| Special foils | 1,242 | 633 | 270 | 208 |
| Deck and product exclusives | 599 | 447 | 2,891 | 2,038 |
| Stamps and event promos | 3,207 | 2,038 | 535 | 301 |
| Jumbo | 451 | 300 | 63 | 3 |
| Error cards | 70 | 9 | 70 | 1 |
| Other labels | 1,393 | 524 | 882 | 319 |
| **All** | **35,747** | **32,094 (90%)** | **29,310** | **22,634 (77%)** |

Of the printings not kept, 1,290 English and 1,610 Japanese have no
TCGplayer product id today, so this check can't place them. Some of them
will come back from TCGdex's list.

This assumes our matcher finds the same product PokéCottage's data names.
Phase 3 measures how close it gets.

Only PokéCottage tells these apart, kind by kind:

- **Japanese 1st Editions:** the biggest loss. 3,048 of 5,038 "1st Edition"
  and 321 of 333 "1st Edition (Reverse Holo)" printings share one TCGplayer
  product with the unlimited card, and TCGdex has Japanese 1st Editions for
  only part of the old sets.
- **Base Set print runs:** "3rd Print (Unlimited)" (67 of 68) and "4th Print
  (1999-2000)" (53 of 68) share a product with another print. TCGdex's
  shadowless and 1999–2000 subtypes (204 and 150 variants) may bring some
  back once matched by set and number.
- **Special foils:** 316 of 919 English "Cosmos Holo" and 105 of 144 "Cracked
  Ice Holo" printings share a product with the plain card.
- **League and event stamps:** 49 of 71 "Pokémon League" printings share a
  product. 395 of 417 "Play! Pokémon" printings have no product id today.
  TCGdex has 189 Play! Pokémon stamps, and TCGplayer has a Prize Pack group,
  so many of these should come back.
- **Error cards:** nearly all lost (9 of 70 English kept, 1 of 70 Japanese).
  "No Rarity Symbol" (69 Japanese) has no product of its own anywhere.
- **Japanese jumbos and shop promos:** 60 of 63 Japanese jumbos and all 97
  "Meiji" promos have no product id today.
- **Odd labels:** about 1,400 printings with one-off labels (deck names, shop
  and event promos) share a product with the plain card.
- **Collector notes:** `details/` shows PokéCottage's "found in" product and
  collector note. Illustrator, series and release dates can come from TCGdex
  and TCGplayer; the notes and "found in" go away.

Most variant kinds survive, though:

- English and Japanese reverse holo patterns (Poké Ball, Master Ball):
  1,560 of 1,572 kept. TCGplayer makes each pattern its own product, and
  TCGdex lists them as foils.
- English reverse holos (9,985 of 10,260), English expansion stamps (965 of
  1,065) and English 1st Editions (686 of 687).
- Japanese deck printings ("Start Deck 100 Battle Collection" 642 of 691,
  "Pokémon TCG Gym" 269 of 287). TCGplayer files such decks as sets of
  their own, like "SI: Start Deck 100" and "MC: Start Deck 100 Battle
  Collection".

## 6. How our own catalog would work

### 6.1 Sources per language

| Language | Card list | Variants | TCGplayer product | Picture |
|---|---|---|---|---|
| English | TCGdex (all 215 sets), plus TCGplayer products TCGdex lacks | TCGdex variants, then TCGplayer subtypes and suffixed products | TCGdex's ids, else matched by set + number + name | TCGdex, else TCGplayer (§6.4) |
| Japanese | TCGplayer category 85, plus TCGdex cards TCGplayer lacks | TCGplayer subtypes and products, then TCGdex variants | TCGplayer itself | TCGplayer, else TCGdex, else a card back |
| Chinese | none found | | | |

Japanese names: TCGplayer's Japanese products are named in English
("Vaporeon (Master Ball Pattern)"), like ours today. TCGdex has the Japanese
names (シャワーズ) if we ever want them.

### 6.2 The variant model

One record per printing, built from facts, with today's label made from
those facts:

| Field | Values | Today's label it makes |
|---|---|---|
| `finish` | normal, holo, reverse | "Standard", "Holo", "Reverse Holo" |
| `pattern` | pokeball, masterball, duskball, loveball, friendball, quickball, team-rocket, energy; cosmos, cracked-ice, starlight, sheen, tinsel, mirror | "Poké Ball Holo", "Master Ball Holo", "Cosmos Holo" |
| `edition` | 1st, unlimited, shadowless, 1999-2000 | "1st Edition", "2nd Print (Shadowless)", "1st Edition (Reverse Holo)" |
| `stamps` | TCGdex's stamp names: set-logo, pre-release, staff, pokemon-center, player-rewards-program, league, championships | "Expansion Stamp", "Expansion Stamp (Staff)", "Play! Pokémon" |
| `size` | standard, jumbo | "Jumbo" |
| `error` | TCGdex's subtypes: missing-expansion-symbol, no-rarity, no-holo-error | "No Symbol", "No Rarity Symbol" |
| `promo` | the promo set or product, from the set itself | (set name) |

- **Deck and product exclusives aren't variants here.** They are cards in
  their own set ("SI: Start Deck 100" is a TCGplayer group), so they come
  with the list.
- **Keep today's labels and fields.** The binder finds a saved card by id,
  then by language + set + number + variant label, then by product +
  variant (`findCard()` in `search/collection-core.js`). Same labels mean
  saved cards keep matching.
- **Keep today's ids.** Ids look like `134-base2-12-firstEdition`. A one-time
  crosswalk (`search/catalog-ids.json`) gives each new printing the old id it
  replaces, matched by product id + variant, else set + number + variant.
  New printings get new ids in the same format. A saved card whose printing
  is gone shows as unmatched, is never deleted, and "Find its printing" can
  repoint it.
- **Hand fixes in our own file.** `search/catalog-overrides.json` adds or
  corrects printings neither source has, from our own checking. Every
  override records why.

### 6.3 Matching a printing to a TCGplayer product and subtype

1. **TCGdex's own ids:** 32,442 TCGdex variants name their TCGplayer
   product; others name it at card level.
2. **Set to group:** 182 of TCGdex's 215 English sets name their TCGplayer
   group. The other 33 English sets and all 130 Japanese sets need a
   hand-made map (about 165 lines, made once, checked by script).
3. **Within the group:** card number (`extendedData.Number`) and the name
   folded to plain letters, then the name suffix for patterns, stamps and
   jumbo products.
4. **Subtype from the facts:**

   | Printing | TCGplayer subtype |
   |---|---|
   | normal, non-holo | Normal (Unlimited or 1st Edition on WotC-era sets) |
   | holo | Holofoil (Unlimited Holofoil or 1st Edition Holofoil on WotC-era sets) |
   | reverse | Reverse Holofoil (English); Japanese mirror holos are their own Holofoil product |
   | pattern, stamp, jumbo | that product's only subtype |

5. **Check before switching:** today's 62,157 product ids are the answer key
   for testing the matcher. We measure how often the new build picks the same
   product, and read the differences. They are only a test, not an input.

`search/price-pick.js` already picks a price by subtype from the variant
label; with the same labels it needs no change.

### 6.4 Pictures

**Decided on 2026-11-17: copy pullfolio.app's approach.** The pictures
switch together with the list, not before.

| Language | First | Then | Card page / lists |
|---|---|---|---|
| English | TCGdex, by card | TCGplayer, by product | `high.webp` (600×825) / `low.webp`; `_in_1000x1000.jpg` / `_in_400x400.jpg` |
| Japanese | TCGplayer, by product | TCGdex, by card | `_in_1000x1000.jpg` / `_in_400x400.jpg`; `high.webp` / `low.webp` |
| Chinese | PokéCottage, while Chinese stays there | | |

- **Addresses.** TCGdex: `https://assets.tcgdex.net/<lang>/<series>/<set>/<number>/high.webp`.
  TCGplayer: `https://tcgplayer-cdn.tcgplayer.com/product/<productId>_in_1000x1000.jpg`.
- **Quality.** PokéCottage's are 733×1024, TCGplayer's 660×920 and TCGdex's
  600×825. TCGdex's are clean scans of the card itself, so they come first for
  English. TCGplayer has the Japanese products, so it comes first there.
- **Accepted cost.** Reverse holos, stamps and print runs that share their
  card's picture show the plain card, with their label and the foil effect
  `card-tilt.css` already draws.
- **One exception (the builder's, not in pullfolio.app's rule).** An English
  printing that is a TCGplayer product of its own, not the card's main product,
  keeps TCGplayer's picture, because that one shows it: Prize Pack and other
  stamps, Poké Ball and Master Ball patterns, jumbo cards. In the dry run that
  is 3,151 of the 4,291 English printings with a TCGplayer picture; the other
  1,140 are cards TCGdex doesn't have.
- **New sets from TCGdex's live API.** The GitHub zip can trail the API by
  days when a set comes out. Each week the builder asks
  `api.tcgdex.net/v2/en/sets` once (with its ETag), then asks once for each
  set the zip lacks or has fewer cards of, and saves the answer. It asks
  again only when the set's card count changes. Sets released in the last
  180 days join the build, with TCGdex's names, numbers and pictures; older
  odd extras (TCGdex's "Jumbo cards", "Sample") are only listed in the report.
  Every request sends our User-Agent. The API gives no Dex numbers, rarity
  or variants, so the Pokémon comes from the card name and the printings from
  TCGplayer's subtypes.
- **Dry run of 2026-11-17** (`docs/OWN-CATALOG-DRY-RUN.md`):
  - English: 31,593 printings take TCGdex's picture and 4,291 TCGplayer's.
  - Japanese: 27,563 take TCGplayer's and 1,339 TCGdex's (no TCGplayer product).
  - English printings use 22,109 different pictures (29,563 today) and
    Japanese 24,077 (22,233 today).
- **Missing pictures.** A sample of 88 TCGdex addresses found 3 of 64
  English ones missing (all on printings with a TCGplayer product), but 21 of
  24 Japanese ones. TCGdex has few Japanese pictures for the old sets
  TCGplayer doesn't sell, so most of those 1,339 Japanese printings would show
  a card back.
- **Before the switch:**
  - `search/image-fallback.js` must swap a TCGdex picture that fails for the
    printing's TCGplayer picture, then the card back;
  - `search/collection-core.js` must keep saved pictures from both hosts, not
    only PokéCottage's (`IMAGE_HOST`).
- **Link, don't copy**, as the site plan says (§4).

### 6.5 What we'd lose, in numbers

| | Printings today | After the switch (estimate) | Lost |
|---|---|---|---|
| English | 35,747 | 32,094 | 3,653 (10%) |
| Japanese | 29,310 | 22,634 | 6,676 (23%) |
| Chinese | 16,602 | 0 | 16,602 (100%) |
| **All** | **81,659** | **54,728** | **26,931 (33%)** |

- "After" counts today's printings that the new sources reproduce. It leaves
  out what TCGplayer and TCGdex have that we don't, which would come in as
  new. TCGplayer has 8,035 English and 8,062 Japanese card products that no
  printing of ours links to; many are trainers and energy, which the site
  doesn't show.
- The printings without a TCGplayer id today (1,290 English, 1,610 Japanese:
  mostly stamps, jumbos and deck cards) are counted as lost unless TCGdex
  lists them. Some will come back through TCGdex's list; the estimate doesn't
  try to match them.
- Also lost: PokéCottage's collector notes and "found in" lines, and the
  "Card list: PokéCottage" link (that one on purpose).

## 7. Build plan

Effort is for one developer working with Claude sessions. Each phase ends
with something we can check.

| Phase | What | Effort | Done when |
|---|---|---|---|
| 0 | Decisions: Chinese, ids, overrides (section 8) | half a day | answers written into this file |
| 1 | Fetchers and caches: TCGdex zip; TCGCSV groups and products with `If-Modified-Since`; saved under `cache/` | 1 day | a second run downloads only what changed |
| 2 | TCGdex to printings: expand variants, make labels, sort cards to Pokémon by `dexId` | 2 days | Vaporeon's English file builds and reads right |
| 3 | TCGplayer matching and subtypes; the accuracy report against today's product ids | 3 days | a match rate we accept, every difference listed |
| 4 | TCGplayer-only printings: Japanese cards, stamped and jumbo products; Pokémon from product names | 2–3 days | Japanese counts close to section 6.5 |
| 5 | Id crosswalk and binder continuity; a test that old saved cards still match | 1–2 days | the reconcile test passes on a real binder export |
| 6 | Pictures and details: image fields, illustrator and series from TCGdex; drop the PokéCottage credit and add TCGdex and TCGCSV credits | 1–2 days | pages render with no PokéCottage request |
| 7 | The weekly job (below), workflow change, guards, tests; one dry run beside the live build | 1–2 days | a dry run of the workflow succeeds |
| | **Total** | **11–15 days** | |

### The weekly job: `search/build_catalog.py`

Replaces `search/build_index.py` (and the PokéCottage part of
`search/build_details.py`) in `.github/workflows/catalog.yml`, writing the
same files: `data/<key>.json`, `data/index.json`, `details/<key>.json`.

1. Read `https://tcgcsv.com/last-updated.txt` first, as TCGCSV asks, and
   skip its downloads if it hasn't changed since the last build.
2. Download the TCGdex zip from GitHub (1 request, about 45 MB). The
   Cardmarket step already does this; share the file.
3. Download TCGCSV's group lists for categories 3 and 85 (2 requests). Then
   download products only for groups whose `modifiedOn` changed, with
   `If-Modified-Since`. The first run is about 690 requests and 7.4 MB;
   later weeks fetch only the groups that changed.
4. Build printings (section 6), apply `search/catalog-overrides.json`, and
   give each its id from `search/catalog-ids.json` (adding new ids there).
5. Write the files in today's format, so the site, the price builders and
   the link builders don't change.
6. Guards, before publishing:
   - the existing "refuse a catalog that shrank by more than 5%" check. The
     first run after dropping Chinese shrinks by about 20%, so it needs a
     one-time `--allow-shrink` input;
   - no single Pokémon may lose more than 20% of its printings;
   - the TCGplayer match rate may not drop by more than 2 points.
7. Write a short report: printings added and removed per Pokémon, unmatched
   products, and new Japanese sets without a group map.

Requests per week: about 3 plus the changed groups, all with the
User-Agent `Pullfolio-catalog/1.0 (+https://kcglr.github.io/card-pages)`
and 100–350 ms between requests.

## 8. Decisions for you

**Switched on this PC later on 2026-11-17, not live yet.** You asked to switch
now and remove everything from PokéCottage, because a paid service may come
later. That replaces "keep using PokéCottage" below and answers question 1:
Chinese goes, since TCGdex's Chinese isn't usable (docs/OWN-CATALOG-SWITCH.md).
The credit (question 4) is in: "Card data: TCGdex and TCGCSV".

**Decided on 2026-11-17:**

- **Build our own list.** A list we own and build can't be taken away if
  using PokéCottage ever becomes a problem.
- **Keep using PokéCottage until the missing cards are sorted.** The new
  build runs beside the live one: dry runs and a comparison report, no
  switch yet. The site switches only once the new list covers enough of
  today's printings. Chinese stays on PokéCottage until then.
- **Every new release must arrive on its own.** The weekly job picks up new
  sets from TCGdex's zip and TCGCSV's group lists without hand work:
  - new English sets mostly name their TCGplayer group already;
  - a new Japanese set is matched to its group by name and release date;
  - any set it can't place is listed in the weekly report, so it gets a
    one-line fix in the group map.

  Phase 7 is done only when a set released after the switch shows up with no
  hand work, or appears in that report.
- **Ids (question 2): keep today's ids through the crosswalk.**
  `search/catalog-ids.json` gives each new printing the old id it replaces;
  new printings get new ids in the same format.
- **Overrides (question 3): yes, hand fixes from our own checking**, in
  `search/catalog-overrides.json`, each with a reason.
- **Pictures: copy pullfolio.app** (§6.4). English uses TCGdex's picture
  first, then TCGplayer's. Japanese uses TCGplayer's first, then TCGdex's.
  Chinese keeps PokéCottage's while Chinese stays there. New sets come from
  TCGdex's live API, one request per new set, because the zip trails it.
  Printings that share their card's picture show the plain card with their
  label and the foil effect. The pictures switch with the list, not before.
- **Still open:** question 1 waits until the switch. Question 4 comes with
  the switch; with this picture rule the credit would read "Card data and
  English pictures from TCGdex. Prices and Japanese pictures from TCGplayer
  via TCGCSV."

1. **Chinese:** drop the 16,602 Chinese printings, or keep the Chinese tab
   hidden until a source is found? Finding one means looking at official
   Chinese sites and their terms; we haven't done that.
2. **Ids:** keep today's ids through the crosswalk (my suggestion), or start
   new ids and let the binder re-match by set, number and variant?
3. **Overrides:** are we willing to add printings by hand from our own
   checking (errors, stamps, deck cards)? It's slow, but it is how we would
   get back some of what only PokéCottage has.
4. **Credits:** "Card data from TCGdex. Prices and pictures from TCGplayer
   via TCGCSV." TCGdex's MIT licence asks us to keep its notice; the
   Cardmarket step already saves it to `THIRD_PARTY_NOTICES.txt`.

## How this was measured

- Scripts and downloads are in the research session's temp folder, not in
  the repo. Downloads went into their own folders and were read with
  `python -I`.
- Requests, one at a time:
  - TCGdex API 29: 21 name searches (12, and 9 sent again after a
    text-encoding mistake on my side), 3 cards, 2 set lists and 1 set, plus
    2 retries after 503 answers;
  - TCGdex pictures 2 (headers only);
  - TCGCSV 690: FAQ, docs, `last-updated.txt`, categories, 2 group lists, 1
    test and 683 product lists, gzip, about 0.35 s apart;
  - PokéCottage 2, with the new catalog User-Agent (task A's check).
- All research requests sent
  `Pullfolio-research/1.0 (+https://kcglr.github.io/card-pages)`.
- Variant kinds come from a keyword grouping of the labels. A few labels
  land in the wrong kind; the totals per language are exact.
