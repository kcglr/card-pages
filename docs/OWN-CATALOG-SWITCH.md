# Switching to our own card list: the differences (2026-11-17)

> **Later the same day: back on PokéCottage's card list and pictures, with
> our own prices.** Pullfolio stays a friends-and-family project, so the
> reason for leaving PokéCottage went away. See
> [Back on PokéCottage's list](#back-on-pokécottages-list-2026-11-17). The own
> list stays in the source as a standby. Everything below describes the
> switch to it and r14.

The site was switched to our own card list on this PC, and every PokéCottage
dependency was taken out of the source. **Nothing is live yet.** Nothing was
pushed or published, and `cache/pages-repo` wasn't touched. The numbers below
compare the switched build with the live site's catalog of 2026-11-16.

- **Card list:** TCGdex (the GitHub zip, plus its live API for sets newer
  than the zip) and TCGplayer through TCGCSV. Built by
  `search/build_catalog.py`.
- **Pictures:** English from TCGdex first, then TCGplayer. Japanese from
  TCGplayer first, then TCGdex. If both fail, the card back shows.
- **Prices:** our own daily files, `prices/<key>.json`, one TCGCSV archive a
  day (`search/build_prices.py`). The rule is unchanged: the market price,
  else the cheapest TCGplayer Direct listing. The weekly history files stand
  in when a day's file doesn't load.
- **Ids:** the crosswalk `search/catalog-ids.json` is seeded, so every
  printing that is kept keeps its id, and the cards saved in binders keep
  matching.
- **Chinese goes away.** See [Chinese](#chinese).

## Printings per language

| | Live today | After the switch | Kept (same id) | Lost | New |
|---|---:|---:|---:|---:|---:|
| English | 35,747 | 35,884 | 33,504 (93.7%) | 2,243 | 2,380 |
| Japanese | 29,310 | 28,902 | 25,476 (86.9%) | 3,834 | 3,426 |
| Chinese | 16,602 | 0 | 0 | 16,602 | 0 |
| **All** | **81,659** | **64,786** | **58,980** | **22,679** | **5,806** |

All 1,025 Pokémon are still there. English grows a little and Japanese
shrinks a little, while Chinese is gone.

### What goes and what comes, by kind

| Kind | English lost | English new | Japanese lost | Japanese new |
|---|---:|---:|---:|---:|
| Normal or holo | 46 | 1,256 | 1,532 | 2,339 |
| Reverse holo | 14 | 518 | 65 | 306 |
| 1st Edition and print runs | 8 | 5 | 619 | 610 |
| Reverse holo patterns | 0 | 2 | 145 | 30 |
| Deck and product exclusives | 226 | 216 | 485 | 116 |
| Stamps and event promos | 293 | 234 | 163 | 0 |
| Special foils | 114 | 35 | 58 | 0 |
| Jumbo | 96 | 57 | 60 | 25 |
| Error cards | 60 | 23 | 0 | 0 |
| Other labels | 1,386 | 34 | 707 | 0 |

- **"Other labels" are mostly print codes.** PokéCottage lists EX-era and
  ADV-era cards once per print code (labels like "T0W-85Y-09D"). Neither
  TCGdex nor TCGplayer does. That's about 1,900 of the lost printings.
- **Japanese "Normal or holo" losses** are mostly the Unlimited prints of
  2007–2016 sets. TCGplayer sells only "1st Edition" for those products, and
  TCGdex has no Japanese cards for those sets.
- **The new printings** are mostly reverse holos and promos that TCGdex or
  TCGplayer lists and PokéCottage didn't, plus ME06 Delta Reign (204
  printings, all with TCGdex's names, numbers and pictures).

## The Pokémon that change most

Losses come from the EX-era print codes; gains from new promos and reverse
holos. English and Japanese only:

| Pokémon | Live | After | Change |
|---|---:|---:|---:|
| Voltorb | 185 | 164 | −21 |
| Magnemite | 196 | 177 | −19 |
| Makuhita | 87 | 70 | −17 |
| Nidoran♂ | 69 | 52 | −17 |
| Arceus | 104 | 87 | −17 |
| Ponyta | 132 | 115 | −17 |
| Pikachu | 844 | 872 | +28 |
| Raichu | 266 | 289 | +23 |
| Deoxys | 149 | 168 | +19 |
| Latias | 115 | 132 | +17 |

- 54 Pokémon lose more than 20% of their English and Japanese printings.
  That's the builder's per-Pokémon guard, so the first weekly run needs the
  one-time `allow_shrink` input.
- With Chinese counted, the biggest drops are Pikachu (991 → 872), Rotom
  (270 → 178), Eevee (442 → 351) and Sylveon (161 → 106).

## Sets missing

- **32 of today's sets lose every printing:** 5 English and 27 Japanese,
  512 printings in all. Most are Japanese promo lists and half decks:
  - Diamond & Pearl Promos (127);
  - XY Unnumbered Promos (35);
  - Beginning Set + and Beginning Set: Pikachu Version (27 each);
  - the DP-era half decks (16 to 20 each).

  The English ones include the Trading Card Game Classic Charizard & Ho-Oh
  ex Deck (17) and the Tropical Mega Battle Half Deck (12).
- **The sets that lose the most** are the EX-era English sets, because of
  their print codes:

  | Set | Lost |
  |---|---:|
  | EX Dragon | 159 |
  | EX FireRed & LeafGreen | 150 |
  | EX Sandstorm | 150 |
  | EX Hidden Legends | 144 |

  On the Japanese side they are Clash at the Summit (138), Golden Sky,
  Silvery Ocean (129) and EX Battle Boost (128).
- **11 Japanese TCGdex sets have no TCGplayer group:** PCG2, PCG5, PCG9,
  SM1p, SM2p, SVLN, SVLS, VS1, E1, neo2 and neo3. Their cards are in the
  list from TCGdex alone, with no price.
- **334 TCGplayer groups have no TCGdex set,** with 14,337 card products,
  mostly Japanese. Their cards are in the list from TCGplayer alone.
- **TCGdex's live API had no newer English set** on 2026-11-17. The 8 sets it
  has beyond the zip are older extras such as "Jumbo cards", listed in the
  build report but not added.

## Chinese

Today's 16,602 Chinese printings (147 sets, 2022–2026, mainland China) came
only from PokéCottage. They go, with no replacement:

- **TCGdex's Simplified Chinese** (`zh-cn`) lists 57 sets with card counts,
  but the sets list no cards (checked on `api.tcgdex.net`, for example
  `csm1a` 风暴涌现: 211 counted, 0 listed).
- **TCGdex's Traditional Chinese** (`zh-tw`, 98 sets) is a different product
  line, from Taiwan and Hong Kong. It mostly lacks pictures: 寶可夢卡牌151 has
  20 pictures for 207 cards.
- **No prices either way.** TCGplayer doesn't sell Chinese cards, so no
  Chinese card had a price today either.
- **Saved Chinese copies stay.** In a binder they are kept and marked "not in
  the catalog", with the card back, because their PokéCottage pictures are no
  longer shown. None is removed.
- Traditional Chinese could come back later from TCGdex as its own language,
  once it has pictures.

## Pictures

| | TCGdex | TCGplayer | Today (all PokéCottage) |
|---|---:|---:|---:|
| English | 31,593 | 4,291 | 35,744 |
| Japanese | 1,339 | 27,563 | 29,308 |

- **English:** 3,151 of the TCGplayer pictures are on printings that are a
  TCGplayer product of their own (stamps, Poké Ball patterns, jumbos), whose
  picture shows them. The other 1,140 are cards TCGdex doesn't have.
- **A sample of 88 TCGdex addresses** found 3 of 64 English ones missing.
  All 3 have a TCGplayer product, so the page falls back to it.
- **Japanese:** most of the 1,339 TCGdex pictures don't exist (21 of 24 in
  the sample). They are the old sets TCGplayer doesn't sell, so about 1,200
  Japanese printings would show the card back.
- **Reverse holos, 1st Editions and print runs** that share their card's
  picture show the plain card, with their label and the foil effect. That's
  the accepted cost of the pullfolio.app approach.

## Prices

| | Printings | With a TCGplayer product | Priced on 2026-11-16 |
|---|---:|---:|---:|
| English | 35,884 | 34,567 | 34,326 (99.3%) |
| Japanese | 28,902 | 27,563 | 21,661 (78.6%) |

- **Products today:** 34,457 English and 27,700 Japanese printings have a
  TCGplayer product, so a few more are linked after the switch.
- **Japanese has fewer prices** because many Japanese products on TCGplayer
  have no market price and no Direct listing that day.
- **One request a day.** The daily files come from one TCGCSV archive, about
  52,600 products. They are 4.5 MB for 1,025 files, one product per line.
  - The daily Action commits the changed lines to the site repo, which grows
    it by very roughly 100–150 MB a year.
  - If that's too much, the price files can go to a branch or repo that is
    pushed fresh each day. That's a choice for later.
- **Before charging money:** `docs/SOURCES-COMMERCIAL.md` says TCGCSV's
  prices have no licence for commercial use.

## Market links

- **Cardmarket:** 27,761 printings get their exact Cardmarket card, against
  25,301 live. They come from TCGdex's Cardmarket ids, the same source as
  today.
- **PriceCharting:** the weekly job matches every printing to its
  PriceCharting set again, new printings included (not run here). The preview
  used the live links, so there new printings showed a search link.
- **TCGplayer and eBay:** built from the product id and the card's name, as
  today.

## Checked in the browser

The local preview ran the switched site (port 8766, because 8765 was in use):

- **Vaporeon's binder:** English and Japanese tabs only. "113 priced ·
  TCGplayer prices from Nov 16". The only price request was
  `prices/134-vaporeon.json`.
- **No request to PokéCottage** or its price worker, and no console errors.
- **A pulled-out card:** TCGdex's large picture, the price history, the
  market links and TCGdex's details (illustrator, series).
- **Missing pictures:** a Japanese TCGdex picture that doesn't exist, and a
  TCGplayer product with no picture at any size, both showed the card back.
- **My binder:** a saved card was priced from the day's file ("TCGplayer
  prices from Nov 16", total $203.29).
- **Tests:** 108 pass.

## Saved binder cards

Every printing of today's catalog was saved as a binder copy and run through
the site's own `reconcile()` (`search/check_catalog_binder.py`):

| | Find their card by id | Move to another card | Not in the catalog (kept) |
|---|---:|---:|---:|
| English | 33,504 | 4 | 2,239 |
| Japanese | 25,476 | 48 | 3,786 |
| Chinese | 0 | 0 | 16,602 |

- **Every kept printing still matches by id.** Unmatched copies are never
  removed; they show as "not in the catalog", and "Find its printing" can
  repoint them.
- **The 52 moves need a look.** For example, a Japanese Starter Deck 1st
  Edition copy (`19-jpn_sdk-7-firstEdition`) moves onto the Unlimited card,
  and a lost reverse holo of an EX-era Eevee (`133-ex11-68-reverseHolo-…`)
  moves onto its expansion-stamp printing.
- **Real binders can't be counted.** They are kept in people's browsers and
  their own GitHub repos. This is the worst case: someone who saved every
  printing.

## Examples

**Lost:**

- Bulbasaur · EX FireRed & LeafGreen 54/112 · print code "T0W-85Y-09D"
- Pikachu · Base Set 58/102 · Shadowless 1st Edition (Yellow Cheeks)
- Bulbasaur · Base Set 44/102 · Sunbeam Misprint
- Koraidon ex · Scarlet & Violet 125/198 · Jumbo (Redacted)
- Bulbasaur · Sun & Moon Promos SM198 · Movie Stamp
- Bulbasaur · Master Kit: Bulbasaur Quarter Deck 001/015 (Japanese)
- Bulbasaur · MEGA Promos 101 · 30th Anniversary (Japanese)

**New:**

- My First Battle 31/48 · Squirtle Stamp
- Aquapolis 050a/147 · Reverse Holo
- First Partner Pack 063/102 · Standard
- Terastal Fest ex 053/187 · Reverse Holo (Japanese)
- GX Ultra Shiny 034/150 · Standard (Japanese)
- ME06 Delta Reign: 204 printings, with TCGdex's pictures

`cache/own-catalog/switch/lost-printings.csv` lists every lost printing.
`compare-report.json` beside it has the counts by Pokémon and kind.

## What changed in the source

- **Removed:**
  - `search/build_index.py`: the PokéCottage mirror;
  - `search/build_details.py` and its tests: PokéCottage's notes. Details
    now come from TCGdex: the illustrator and the series;
  - the root `prices.py`: PokéCottage's price worker, for the old CardGrid
    pages.
- **The page:**
  - `app.js` reads `prices/<key>.json` instead of
    `pokecottage-prices.hello-cfb.workers.dev`;
  - the footer credits TCGdex and TCGCSV;
  - prices are dated by day, not called "live".
- **Pictures:**
  - `image-fallback.js` swaps a failed TCGdex picture for TCGplayer's, and
    hides a failed TCGplayer one over the card back;
  - `collection-core.js` keeps saved pictures only from TCGdex and TCGplayer.
- **New:**
  - `search/build_prices.py` and `.github/workflows/prices.yml`: daily
    prices. The workflows keep the day's archive in GitHub's Actions cache,
    so a re-run doesn't download it again;
  - `search/price_sources.py`: the one place that knows the price source.
    A licensed feed (JustTCG, PokemonPriceTracker, Scrydex) can replace
    TCGCSV by adding one function there; the price files and the site stay
    the same. The browser never calls TCGCSV;
  - TCGplayer's notice in the site footer, in English and Turkish: "This
    product uses TCGplayer data but is not endorsed or certified by
    TCGplayer.";
  - `search/build_site.py`: copies the app files, the part of
    `build_index.py` worth keeping.
- **`.github/workflows/catalog.yml`:**
  - builds from `build_catalog.py --strict`, with a one-time `allow_shrink`
    input;
  - keeps the id crosswalk in the site under `ids/`;
  - builds the day's prices and copies `THIRD_PARTY_NOTICES.txt`.
- **No more Chinese:** the builder's `--carry-chinese` option is gone.
- **Unused pictures removed:** `pokeball.svg`, `pokemon-hero.webp`,
  `pullfolio-logo.webp` and `pullfolio-mark.svg`, as on the live site.

## Going live (approved 2026-11-17)

1. Done: the source pushed (db26d84).
2. Done: "Daily prices" ran by hand and put `prices/` in the site (f186fa8).
3. "Weekly catalog refresh" by hand, first as a dry run and then with
   `allow_shrink`.
   - **First dry run (2026-11-17, run 44103816723): 64,142 printings**:
     English 35,834, Japanese 28,308. That's 594 Japanese printings short.
     - **Why:** the builder learns some TCGplayer subtypes ("1st Edition"
       on 2007–2016 Japanese sets) from the weekly price history. GitHub's
       runner had no saved history, so it never saw them. A local build with
       no history gives exactly the same 64,142.
     - **Rate limits:** the history step then tried to download all 145
       weekly archives, and TCGCSV answered 429 (too many requests) after
       about 67. The price step hit the same 429. PriceCharting answered 429
       for 30 of 268 sets.
   - **Fixed:**
     - the builder also reads subtypes from the site's own `history/` files;
     - `build_history.py --base site/history` adds only the weeks after the
       published history, at most 3 archives a run, 5 seconds apart;
     - the catalog job reuses the daily job's saved prices (`--saved-ok`);
     - any 429 stops the asking, with no retry loop, and what's built is
       kept. TCGCSV's catalog sync waits as asked (Retry-After, else 30 s);
     - PriceCharting goes one request at a time, a second apart, and a set
       it couldn't read keeps the links it had.
   - **Before the next dry run,** the site's `history/` is replaced with the
     history built here for the new list (145 weeks, 57,079 series). With
     it, a build with no cache gives the report's 64,786 exactly. With
     today's `history/`, built for the old list, it would give 64,753.
     Done: site 334946a.
   - **Done:** dry run 2 (run 44111506850) matched, with English 35,884 and
     Japanese 28,902. The real run (44111985174) put the list in the site
     (b8fa1f2).
     - The history came from the site's `history/` with no downloads.
     - The prices reused the daily run's archive.
     - PriceCharting answered 429 at the start, so it asked nothing more,
       and all 37,680 links it had were kept.
4. Done: the app released through `cache/pages-repo` as r14 (ffa4b3b):
   - `app.js`, `i18n.js`, `index.html`, `theme.css`;
   - `image-fallback.js`, `price-fallback.js`, `collection-core.js`;
   - `release.json` and `README.md`, which now describe the new sources.
5. The site repo's git history still holds the old PokéCottage data.
   Removing that means rewriting its history, which is a separate decision.

### After going live

The live check (Chrome, Firefox and WebKit, fresh browsers) found:

- **No requests** to PokéCottage, its price worker or tcgcsv.com.
- **Pictures** come from TCGdex and TCGplayer.
- **The footer** carries TCGplayer's notice in English and Turkish.
- **Old binders:** a My binder saved by the old app, with PokéCottage
  picture links, opens without asking PokéCottage, and its pictures come
  back from TCGplayer.

Two things it turned up:

- **Wrong release dates, fixed in the builder.** TCGCSV gives 36 groups that
  TCGplayer never dated the moment it built its file as `publishedOn`
  (`2026-11-16T20:00:05.74…Z`). Examples: the JP vending machine series,
  CoroCoro and unnumbered promos, EN Burger King, Nintendo and POP promos.
  - 359 printings showed "Released Nov 16, 2026" and sorted as the newest.
    Their date would have moved every week.
  - A real date is midnight (`2009-02-10T00:00:00`). The builder now treats
    anything else as no date (`group_date()`), so these printings show no
    release date and sort last.
  - The fake year also labelled 12 EX-era Nintendo prerelease promos
    "Expansion Stamp", the label used only from 2010 on. They are now
    "PRERELEASE Stamp", as TCGplayer names them.
  - Their ids stay the same. The crosswalk is keyed by label, so it now has a
    fallback: a card or product with one printing last time and one now keeps
    its id when only the label's wording changed.
  - An offline build gives the same 35,884 / 28,902 printings and changes no
    id. Only those 359 dates and 12 labels differ.
  - The fix reaches the site with the next catalog run.
- **Some Japanese printings have no picture anywhere.** TCGplayer answers
  403 for the product picture and TCGdex 404, so the card back shows.
  Examples: Vaporeon's Master Ball Holo printings and Pikachu's unnumbered
  promos. Only another picture source would fix this.

## Back on PokéCottage's list (2026-11-17)

**Why.** The own list was built so the site wouldn't depend on PokéCottage
once it went commercial. On 2026-11-17 the user settled that Pullfolio stays
a non-commercial, friends-and-family project: "keep this to friends and
family self use project". Accounts will use Supabase's free plan, a separate
piece of work. Without the commercial reason, PokéCottage's list is the
better one:

- 81,659 printings against 64,786: English 35,747, Japanese 29,310 and
  **Chinese 16,602**;
- print codes and collector variants, the product a promo was first found in,
  and the collector's notes;
- its own scans: all but 5 printings have one.

Asked whether prices should come back from PokéCottage too, the user chose
**keep our own prices**.

**What the site uses now:**

- **Card list:** PokéCottage's master sets, as in r13.5, with PokéCottage's
  ids (`search/build_index.py`). Each run asks for every species file with
  its ETag and an honest User-Agent (`Pullfolio-catalog/1.0`), four at a
  time. A 429 stops all further asking, with no retries, and keeps the files
  already there.
  - Product ids PokéCottage doesn't give are looked up in TCGCSV's groups and
    products (`search/tcgplayer_lookup.py`). The files the own list saved are
    read first, so a run usually asks TCGCSV for nothing here. A 429 stops it.
- **Card details:** `search/build_details.py` writes them from the same
  downloads (illustrator, series, found in, collector's note).
- **Pictures:** PokéCottage's first. A picture that fails turns into
  TCGplayer's (by product id), then TCGdex's, then the card back
  (`search/image-fallback.js`).
  - The TCGdex picture for a PokéCottage id comes from
    `search/tcgdex-pictures.json.gz`: 29,879 printings, made from r14's own
    list for the ids both lists share (`search/tcgdex_pictures.py`).
- **Prices:** unchanged and ours. One TCGCSV archive a day
  (`prices.yml`, `search/build_prices.py`): the market price, else the
  cheapest TCGplayer Direct listing. Nothing asks PokéCottage's price worker.
  Chinese printings stay unpriced, since TCGplayer doesn't sell them.
- **Price history:** the weekly series, keyed `pid|subtype`, built for
  PokéCottage's product ids.
- **Footer:** "Cards and pictures: PokéCottage. Price data: TCGCSV.", with
  TCGplayer's notice as before.
- **Standby:** `search/build_catalog.py` stays. Run "Weekly catalog refresh"
  by hand with `catalog = own` to build the own list again.

### The local build

An offline-for-prices build on this PC (2026-11-17), seeded with r13.5's
files (site 334946a):

- **Identical to r13.5:** 1,025 Pokémon and 81,659 printings, 62,157 with a
  product id. No id, product id or field differs, apart from the new
  `tcgdex` field on 29,879 printings. The details files are byte for byte
  the same.
- **Pictures:** 81,654 from PokéCottage; 5 printings have none.
- **Prices** (the 2026-11-16 archive): 56,442 printings priced. That's
  English 34,329, Japanese 22,113 and Chinese none; r14 had 55,987.
- **History:** 145 weeks, 54,306 series, with 0 downloads. 59,812 printings
  have one; r14 had 59,317.
- **Links:** the live links, plus 279 from r13.5's files for printings the
  live ones don't cover.

The local preview (Chrome) checked the following:

- PokéCottage's thumbnails and large scans load.
- A broken picture steps to TCGplayer's, then TCGdex's.
- A pulled-out card shows its market price, its history chart, the exact
  PriceCharting and Cardmarket links, and its details.
- A Chinese card says it has no market price.
- The footer is right in English and Turkish.
- My binder works.
- There are no requests to the price worker or tcgcsv.com, and no console
  errors.

### Saved binder cards

5,798 r14 ids exist only in the own list: Japanese 3,418, English 2,380.
After the switch, a copy saved under one of them is "not in the latest
catalog". It still shows from its saved snapshot (picture, set, number). It
keeps its price when the Pokémon's price file has its product id, and "Find
its printing" offers the PokéCottage printings to move it to.

By TCGplayer product, the crosswalk could map some of them back:

- **455** match exactly one PokéCottage printing that no r14 id already uses
  (448 of them under the same Pokémon);
- **783** match several;
- **4,560** match none; 1,620 of these have no product id at all.

Nothing maps them automatically. The app has no alias mechanism, so the
455 would need one. The cards were saved during the few hours r14 was live.

### Going live

1. Done: the source pushed (0b30e5e). It holds the restored builders, the
   workflow with `catalog` and `seed_ref`, and the app changes.
2. Done: the site's `history/` replaced with the history built here, like
   334946a (site ba4ba4d). It covers both lists' product ids, so r14 lost no
   series before the switch. The catalog run then kept only PokéCottage's.
3. "Weekly catalog refresh" by hand, with `catalog = pokecottage` and
   `seed_ref = 334946a`.
   - **Dry run** (run 44134279486): the same numbers as the local build.
     - 81,659 printings, 62,157 with a product id, 29,879 TCGdex stand-ins.
     - Prices: 37,927 of 42,105 products.
     - History: 54,306 series with 0 downloads.
     - Details: 1,025 written.
     - The sanity check passed: 64,786 → 81,659 printings.
     - PriceCharting's step crashed partway: a cut-off response
       (`http.client.IncompleteRead`) wasn't caught. It's allowed to fail,
       so the seeded links were kept. Fixed after r15: `fetch_html` now
       counts such a response as a failed set, which keeps its links.
   - **Real run** (run 44139854321): put the list in the site (490e71c).
     - `data/`, `details/`, `prices/` and `history/` are byte for byte the
       local build's, apart from `index.json`'s timestamp.
     - Against r13.5, every id and product id is the same.
     - Against r14: 58,988 ids kept (3,661 with a different product id),
       5,798 gone and 22,671 back (Chinese 16,602, Japanese 3,826,
       English 2,243).
     - PriceCharting answered 429 and kept its 39,883 links. Cardmarket
       matched 25,303.
4. Done: the app released through `cache/pages-repo` as r15 (750d7c3).
   - It's built from 0b30e5e's committed files, so the accounts work
     committed after it isn't included.
   - Changed: `index.html`, `app.js`, `i18n.js`, `collection-core.js`,
     `image-fallback.js`, `release.json` and `README.md`.
   - A smoke test of the release in Chrome found PokéCottage's pictures,
     prices, the new footer and the details' "First found in", with no
     price-worker or tcgcsv.com requests.
5. Done: r15 pushed and live (750d7c3), and the live check passed:
   - `release.json` says r15.
   - The data counts are 81,659 printings, 62,157 with a product id and
     29,879 TCGdex stand-ins.
   - The front page says "81,659 printings in English, Japanese and
     Chinese".
   - Vaporeon shows 180 printings in all three languages, 102 of them
     priced. All 101 pocket pictures loaded, from PokéCottage.
   - Prices come from `prices/134-vaporeon.json`. There are no requests to
     the price worker or tcgcsv.com, and no console errors.
   - The footer names PokéCottage and TCGCSV.

## How to reproduce

```
.venv/Scripts/python.exe -I -X utf8 search/build_catalog.py --out cache/own-catalog/switch --save-ids
.venv/Scripts/python.exe -X utf8 search/check_catalog_binder.py --new cache/own-catalog/switch
.venv/Scripts/python.exe -I -X utf8 search/build_prices.py --data search/dist/data --out search/dist/prices
.venv/Scripts/python.exe -I -X utf8 search/build_history.py --data search/dist/data --out search/dist/history
```

The local preview (`local_server.py`, port 8765 by default) serves `search/dist/`:
`data/` and `details/` copied from the switch build, plus `prices/`,
`history/` and `links/`. The links are the live ones, with Cardmarket's
rebuilt.
