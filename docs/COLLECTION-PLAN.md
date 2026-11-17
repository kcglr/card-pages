# My collection: plan

Status (2026-11-17): the decisions in §7 were all taken as recommended.
**Phases 0–2 are live** (release r8, 2026-11-16); see §9. **Phase 3 is live**
(release r9, 2026-11-17); see §10. **Phase 4 is live** (release r10,
2026-11-17); see §11. The leftovers (the No price and Graded only chips,
Find its printing) are live as r11; see §12. **Phase 5 (sync with a private
GitHub repo) is live** as r12; see §13. 5b, the daily Action, is not built.
**Market price history** (charts since each card was first priced, movers
over a year, the card file's own chart) and the card file's theme fix are
**live as r13** (fixed as r13.1 the same day); see §14.

"My binder" is a binder of the cards you own. You add a card from the
pulled-out card page or straight from a pocket, with how many you have, their
condition or grade, the printing, what you paid and when. The binder shows
their value from the TCGplayer prices the site already fetches, plus what you
paid, your gain or loss, how the value has changed over time, breakdowns by
set, language and Pokémon, the biggest movers, and the cards that have no
price.

Short version of the recommendation:
- Keep the collection in the browser (IndexedDB) and give it a JSON backup
  from the first release.
- Add sync to a **private GitHub repo** with a token you create, in a later
  phase. Every save is a commit, so nothing is lost, and the same repo can
  record daily prices.
- No hosted backend for now.
- Build it in five small phases. Each phase can be published on its own and
  comes with tests.

---

## 0. What the current code gives us

These facts come from reading `search/app.js`, `search/binder.js`,
`search/i18n.js`, the docs and the published data on 2026-11-16. Line numbers
will drift, because another session is editing `search/` too.

- **Card keys.** Each Pokémon has one file, `data/<key>.json`, with a key
  like `134-vaporeon`, which is the National Dex number plus a slug. Each card
  in it has an `id` such as `134-base2-12-firstEdition` or
  `134-jpn_b02-23-holo`. That id was PokéCottage's own id, copied as it is by
  `search/build_index.py` (`slim_card`). Since the switch to our own list
  (2026-11-17, not live yet), `search/build_catalog.py` keeps every id it can
  through `search/catalog-ids.json`, and new printings get ids in the same
  style (docs/OWN-CATALOG-SWITCH.md). One id is one printing: language,
  set, number and variant together. So 1st Edition, Unlimited and Reverse
  Holo of the same card are different ids. We don't control these ids (see
  §5).
- **Card fields** in `data/<key>.json`: `id, name, lang, variant, rarity,
  set, setName, cardNumber, released, image, imageLarge, productId, tcgUrl,
  region`. Market links are merged in from `links/<key>.json`. Card details
  (illustrator and so on) are in `details/<key>.json`.
- **Catalog version.** `data/index.json` has an `updated` stamp, currently
  `2026-11-16T05:15:20+0300`, which changes with every rebuild. The catalog
  has 1,025 Pokémon and 81,659 printings.
- **Prices.** `fetchPrices()` asked PokéCottage's TCGplayer price service
  (`pokecottage-prices.hello-cfb.workers.dev/prices`) for product ids, 80 per
  request and 2 requests at a time. Since the switch it reads the site's own
  daily files, `prices/<key>.json`, built from TCGCSV. `pickPriceRow()` and `applyPriceToCard()`
  then pick the row that matches the printing's subtype (1st Edition, Reverse
  Holo, Unlimited and so on) and take the market price, else the mid price,
  else the lowest listing. The rule needs the card's `name`, `variant`,
  `rarity` and `productId`, and whether that product id is unique within the
  Pokémon's file (`pidCounts`). The ₺ figure comes from `loadFx()` (USD→TRY).
- **No price history anywhere.** The price service only returns current
  rows. Its version string ends in "price-history", but I checked on
  2026-11-16: `/history` returns 404 and the payload has no dated fields. The
  catalog keeps no prices. **So value over time needs snapshots we store
  ourselves** (§4.3).
- **Coverage.** 62,157 of the 81,659 printings (76%) have a TCGplayer
  product. No Chinese printing does (16,602), and 1,290 English and 1,610
  Japanese printings don't either. A Chinese card will never have a price
  from this source.
- **Cards filed under two Pokémon.** 311 product and variant pairs appear in
  more than one Pokémon's file, for example Rowlet & Alolan Exeggutor-GX
  under both `722-rowlet` and `103-exeggutor`, with a different `id` in each
  (`722-…`, `103-…`). The collection has to treat these as one card (§1.5).
- **The binder.** `CardBinder` (`binder.js`) takes any list of cards plus a
  `describe(card)` callback, so it doesn't care where the cards come from.
  `pocketHtml()` draws the sleeve, language tab and price sticker, and
  `refresh()` updates the stickers in place. It can show a binder of owned
  cards with no changes beyond the new badges.
- **One Pokémon at a time.** `app.js` assumes one Pokémon is open
  (`current.meta.key`). `withDetails()`, `resolveMarketLink()`,
  `releaseHtml()` and the stage colour (`paintPokemonTheme`) all read it. A
  binder that mixes Pokémon needs each card to carry its own Pokémon key and
  number (Phase 0).
- **What the browser stores today.** It stores only `pullfolio.langs` (the
  language tabs) and `site-lang`, both in `localStorage`. The site's origin
  is `https://kcglr.github.io`, which is **shared by every GitHub Pages site
  under kcglr**. Any page there can read this storage, so keep the
  `pullfolio` prefix on every key and database name.
- **Style and libraries.** The site uses plain ES5-style scripts in IIFEs,
  with no framework and no build step. JS tests run with `node --test`
  (`tests/*.test.js`) and require modules the way `card-tilt.test.js` does.
  Python tests: `.venv\Scripts\python.exe -m unittest discover -s tests`.

---

## 1. Adding, editing and removing cards

### 1.1 What a saved card is

The collection is a list of **copies** (one entry per batch of identical
copies). Each entry holds:

| Field | Meaning |
|---|---|
| `card` | the catalog id of the printing, e.g. `134-base2-12-firstEdition` |
| `species` | the Pokémon file it was saved from, e.g. `134-vaporeon` |
| `qty` | how many identical copies (1–999) |
| `cond` | ungraded: `NM`, `LP`, `MP`, `HP` or `DMG` (TCGplayer's scale); or graded: company (PSA, BGS, CGC, SGC, TAG, ACE, other), grade (1–10 in half steps, plus BGS Black Label / Pristine), optional cert number |
| `paid` | optional: the amount paid **each**, its currency (USD, TRY or EUR), and the same amount in USD at the purchase date's rate |
| `bought` | optional purchase date (defaults to today; can be left blank) |
| `value` | optional "my value" in USD, which overrides the market price (for graded or unpriced cards) |
| `note` | optional free text, such as where you bought it |
| `snap` | a copy of the card's catalog facts when saved: name, lang, set, number, variant, rarity, product id, whether the product id was unique in its file, image, release date |
| `uid`, `added`, `updated` | a random id and timestamps, used for edits, undo and sync merges |

Copies of the same card bought at different prices or in different
conditions are separate entries. Each binder pocket shows one printing, and
all your copies of it go in that pocket as a stack (`×3`).

The `snap` copy is what keeps the collection working when the catalog
changes. My binder can draw and price every card without loading
`data/<key>.json` for each Pokémon. A card whose id disappears is still
shown, with its picture and name, until it is matched again (§5).

The language and variant don't need fields of their own, because picking the
printing picks them. The form has a **printing switcher** that lists the
card's sibling printings: same language, set and number, other variants
(Holo, Reverse Holo, 1st Edition, Shadowless, stamps). They come from the
open binder's cards (`cardSetKey()` plus `cardNumber`), so if you save from
the Unlimited pocket but own the 1st Edition, you change it in one tap.

### 1.2 From the pulled-out card

The card file (`#sheet-price` and the site tiles) gets a new section under
the price, **"In my binder"**:

- **Not owned:** one sticker-yellow button, **Add to my binder**. It opens
  an index-card slip inside the card file, not a modal on top of it, in the
  same cream and notched-frame style as the picker shelf. The slip has:
  - the printing switcher, prefilled;
  - quantity, a − / number / + stepper;
  - condition: two choices, **Ungraded** (NM … DMG chips, NM preselected) or
    **Graded** (a company menu, a grade menu, a cert field);
  - price paid each, a number field with a USD / ₺ / € switch. The default
    currency follows the site language: ₺ in Turkish, $ in English;
  - date bought, a native date input defaulting to today, with a "don't
    know" option;
  - my value (optional), shown under "More" with the note field.

  **Save** puts the slip away. The section then reads "In your binder ×1"
  with the copies list. Only quantity and condition need filling in, and
  both have defaults, so saving takes one tap.
- **Owned:** the section lists **Your copies**, one row per entry: quantity,
  condition or grade, paid and date, then **Edit** and **Remove**. Under the
  rows are the card's own numbers: value of your copies, total paid, and the
  gain. An **Add another copy** link opens an empty slip.

Keyboard and screen readers: the slip is a normal form with labels. Focus
moves to its first field and returns to the button on close, and Escape
closes the slip before it closes the card. Focus shows as the
sticker-yellow border used on the toolbar, never the browser's blue ring.

### 1.3 From a binder pocket: collect mode

Hover buttons don't work on phones, and a long press is already used for
tilting. So pockets get a mode instead.

- A toolbar chip next to "Hide reverse holo": **Mark cards I own**
  (`aria-pressed`). While it is on:
  - tapping a pocket **adds one ungraded NM copy** with no price, instead of
    pulling the card out. Tapping an owned pocket again removes that quick
    copy;
  - an undo strip (a cream index-card strip at the bottom, `role="status"`)
    says "Added Vaporeon · Undo" or "Removed … · Undo";
  - swipes still turn pages. `suppressClickUntil` already tells swipes from
    taps;
  - keyboard: pockets are buttons, so Enter or Space toggles them. In this
    mode they carry `aria-pressed`.
- A pocket whose copies have a price, a date or a grade isn't removed by a
  tap. The strip says "Has details. Pull the card out to edit it." That
  stops a careless tap from losing data you typed in.
- Collect mode is for working through a master set quickly. Details can be
  added later from the pulled-out card.

In **every** Pokémon's binder, owned pockets get a small sticker-yellow tick
tab on the sleeve's top corner, with `×n` when you have more than one. It
appears instantly, with no bounce. The pocket's `aria-label` adds "in your
binder, 2 copies".

### 1.4 Editing and removing

- **Edit** reopens the slip with the entry's values. Saving updates
  `updated`.
- **Remove** takes the entry out at once and shows the undo strip for about
  8 seconds. There is no "are you sure?" dialog. Undo is faster and safer.
- **Remove all copies** sits at the bottom of the copies list and also has
  undo.
- In My binder, removing the last copy leaves the pocket in place until the
  binder is next redrawn, so the pages don't jump under your finger.
- Removed entries leave a small tombstone (`uid` plus time) so a sync
  doesn't bring them back (§2.4).

### 1.5 Cards filed under two Pokémon

Ownership is also matched by a **printing signature**: product id, variant,
language, set and number. A Rowlet & Alolan Exeggutor-GX saved from Rowlet's
binder therefore shows as owned in Exeggutor's binder too, and is counted
once in the totals. In the "by Pokémon" breakdown it counts under the
Pokémon you saved it from. If you try to add it again from the other
binder, the slip says "Already in your binder (saved from Rowlet)" and
offers to add a copy to that entry.

---

## 2. Storage and sync

### 2.1 Options compared

The site is static GitHub Pages with no server, so the collection lives in
the browser, in a file, or with a service the browser talks to directly.

| Option | Cost | Privacy | Effort | Risk of losing data | Other devices |
|---|---|---|---|---|---|
| **A. Browser storage only** (IndexedDB) | Free | Best: never leaves the device | Small | **High**: clearing site data, a new phone or browser, private windows, and Safari on iPhone deleting storage for sites you haven't opened in 7 days of use | No |
| **B. A + JSON export/import** | Free | Best: the file is yours | Small (A plus about half a day) | **Low** if you export after big changes (the site reminds you); only by hand | By moving the file |
| **C. A + sync to a secret gist** (token you supply) | Free | **Medium**: a "secret" gist is unlisted, not private, so anyone with its URL can read it; a gist token can write all your gists | Medium | Very low: gists keep revisions | Yes |
| **D. A + sync to a private GitHub repo** (fine-grained token you supply) | Free: private repos and the API are free, and Actions has 2,000 min/month on the free plan | Good: private repo, and the token can only touch that one repo's contents | Medium (about 2–3 days on top of A+B) | **Very low**: every save is a commit you can roll back, and each device keeps a copy | Yes |
| **E. Hosted backend with accounts** (Supabase or Firebase) | Free at this size. Supabase's free projects pause after a week without use (Pro is $25/month). Firebase's free Spark plan has daily quotas. Check both before choosing | **Lowest**: emails and collections sit with a third party. If other visitors sign up, you're the data controller under KVKK/GDPR: privacy notice, deletion on request | **Large**: sign-in, security rules, an SDK from a CDN, account screens, ongoing upkeep | Low, but free tiers have limited backups and you depend on the provider | Yes, and for every visitor without a token |

Notes on C and D:
- The GitHub REST API allows browser requests (CORS), so the static site can
  call it directly. The token would live in this browser's `localStorage`.
  Because of the shared `kcglr.github.io` origin, any page published there
  could read it. Those pages are all yours, but it is the reason to scope
  the token to one repo and give it an expiry.
- On the token form, "Remember on this device" is on by default. Untick it
  on a shared computer, and the token is kept only for the tab's session.
- The site only ever sends the token to `api.github.com`.

### 2.2 Recommendation

**A + B in the first release, D in a later phase, E not now.**

- A + B costs nothing, keeps everything private, and works for any visitor
  without an account. The backup file covers the real risks: a new phone,
  cleared data, Safari's 7-day rule.
- D suits you in particular. You already use GitHub, it's free, and git
  history means a bad sync or a mistaken delete can always be undone. The
  same private repo can also run a small daily GitHub Action that records
  your cards' prices, which gives a complete value-over-time chart even on
  days you don't open the site (§4.3).
- C is the same amount of work as D, with weaker privacy and broader token
  scope, so skip it.
- E only pays off if many other visitors want sync without making a token.
  Revisit it if the feature gets used that way.

### 2.3 Inside the browser

- **IndexedDB** database `pullfolio`, with these stores:
  - `copies` (keyed by `uid`);
  - `removed` (tombstones);
  - `meta`: the catalog stamp last reconciled, the last backup time, settings
    such as currency;
  - `prices`: the last known price payload per product id and when it was
    fetched, so My binder opens with values at once and then refreshes;
  - `snapshots`: one record per day (§4.3).
- Use a ~60-line promise wrapper written in the site's own style, with no
  library.
- `localStorage` stays for small view preferences only: My binder's sort and
  collect mode, under `pullfolio.*` keys like today's `pullfolio.langs`.
- On the first save, call `navigator.storage.persist()` where the browser
  supports it. That asks the browser not to evict the data.
- If IndexedDB is blocked (some private windows), keep the collection in
  memory and show a line: "This window won't keep your binder. Download a
  backup before you close it."
- **Backup reminder:** after 20 changes, or 14 days since the last backup,
  My binder's summary card shows "Last backup 3 Nov · Download". It isn't a
  popup.

### 2.4 The file format (export, import and sync)

One JSON file, the same for backups and for `collection.json` in the sync
repo:

```json
{
  "format": "pullfolio-collection",
  "version": 1,
  "updated": "2026-11-16T19:02:11Z",
  "catalog": "2026-11-16T05:15:20+0300",
  "settings": { "currency": "USD" },
  "copies": [
    {
      "uid": "c_k3v9x2q8",
      "card": "134-base2-12-firstEdition",
      "species": "134-vaporeon",
      "qty": 1,
      "cond": { "kind": "raw", "grade": "NM" },
      "paid": { "amount": 10300, "cur": "TRY", "usd": 250.0, "rateDate": "2026-10-03" },
      "bought": "2026-10-03",
      "value": null,
      "note": "",
      "added": "2026-11-16T19:02:11Z",
      "updated": "2026-11-16T19:02:11Z",
      "snap": {
        "name": "Vaporeon", "lang": "ENG", "set": "Jungle", "no": "12/64",
        "variant": "1st Edition", "rarity": "1st Edition", "released": "1999-06-15",
        "pid": "45123", "pidUnique": true,
        "img": "https://pokecottagecdn.com/mastersets/images/cards/…__thumb.webp"
      }
    }
  ],
  "removed": [{ "uid": "c_a81mz0tt", "at": "2026-11-15T10:00:00Z" }]
}
```

A graded copy's condition looks like
`{ "kind": "graded", "by": "PSA", "grade": "10", "cert": "12345678" }`.

- **Export:** *Download backup* saves `pullfolio-binder-2026-11-16.json`.
  Price snapshots are included by default, since they're small. *Download
  as CSV* gives one row per entry for spreadsheets. CSV is export only.
- **Import:** *Load a backup* shows a summary first ("212 cards, 38 Pokémon,
  saved 3 Nov") and two buttons: **Merge** (keep both; the newer `updated`
  wins per entry) or **Replace**. Replace first downloads an automatic
  backup of what's there.
- **Imported files are untrusted.** Check the format and version, cap the
  size, clamp numbers, and escape every string on render (`escapeHtml` is
  already used everywhere). Only keep image URLs on the catalog's picture
  hosts (`pokecottagecdn.com` then; TCGdex and TCGplayer since the switch) and
  re-take them from the catalog when the card is matched. Version 2 and
  later get a migration function, with tests.
- **Sync merge (D):** per entry, the newer `updated` wins. Tombstones win
  over older edits. Saves go out with GitHub's file `sha`. If the file
  changed on another device (409), fetch it, merge and save again. Saves
  wait 5 seconds after the last change, and also go out when the tab is
  hidden. If one is lost, the next visit catches up, because the local copy
  is complete.

---

## 3. The "My binder" view

It's the same binder, filled with your cards. Everything reuses what's
there: the result header, toolbar, picker shelf, language tabs, `CardBinder`,
the pull-out and the card file. Nothing new animates beyond what the site
already does, and there are no game stats.

**Getting there**
- A top-bar link **My binder** with a count chip ("My binder 212"), next to
  "Find a Pokémon".
- On the front page, a small cream tag under the label pocket: "My binder ·
  212 cards".
- Address: `#my-binder`. `findByHash()` would fuzzy-match any hash to a
  Pokémon, so this route is checked first.

**The closed binder, the cover and the colour**
- The cover's sprite print repeats **the Pokémon you own**.
  `paintSpritePrint()` gets a list instead of one number, seeded so it looks
  the same on every visit. The label says "My binder".
- An empty collection shows the closed binder (`closedBinder()`) with the
  note "Your binder is empty. Pull out any card and press *Add to my
  binder*."
- The page slider is sticker yellow. Its sprite thumb is your most valuable
  card's Pokémon.
- When a card is pulled out, the stage is lit in **that card's** Pokémon's
  colour (`paintPokemonTheme(number)` per card).

**The summary card (new)**

A cream index card with the notched ink frame sits where a Pokémon's binder
has its art and title:
- **Total value** in a big sticker-yellow figure, USD with ≈ ₺ beside it, as
  on the price sticker.
- **Paid**, **Gain/loss** (amount and %): ink for gains and the site's coral
  for losses. Colour is never the only signal, so there's a + or − sign and
  the words.
- Counts: "212 cards · 180 printings · 38 Pokémon".
- Coverage: "196 priced · 16 without a price (not counted)" and "4 graded at
  raw price". Each opens the matching filter.
- "Prices from TCGplayer · 14:05" and, when due, the backup reminder.
- Three buttons that open the shelf under the toolbar (the same mechanism
  as the Sets and Variants pickers): **Breakdown**, **Value over time**,
  **Backup & sync**.
- Totals update in place, with no counting-up animation.

**Toolbar and filters**
- Sort: value high→low (default), gain high→low, recently added, Pokémon
  No., set, newest or oldest printing.
- Pickers: the existing **Sets** and **Variants** pickers, plus a new
  **Pokémon** picker built the same way: rows with the box icon, name, number
  and count, multi-select tick boxes.
- Chips: "Hide reverse holo" (existing), "Graded only", "No price".
- The language tabs on the binder's top edge come from your cards, as now.
  Each binder remembers its own language pick, so My binder doesn't change
  the tabs you use in Pokémon binders.

**Pockets**
- They are the same pockets. The price sticker shows the price of one copy,
  the same number the Pokémon binders show.
- New: a `×n` badge when you have several copies, and a small ink slab tag
  ("PSA 10") on graded cards.
- A card without a price has no sticker, as now, and shows "no price" in its
  label.
- **Unmatched cards** (§5) go on their own page(s) at the end, behind a
  divider tab, using the picture and name saved with the card.

**The pulled-out card in My binder**
- It's the same card file (header, price sticker, site tiles, details) with
  the "In my binder" section open.
- When a card is pulled out, its Pokémon's `data/`, `links/` and `details/`
  files load. They're cached and small, so the site tiles and facts work as
  they do in the Pokémon's own binder.
- A link "Open Vaporeon's binder" goes to that Pokémon's full binder.

**In each Pokémon's binder**
- The owned tick on pockets (§1.3).
- A progress line under the subtitle: "You own 62 of 180 printings (34%)",
  as a thin bar in the Pokémon's colour, like the page slider. It counts
  printings that are visible under the current filters, so with ENG ticked
  it's your English master set.
- Two chips: **Owned** and **Missing** (missing = the master-set checklist).

---

## 4. Portfolio numbers

### 4.1 Valuing one copy

1. If you set **my value**, use it.
2. Otherwise use the **TCGplayer market price** for the printing, picked by
   the same `pickPriceRow()` rule as the price sticker: market, else mid,
   else lowest listing. The rule moves into a shared module (Phase 0) so the
   sticker and the totals can never disagree.
3. Otherwise the copy is **unpriced**. It's listed and counted, but its
   value isn't added (§4.6).

Card value = value of one copy × qty. Ungraded conditions are stored and
shown, but **don't change the value** (decision 6). The price service gives
one market price per printing, mostly near-mint sales, and there's no data
to base a discount on. Graded copies without "my value" are counted at the
**raw** price and labelled "raw price" (decision 5). TCGplayer's market
price isn't a graded price, and PriceCharting's graded prices need its paid
API.

Prices for My binder come from one `fetchPrices()` call with the product ids
saved with the cards: 80 per request, 2 at a time, so 1,000 cards is about
13 requests. They're cached in IndexedDB, so the binder opens with the last
values and refreshes in the background. The page says which time the prices
are from.

### 4.2 Cost basis and gain/loss

- Cost = the sum of `paid.usd × qty` over copies with a price paid.
- Gain/loss = value − cost, counted **only over copies that have both a
  price paid and a value**. The card says so: "Gain over 140 cards with a
  price paid".
- A price paid in ₺ or € is converted to USD **at the purchase date's
  rate**, stored with the copy, and never recomputed. The rate comes from
  Frankfurter's dated endpoint, which uses ECB reference rates (they include
  TRY). The site already uses Frankfurter as its fallback for today's rate.
- The summary shows USD first with ≈ ₺, like the rest of the site. A
  **"Show in ₺"** toggle (decision 4) shows value at today's rate against
  what you paid in lira.
  - That's the honest number if you think in lira.
  - Lira inflation makes most cards look like gains in ₺.
  - The toggle's help line explains this.

### 4.3 Value over time

**Where history comes from.** Neither the price service nor the catalog
keeps old prices (§0), so the site has to store snapshots itself. There are
three sources, in the order they should be built:

1. **Browser snapshots** (Phase 4). Every day you open My binder and its
   prices load, one record is saved: `{ date, usdTry, prices: { cardId:
   unitUsd } }` for the cards you own.
   - At about 25 bytes per card per day, 500 cards for a year is about 4.5
     MB. That's fine for IndexedDB. Only prices that changed since the last
     record are stored.
   - Days you don't visit are gaps. The chart draws steps between the points
     it has.
2. **A daily GitHub Action in your sync repo** (Phase 5, with sync D). Once
   a day it:
   - reads `collection.json`;
   - asks the same price service for your product ids only, a handful of
     requests;
   - adds the day's prices to `history/2026-11.json`.

   The site reads this history with the same token. It gives a complete
   daily series, free, at about a minute of Actions time per day.
3. **Backfill, maybe later.** Some public archives of TCGplayer's daily
   prices exist (for example TCGCSV). Check their terms and size before
   relying on one. Nothing in the plan depends on this.

**Cost line.** "What you paid" over time needs no snapshots: it's the running
sum of the price paid by purchase date. So the chart shows a cost line from
day one, and the value line fills in as snapshots build up.

**The chart.** It goes in the shelf, under *Value over time*:
- A pixel step chart in the binder's materials: the value line in sticker
  yellow on ink, the cost line as a cream dashed line, and a 4 px grid like
  the logo.
- Ranges: 30 days, 90 days, a year, all.
- It's the same family as the info card's printings-per-year bars. It
  appears without a draw-on animation, and reduced motion changes nothing
  because nothing moves.
- Each point's value counts the copies you **owned on that day** (by date
  bought, else date added), priced that day. Adding 50 cards shows as a step
  up in value, with the cost line stepping up with it, not as a "gain".

### 4.4 Breakdowns

The *Breakdown* shelf has three tabs: **By set**, **By language**, **By
Pokémon**. Each row has:
- a name;
- the number of cards;
- their value;
- a bar for their share of the total, in sticker yellow, with the biggest
  in red, as in the info card's chart.

Sets are grouped by language in binder-tab order, as the Sets picker does.
Clicking a row filters the binder to it, which is the same as using that
picker, and the shelf closes. The rows add up to the total, and unpriced
cards show as their own grey row so nothing silently disappears. All of it
is computed from the current prices, so it ships before snapshots exist
(Phase 4a).

### 4.5 Top movers

Top movers compares each card's current price with its price in the nearest
snapshot at least **7 days** old (with a **30 days** switch). It ranks by
change in USD × qty and shows up to 5 risers and 5 fallers: thumbnail, name,
set, old → new, and the change in $ and %. Cards without both prices are
left out. Until a week of snapshots exists, the panel says "Movers show
after a week of prices", not an empty list. With the daily Action (§4.3,
source 2), movers are ready after 7 days whether you visit or not.

### 4.6 Cards without a price

- The summary card says "16 without a price (not counted)". Clicking it
  turns on the "No price" chip, so the binder shows just those cards.
- Each one's card file explains why: "No TCGplayer product for this
  printing" for no product id, or "TCGplayer has no sales yet" for a product
  with no price. It also offers **Set my value**.
- Expect this to be common for Chinese cards: none of the 16,602 Chinese
  printings has a TCGplayer product. "My value" lets a Chinese collection
  still add up.

---

## 5. Catalog updates

The weekly rebuild (the external "card bots" job, Mondays around 05:00
Istanbul time) rewrites `data/`. Ids came from PokéCottage; since the switch
`search/catalog-ids.json` carries them from week to week. They usually
stay the same, but a set code, a variant name or a Pokémon's slug can
change. Saved cards stay matched like this:

1. **When:** whenever `data/index.json`'s `updated` stamp differs from the
   one stored with the collection. It runs on the next My binder visit, and
   for one Pokémon whenever its binder opens, since that file has just been
   loaded anyway. It only fetches the files of Pokémon you own, which are
   browser-cached.
2. **Exact id found:** refresh `snap` (image, product id, product-id
   uniqueness, name and set spelling). Nothing else changes.
3. **Pokémon key changed** (slug renamed): find the Pokémon by its Dex
   number in `index.json` and use the new key.
4. **Id gone:** try, in order, within that Pokémon's file. Stop at the first
   rule that finds **exactly one** card:
   1. same language + set name + card number + variant;
   2. same language + card number + name + variant, with the set name
      compared loosely (`fold()`);
   3. same product id + variant.

   A match is applied silently, and the old id is kept in a `moved` list on
   the copy so it can be undone.
5. **No single match:** the copy becomes **unmatched**. It isn't deleted,
   and it's still priced with its saved product id when it has one. It moves
   to the "Unmatched cards" page at the end of My binder, with a **Find its
   printing** button. That button opens the Pokémon's binder with a strip
   that says "Pick the printing for your Vaporeon (Jungle 12/64)". The next
   pocket you tap becomes the card.
6. **Never** delete or merge copies automatically. If two copies end up on
   the same card, they stay separate entries in the same pocket.

Tests (Phase 1 and 2) use fixture pairs of old and new species files: a
renamed set code, a renamed variant, a slug change, an ambiguous case, a
removed card. Each must land as described above.

---

## 6. Rollout

### 6.1 New Turkish and English strings

New keys go in `search/i18n.js` in the existing style: `{one, other}` in
English, a single form in Turkish. Condition codes, grading companies and
variant names stay English and carry `lang="en"`, like the variants do now,
so Turkish capitals (İ) stay off them. The main ones:

| Key | English | Turkish |
|---|---|---|
| `nav.mine` | My binder | Klasörüm |
| `mine.empty` | Your binder is empty. Pull out any card and press “Add to my binder”. | Klasörün boş. Herhangi bir kartı kılıfından çıkar ve “Klasörüme ekle”ye bas. |
| `own.add` | Add to my binder | Klasörüme ekle |
| `own.in` | In your binder ×{n} | Klasöründe ×{n} |
| `own.another` | Add another copy | Bir kopya daha ekle |
| `own.printing` | Printing | Baskı |
| `own.qty` | Quantity | Adet |
| `own.condition` | Condition | Durum |
| `own.raw` / `own.graded` | Ungraded / Graded | Derecesiz / Derecelendirilmiş |
| `cond.NM` … `cond.DMG` | Near Mint, Lightly Played, Moderately Played, Heavily Played, Damaged | Near Mint (kusursuza yakın), Az oynanmış, Orta oynanmış, Çok oynanmış, Hasarlı |
| `own.grader` / `own.grade` / `own.cert` | Grading company / Grade / Cert number | Derecelendirme şirketi / Puan / Sertifika no. |
| `own.paid` | Price paid (each) | Alış fiyatı (adet başı) |
| `own.date` / `own.dateUnknown` | Date bought / Don't know | Alış tarihi / Bilmiyorum |
| `own.myValue` | My value (optional) | Kendi değerim (isteğe bağlı) |
| `own.note` | Note | Not |
| `own.save` / `own.edit` / `own.remove` | Save / Edit / Remove | Kaydet / Düzenle / Çıkar |
| `own.copies` | Your copies | Sendeki kopyalar |
| `undo.added` / `undo.removed` | Added {name}. / Removed {name}. | {name} eklendi. / {name} çıkarıldı. |
| `undo` | Undo | Geri al |
| `sum.value` / `sum.paid` / `sum.gain` | Total value / Paid / Gain/loss | Toplam değer / Ödenen / Kâr/zarar |
| `sum.unpriced` | {n} without a price (not counted) | Fiyatı olmayan {n} kart (hesaba katılmadı) |
| `sum.raw` | {n} graded at raw price | {n} derecelendirilmiş kart derecesiz fiyatla |
| `sum.inLira` | Show in ₺ | ₺ olarak göster |
| `shelf.breakdown` / `shelf.history` / `shelf.backup` | Breakdown / Value over time / Backup & sync | Dağılım / Zaman içinde değer / Yedek ve eşitleme |
| `by.set` / `by.lang` / `by.pokemon` | By set / By language / By Pokémon | Sete göre / Dile göre / Pokémon’a göre |
| `movers.title` / `movers.wait` | Top movers / Movers show after a week of prices. | En çok değişenler / Değişimler bir haftalık fiyattan sonra görünür. |
| `collect.mode` | Mark cards I own | Sahip olduklarımı işaretle |
| `progress` | You own {n} of {total} printings | {total} baskının {n} tanesi sende |
| `filter.owned` / `filter.missing` | Owned / Missing | Sendekiler / Eksikler |
| `backup.download` / `backup.load` / `backup.last` | Download backup / Load a backup / Last backup {date} | Yedeği indir / Yedek yükle / Son yedek: {date} |
| `backup.merge` / `backup.replace` | Merge / Replace | Birleştir / Değiştir |
| `sync.title` | Sync with GitHub | GitHub ile eşitle |
| `unmatched.title` / `unmatched.find` | Unmatched cards / Find its printing | Eşleşmeyen kartlar / Baskısını bul |
| `store.volatile` | This window won't keep your binder. Download a backup before you close it. | Bu pencere klasörünü saklamayacak. Kapatmadan önce yedeği indir. |

Number input accepts both `1,250.50` and `1.250,50`, reading the decimal
mark from the site language. Money keeps the current formatting:
`formatUsd()` in en-US, lira with `num()` in tr-TR.

### 6.2 Phones

- The binder already shows one page per view on phones.
- On phones the summary card shrinks to a strip (total, gain, and a caret)
  and expands on tap.
- The slip opens inside the card file, which on phones sits under the card,
  and scrolls into view.
- Number fields use `inputmode="decimal"`; the date uses the native picker.
- Tap targets are at least 44 px: the quantity stepper, condition chips and
  the copies' Edit and Remove.
- Collect mode uses the whole pocket as the target. Long press stays free
  for the tilt.
- The undo strip sits above the bottom safe area (`env(safe-area-inset-bottom)`).
- The shelf and the chart take the full width. Breakdown rows wrap their
  name above the bar.
- iPhone Safari's 7-day storage rule is the main phone risk. The backup
  reminder and, later, sync cover it. Also say on the Backup panel that
  adding the site to the home screen keeps its storage.

### 6.3 Phases

Each phase can be published by itself. Before each publish:
1. run both test suites;
2. check it on the local server (`start.cmd`, http://127.0.0.1:8000/) in
   English and Turkish, at phone width (375 px), with reduced motion, with
   the keyboard only, and in dark mode;
3. **ask you**;
4. publish through `cache/pages-repo` and the gh CLI. Never run
   `search/publish.sh` on this PC.

**Phase 0: groundwork (nothing visible)**
- Move `bestAmount()`, `pickPriceRow()` and `applyPriceToCard()` into
  `search/price-pick.js`, written in the `card-tilt.js` style so node tests
  can require it. `app.js` calls it instead. Golden tests on saved price
  payloads (such as product 45123's rows) prove the stickers come out the
  same as today.
- Give every card object its Pokémon key and number (`card.species`,
  `card.speciesNo`). `withDetails()`, `resolveMarketLink()`, `releaseHtml()`
  and the stage colour read them instead of `current.meta`.
- Add `search/collection-core.js`. It is pure logic with no DOM: validate a
  copy, merge collections, the matching rules from §5, valuation, totals,
  breakdowns, movers, file import and export with migration. Plus
  `tests/collection-core.test.js`.
- Add the new files to `copy_app()` in `build_index.py`, to the copy and
  `git add` lines of `search/publish.sh`, and to a Python test that checks
  both lists.
- **The card bots:** before Phase 1 goes live, change the external weekly
  job so it publishes `data/` only, or copies the new files too. Otherwise
  the Monday run puts back an older `index.html` and `app.js` and the
  feature disappears. The copies saved in browsers are safe either way,
  because the old app never touches IndexedDB.

**Phase 1: save cards**
- `search/collection-store.js`: IndexedDB with the in-memory fallback,
  `persist()`, and undo.
- The "In my binder" section and slip in the card file (§1.2), with edit,
  remove and undo (§1.4).
- The owned tick and `×n` on pockets in every Pokémon's binder. Matching by
  id and by signature (§1.5). Reconciliation runs automatically when a
  binder opens (§5, steps 1–4).
- The top-bar link opens a small Backup panel for now: count, **Download
  backup**, **Load a backup**, CSV.
- Tests: the store against an in-memory backend (same interface), slip
  validation (quantity limits, grades, decimal parsing in both languages),
  import of bad files (wrong format, huge numbers, script in names, foreign
  image hosts), the export/import round trip, and the reconcile fixtures.

**Phase 2: My binder**
- The `#my-binder` view (§3): the cover print of your Pokémon, the binder of
  owned cards, language tabs, sort, the Sets, Variants and Pokémon pickers,
  the chips.
- The summary card: total value, paid, gain/loss, counts, unpriced, graded
  at raw price, price time, backup reminder.
- The "Unmatched cards" page and **Find its printing** (§5, step 5).
- Prices cached in IndexedDB.
- Tests: totals (value × qty, my value overrides, unpriced not counted,
  gain only over copies with a price paid, currency conversion with a
  stored rate), sort orders, and the Pokémon picker counts under the other
  filters (like the existing pickers).

**Phase 3: quick add and progress**
- Collect mode (§1.3), the master-set progress line, and the Owned and
  Missing chips.
- Tests: toggle and undo, the protected-copy rule, progress under language
  filters, and the tag-team duplicate showing as owned in both binders.

**Phase 4: the numbers**
- **4a.** The Breakdown shelf: by set, language and Pokémon, with filter on
  click.
- **4b.** Daily browser snapshots and the Value over time chart, with the
  cost line from day one.
- **4c.** Top movers (7 and 30 days).
- Tests: breakdowns add up to the total, one snapshot per day (the second
  visit updates it), changed-prices-only storage, a chart series where copies
  count from their date, movers ranking and the 7-day wait.

**Phase 5: sync (D)**
- A *Backup & sync* panel: repo name, token field, "Remember on this
  device", **Sync now**, and the last sync time.
- Steps for making the fine-grained token: only the one repo, Contents read
  and write, 1-year expiry.
- The 5-second delayed save, the `sha` conflict retry and merge, and a clear
  status: "Synced 14:05", "Offline, will sync later", "Token expired".
- **5b (optional).** The daily GitHub Action in the sync repo writes
  `history/YYYY-MM.json`. The chart and movers use it when it's there.
- Tests: merge (edits on two devices, delete against edit, tombstones), the
  409 retry against a fake GitHub, and the token never appearing in any URL
  or export file.

**Later, if wanted:** a wishlist, CSV import, a read-only link to share your
binder, a hosted backend (E) for visitors without GitHub.

---

## 7. Decisions for you

The first four shape the build. The rest are smaller and have safe defaults.

| # | Decision | Options | Recommendation |
|---|---|---|---|
| 1 | **Who gets the feature** | just you, or every visitor | **Every visitor.** It's local and private by default, and sync is opt-in. It costs nothing extra and needs no accounts. |
| 2 | **Where the collection lives** | A, A+B, C, D, E (§2.1) | **A + B now, D in Phase 5, not E.** Free and private, and with D nothing is ever lost. |
| 3 | **What to call it** | "My binder" / "Klasörüm" or "My collection" / "Koleksiyonum" | **"My binder"** in the nav and title, which fits the site's binder language. Say "collection" in sentences. |
| 4 | **Currency for paid and gain** | USD only; USD with a ₺ toggle; ₺ only | **USD first with ≈ ₺, plus a "Show in ₺" toggle.** Paid prices can be entered in ₺, $ or €, converted at the purchase date's rate. |
| 5 | **Graded cards' value** | raw price, labelled; left out of the total; manual only | **Raw price, labelled "raw price", with an optional "my value".** It errs low rather than guessing high. |
| 6 | **Condition and value** | store only; discount LP/MP/HP | **Store only.** There's no price data per condition. |
| 7 | **Adding from a pocket** | collect mode; a "+" corner on hover | **Collect mode.** It works on phones and keyboards and doesn't fight the tilt. |
| 8 | **Pockets** | one per printing with `×n`; one per copy | **One per printing**, copies stacked. |
| 9 | **Price history** | browser snapshots; plus the daily Action | **Browser snapshots in Phase 4, the Action with sync in Phase 5.** |
| 10 | **Owned marks and master-set progress in every Pokémon's binder** | yes or no | **Yes** (Phase 3). It's the most useful extra for a master-set collector. |
| 11 | **Sync repo** | name and visibility | **A new private repo, e.g. `kcglr/pullfolio-collection`**, with a fine-grained token for that repo only. |
| 12 | **Wishlist** | now or later | **Later.** Keep v1 to what you own. |
| 13 | **The card bots** | publish data only; add the new files to its list | **Publish data only.** It has to be settled before Phase 1 goes live (Phase 0). |

---

## 8. Files this will touch (for later)

- **New:**
  - `search/price-pick.js`;
  - `search/collection-core.js`;
  - `search/collection-store.js`;
  - `search/collection.js` (the UI: slip, My binder, shelf panels);
  - `tests/price-pick.test.js`;
  - `tests/collection-core.test.js`;
  - reconcile fixtures under `tests/fixtures/`.
- **Changed:**
  - `search/app.js`: per-card Pokémon key, hooks for the "In my binder"
    section, the route;
  - `search/binder.js`: the `×n`, tick and slab badges in `pocketHtml()` and
    `refresh()`, and the collect-mode tap;
  - `search/index.html`: the nav link, the sheet section, script tags with
    `?v=`;
  - `search/theme.css`;
  - `search/i18n.js`;
  - `search/build_index.py` and `search/publish.sh` (file lists);
  - `docs/PULLFOLIO.md`: a short section once Phase 1 ships.

## 9. What was built (Phases 0–2)

Built on 2026-11-16 and published the same day as release r8.

**Files**
- New: `search/collection-core.js` (logic, no DOM), `search/collection-store.js`
  (IndexedDB), `search/collection.js` (the card-file section, the slip, the undo
  strip, backups, the summary card), `tests/collection-core.test.js`.
- `search/price-pick.js` came first (Phase 0) and `app.js` now prices cards
  through it.
- Changed: `app.js` (the `#my-binder` view and route, Pokémon picker, value,
  gain, added and No. sorts, catalog matching), `binder.js` (tick, `×n` and
  slab badges), `index.html` (top-bar link, sheet section, scripts; app.js
  `?v=30`), `theme.css`, `i18n.js` (English and Turkish), and the file lists in
  `local_server.py`, `build_index.py` and `publish.sh`. A test in
  `tests/test_local.py` checks that every script and stylesheet the page loads
  is in all three lists.

**Where it differs from the plan**
- Storage (§2.3): one IndexedDB store, `kv`, holding two records:
  `collection` (the whole file from §2.4, with its `removed` tombstones,
  catalog stamp and settings) and `prices` (the last payloads and their time).
  The collection is small, so one record keeps saves and tab sync simple.
  Saves wait 250 ms and are flushed when the page is hidden. Other tabs reload
  through a `BroadcastChannel`.
- Phase 1's separate Backup panel was skipped. The top-bar link opens My
  binder straight away; its summary card (or the empty binder) has **Download
  backup**, **Load a backup** and **CSV**.
- In My binder every pocket is yours, so pockets show only `×n` (two or more
  copies) and a slab label, not the tick.
- A card that disappears from the catalog sorts last and says so in its card
  file and in the summary. The "Unmatched cards" page and **Find its
  printing** (§5, step 5) are **not built yet**.
- While a card is pulled out of My binder, changes wait until it is put back,
  so its pocket doesn't move under it.

**Tested**
- 13 core tests (snapshots, cleaning, signatures, edit/remove/undo, merge,
  reconcile and its ambiguous cases, totals, amount parsing, currency
  conversion, backup files, CSV), plus the 7 price-pick tests and the whole
  Python suite (60 tests).
- By hand in the local preview: add (raw and graded, paid in USD and in lira at
  the purchase-date rate), edit, remove and undo, the pocket badges, My binder
  with saved and live prices, the value sort, the Pokémon picker, re-filing after
  a card goes back, the empty binder, the catalog stamp, CSV, Turkish, and 375 px
  width with no sideways scroll. No console errors.
- **Not yet checked:** the store has no automated tests, and these checks
  weren't done: loading a backup file through the file picker, keyboard only,
  reduced motion, Safari and Firefox. Light mode was only glanced at (top
  bar and empty binder); the rest was checked in dark mode.

**Before publishing**
- The weekly card bots must publish `data/` only (or copy the four new
  scripts too). Otherwise the next Monday run puts back an older `index.html`
  and `app.js`, and the feature disappears (§6.3, Phase 0).
  - Done 2026-11-16: the old job was retired (its token revoked). The new
    weekly job, `.github/workflows/catalog.yml`, publishes `data/`,
    `links/` and `details/` only.
  - See "Scheduled publisher follow-up" in `docs/PULLFOLIO.md`.
- Ask first; publish through `cache/pages-repo` with the gh CLI, never
  `search/publish.sh` on this PC.

## 10. What was built (Phase 3)

Built on 2026-11-17 and published the same day as release r9.

**Files**
- `search/collection-core.js`: `isBare()`, `tapAction()`, `quickCopy()` and
  `progress()`, with no DOM, so they're tested like the rest.
- `search/app.js` (`?v=31`): the three chips, the tap in collect mode
  (`pickPocket()` and `collectTap()`), the Owned and Missing filter in
  `passes()`, and the progress line (`renderProgress()`).
- `search/binder.js` (`?v=14`): `aria-pressed` on pockets while marking.
- `search/collection.js` (`?v=2`): the undo strip's button can carry another
  label ("Pull it out").
- `search/i18n.js` (`?v=11`): 8 new keys in English and Turkish.
- `search/theme.css` (`?v=24`): the chip, the grey pockets and the progress bar.
- `search/index.html`: the new version numbers. `collection-core.js` is now
  `?v=2`.

**How it works**
- In each Pokémon's binder the toolbar has **Mark cards I own**, then
  **Owned** and **Missing**, then "Hide reverse holo" where it applies.
- **Mark cards I own:**
  - While it's on, the chip turns sticker yellow, and pockets you don't own
    go grey so the page reads as a checklist.
  - A tap adds one ungraded Near Mint copy, filed under the binder it was
    tapped in. A second tap takes it back. Both show the undo strip with the
    printing, e.g. "Added Vaporeon · Jungle 12/64 · Holo to your binder."
  - Enter and Space do the same on a focused pocket, which then carries
    `aria-pressed`.
- **Owned** and **Missing** filter the binder, one at a time. A second press
  clears it. A card marked while Missing is on stays in its pocket until the
  binder is next filtered, so the page doesn't jump.
- **The progress line:** "You own 62 of 180 printings (34%)" in the header,
  with a bar in the Pokémon's colour.
  - It counts the printings shown under the other filters (languages,
    set, variant, reverse holos), so with ENG ticked it's the English set.
  - It shows once you own any of them, or while marking.
  - The percentage is at least 1 once you own any, and 100 only for a
    full set.

**Where it differs from the plan**
- **Collect mode isn't remembered between visits.** It stays on as you go
  from one Pokémon's binder to the next, and a reload turns it off. That way
  a later visit can't mark a card you only meant to look at.
- **More is protected from a tap than the plan said.** A tap removes only a
  single copy that has nothing typed in. That means quantity 1, ungraded Near
  Mint, and no price paid, date, own value or note.
  - Anything else is kept, and the strip says why.
  - "This card has details, so a tap won't remove it", or "You have 3
    copies, so a tap won't remove them".
  - The strip's button **Pull it out** opens the card to edit it.
- **The grey pockets** while marking weren't in the plan.
- **None of this appears in My binder**, where every card is already yours.

**Tested**
- 4 new core tests (17 in all):
  - tap, tap again and undo both ways;
  - every kind of protected copy, and several copies;
  - progress with and without a language filter, including the 1% and 100%
    edges;
  - a tag-team card marked in Rowlet's binder showing as owned in
    Exeggutor's, counted once, and unmarked from there.
- The whole Python suite passes (60).
- By hand in the local preview, on Vaporeon's binder:
  - marking, unmarking and undo;
  - a copy with a price kept, and "Pull it out" opening it;
  - Owned and Missing, and marking under Missing (the page didn't move);
  - progress with ENG ticked;
  - Enter and Space on a focused pocket;
  - Turkish, and 375 px width with no sideways scroll;
  - My binder unchanged.
  - No console errors.
- **Not checked:**
  - reduced motion (nothing new animates);
  - Safari and Firefox;
  - light mode.

**Before publishing**
- Pull `cache/pages-repo` first, because the weekly catalog job adds
  commits.
- Ask first, then copy the changed files in and push with the gh CLI.

## 11. What was built (Phase 4)

Built on 2026-11-17 and published the same day as release r10 (site commit
`9a75d14`, source `e4fe27f`).

**Files**
- `search/collection-core.js` (`?v=3`), all without the DOM, so it's tested
  like the rest:
  - `breakdown()` by set, language or Pokémon;
  - the price history: `cleanHistory()`, `recordDay()`, `mergeHistory()`,
    `pricesOn()` and `shiftDay()`;
  - the chart and movers: `valueSeries()`, `firstDay()` and `movers()`;
  - backups: `exportDoc()` writes the history, and `parseFile()` reads it
    back.
- `search/collection-store.js` (`?v=2`): `readHistory()` and
  `writeHistory()`, under the key `history` in the same IndexedDB store.
- `search/collection.js` (`?v=3`): the three panels on the summary card, the
  day's record, and the history in backups.
- `search/app.js` (`?v=32`): records the day's prices once fresh prices
  load, and `filterMineTo()` for a Breakdown row.
- `search/i18n.js` (`?v=12`): 25 new keys in English and Turkish.
- `search/theme.css` (`?v=25`): the panels, rows and bars, the chart and the
  movers.
- `search/index.html`: the new version numbers.

**How it works**
- The summary card has three buttons under the totals: **Breakdown**,
  **Value over time** and **Top movers**.
  - One opens at a time, and pressing it again closes it.
  - Escape closes it too, and focus goes back to the button.
- **Breakdown (4a):**
  - By set, by language or by Pokémon.
  - Each row has the name, cards, value, share and a bar. The biggest is
    red, the rest sticker yellow.
  - Sets are grouped under ENG, JP and CN headings.
  - A click filters My binder to that set, language or Pokémon (the same as
    the pickers), closes the panel and scrolls to the binder.
  - Cards without a price count in their row's cards, show "—" when a whole
    row has none, and are listed under it: "2 without a price (not
    counted)".
- **The daily record (4b):**
  - When My binder's prices load fresh, the day's price per card you own is
    saved with the day's USD/TRY rate.
  - One record per day (Istanbul date). A second visit the same day updates
    it.
  - Only prices that changed since the record before are stored.
  - Cached prices from an earlier day are never recorded as today's.
- **Value over time (4b):**
  - A step chart: value in sticker yellow on ink, what you paid as a cream
    dashed line, on the 4 px grid.
  - Ranges: 30 days, 90 days (the default), 1 year and All.
  - Each day counts the copies owned by then (date bought, else date added)
    at that day's prices, so adding cards steps both lines up together.
  - A copy with your own value counts at that value.
  - The paid line is there from day one. The value line starts with the
    first record.
  - Today has a day-wide slot, so the last step isn't a spike on the edge.
  - Screen readers get a one-line summary: "On 17 Nov 2026: value $47.91,
    paid $13."
- **Top movers (4c):**
  - 7 days (the default) or 30 days.
  - Each card's price now is compared with the newest record at least that
    old.
  - Ranked by change × quantity: up to 5 risers and 5 fallers, each with a
    thumbnail, name, set, old → new and the change in $ and %.
  - Until a record is old enough it says so, with the date records began:
    "Movers show after a week of prices. Prices saved since 25 Oct 2026."

**Where it differs from the plan**
- **The chart and movers are in US dollars only.**
  - The ₺ toggle changes the Breakdown. It doesn't change the chart or the
    movers.
  - Each record keeps the day's rate, so a lira chart can be added later.
- **Backups carry the history.**
  - Download backup includes it.
  - Load backup merges it with this browser's history, whether you pick
    Merge or Replace. On a day both have, this browser's prices win.
  - The CSV doesn't include it.
- **Top movers has its own button** next to the other two, rather than
  living inside Value over time.
- **Cards you've removed drop out of the past too.** The chart is drawn from
  the cards you own now.
- **Not built:** the "Graded only" and "No price" chips, and the clickable
  "16 without a price" link (§4.6). These are small and can follow.

**Tested**
- 5 new core tests (22 in all):
  - the breakdowns add up to the total;
  - the price history: one record per day, changed prices only, the second
    visit, partial visits and bad input;
  - the value and paid series, with copies counted from their date;
  - movers: the week's wait and the ranking;
  - the history in backups, and the merge.
- The whole Python suite passes (60).
- By hand in the local preview, with 7 test copies and three past days
  seeded into the history:
  - today's record saved once prices loaded;
  - the Breakdown adds up (ENG $36.91 + JP $11 = $47.91);
  - Breakdown rows filter the binder;
  - the chart's steps and paid line;
  - Top movers for 7 days, and the wait message for 30;
  - focus back on the button after a choice or Escape;
  - Turkish;
  - 375 px width with no sideways scroll;
  - light mode;
  - no console errors.
  - The test copies and history were removed afterwards.
- **Not checked:**
  - Safari and Firefox;
  - a real collection over many days. The days before today were seeded by
    hand.

**Before publishing**
- Pull `cache/pages-repo` first, because the weekly catalog job adds
  commits.
- Ask first, then copy the changed files in and push with the gh CLI.

## 12. What was built (after Phase 4)

Built on 2026-11-17 and published the same day as release r11. These are
the leftovers from §3, §4.6 and §5 (step 5).

**Files**
- `search/collection-core.js` (`?v=4`): `relink()`, the fields that point
  an unmatched copy at the card you picked, plus the fields that undo it.
- `search/app.js` (`?v=33`):
  - My binder's three chips and their filters;
  - the toolbar count in printings;
  - the card file's no-price note;
  - "Find its printing": `startRelink()`, the strip and `relinkTap()`.
- `search/collection.js` (`?v=4`):
  - the summary's notes as buttons;
  - **Set my value** and **Find its printing** in the card file.
- `search/i18n.js` (`?v=13`): 11 new keys in English and Turkish.
- `search/theme.css` (`?v=26`): the strip and the note links.
- `search/index.html`: the new version numbers.

**How it works**
- **My binder's toolbar** has chips:
  - **Graded only**, shown when you have a graded copy.
  - **No price**: cards that have neither a market price nor your own
    value.
  - **Not in the catalog**, shown while any card is unmatched.
  - Chips can be combined.
  - The count says "4 printings", because a pocket is a printing. The
    summary counts copies ("5 cards").
- **The summary's notes are links:**
  - "2 without a price (not counted)" turns on **No price**.
  - "1 graded at raw price" turns on **Graded only**.
  - "1 not in the latest catalog" turns on **Not in the catalog**.
  - Each clears the other filters and scrolls to the binder, like a
    Breakdown row.
- **The card file says why there's no price:**
  - With no TCGplayer product: "TCGplayer doesn't list this printing, so it
    has no market price."
  - Otherwise: "TCGplayer has no price for this printing yet."
- **Set my value:** a copy you own with no price shows "There's no market
  price for this card, so it isn't counted in your total. **Set my value**".
  The button opens the edit form with the My value field open and focused.
- **Find its printing** (§5, step 5), on a card that isn't in the catalog:
  - It opens the Pokémon's binder, found by Dex number if its name changed.
  - A sticker strip says "Pick the printing for your Vaporeon (Lost Promo
    99, Holo). The next card you tap becomes it." It has a Cancel button.
  - The tap points the copy at that card. The old id is kept in `moved`.
    Quantity, condition, price paid, dates and note stay as they were.
  - The undo strip says "Your Vaporeon (Lost Promo 99, Holo) is now
    Vaporeon · Terastal Gathering 035/187 · Holo." with Undo.
  - Going to My binder cancels it.

**Where it differs from the plan**
- **Unmatched cards have no divider page** at the end of My binder. The
  **Not in the catalog** chip (and the summary's note) shows them instead,
  without changing how the binder lays out pages.
- **The strip stays from binder to binder** until a pick or Cancel. If the
  card was filed under the wrong Pokémon, you can search for the right one.

**Tested**
- 1 new core test (23 in all): relink, undo, and picking the same card.
- The whole Python suite passes (60).
- By hand in the local preview, with a graded copy, a Chinese card without a
  product and an unmatched copy:
  - each chip, and two at once;
  - each note link;
  - the no-product note;
  - Set my value, which takes the card out of "without a price";
  - Find its printing: the strip, a pick, Undo and Cancel;
  - Turkish;
  - 375 px width;
  - no console errors.
  - The two 404s were the local server's price lookups for the made-up test
    card.
- The test cards were removed afterwards.

## 13. What was built (Phase 5: sync)

Built on 2026-11-17 and published the same day as release r12 (site commit
`020d28c`, source `9bcac1f`).

**Files**
- `search/collection-sync.js` (new, `?v=1`), with no DOM, so it's tested with
  a stand-in for GitHub:
  - `parseRepo()` takes `owner/name` or the repo's github.com address;
    `cleanToken()` checks a token's shape;
  - `Client`: `check()` (the repo exists, is private and is writable),
    `read()` and `write()` of `collection.json` through the contents API;
  - `run()`: one sync (read, merge, write if the repo is behind, start over
    on a conflict);
  - `fileText()`: the file, one entry per line, so the repo's history shows
    which cards changed.
- `search/collection-core.js` (`?v=5`):
  - **Replace** now leaves a tombstone for each entry it drops, so the next
    sync doesn't bring them back;
  - an entry without a usable `uid` (a hand-edited file) gets the same uid
    every time the file is read, so syncing it twice doesn't add it twice.
- `search/collection.js` (`?v=5`): the sync panel, the timers, and the
  status in the summary card's tools row.
- `search/i18n.js` (`?v=14`): 34 new keys in English and Turkish.
- `search/theme.css` (`?v=27`): the panel.
- `search/index.html`, `local_server.py`, `search/build_index.py` and
  `search/publish.sh` list the new file.

**How it works**
- **Sync with GitHub** is a chip in the summary card's tools row, and under
  the empty binder's help. It opens a panel with three steps:
  1. Make a private repo, for example `pullfolio-binder` (with a link).
  2. Make a fine-grained token for only that repo: Contents read and write,
     1-year expiry (with a link).
  3. Paste both here.
- **Connect** checks the repo first:
  - a repo that isn't private is refused ("Make it private first");
  - a token that can't write to it says so;
  - a refused token says it may have expired.
- **The first sync** merges the repo's binder into this browser's, then
  writes the result back. A toast says "2 cards came from
  kcglr/pullfolio-binder."
- **After that:**
  - a change goes out 5 seconds after the last one, or at once when the tab
    is hidden;
  - opening the site syncs;
  - **Sync now** reads the repo, and writes only if it's behind;
  - the status says "Synced 14:05", "Syncing…" or what went wrong;
  - offline, rate limits and GitHub errors are retried after 2 minutes, and
    coming back online syncs at once.
- **The merge** is the backup merge (§2.4): per entry the newer `updated`
  wins, removals win over older edits, and this browser's settings win.
- **Conflicts:** writes carry the file's `sha`. If another device saved in
  between, the sync reads again, merges and writes, up to 4 tries.
- **The token** is kept in `localStorage` under `pullfolio.sync`, or in
  `sessionStorage` with "Remember on this device" unticked. It's sent only
  to `api.github.com`, in the `Authorization` header. It's never in a URL,
  a backup or `collection.json`. **Disconnect** forgets it here; the cards
  stay in the browser and in the repo.
- Each save is a commit, "Pullfolio: 212 cards". "See every version" links
  to the repo's commits, where any earlier file can be brought back.
- While sync is working, the 14-day backup reminder stays quiet.

**Where it differs from the plan**
- **The price history travels inside `collection.json`**, the same way a
  backup carries it. Every device's daily snapshots end up on every device;
  on a day both recorded, each browser keeps its own prices.
- **Public repos are refused.** The plan only said "private repo".
- **5b, the daily Action, isn't built.** The prices come from
  `pokecottage-prices.hello-cfb.workers.dev`, a service this site borrows.
  A daily job from GitHub's servers would be a new kind of traffic to it,
  so that's a choice for you. With the history now synced, the only gap is
  days when no device opens the site. **Since 2026-11-17 (not live yet):**
  the site's own daily price files (`prices.yml`) replace that service, so
  a daily snapshot Action no longer touches anyone else's server.
- The plan's *Backup & sync* panel is two pieces: backups stay as they were,
  and sync has its own chip.

**Tested**
- `tests/collection-sync.test.js` (6 tests), against a stand-in for GitHub:
  - repo names and token shapes;
  - the file round trip, with Turkish text and an emoji;
  - the first sync, and a second one that writes nothing;
  - two devices adding and removing, with prices travelling too;
  - a third device saving in the middle of a write (the 409 retry);
  - each error, a file that isn't a binder (nothing changes), and the token
    never appearing in a URL or the file.
- 2 new core tests (26 in all): Replace's tombstones, and stable uids for
  entries without one.
- The whole Python suite passes.
- A 30-step browser check in a fresh headless Chrome, with every
  `api.github.com` request answered by a stand-in, so nothing left the
  machine:
  - a repo typed wrong (no request made), a public repo;
  - connect: 2 cards and a price day came in, the toast, the saved setting;
  - a new card going out after 5 seconds, "Pullfolio: 3 cards";
  - Sync now reading only; another device's card arriving;
  - the save on hiding the tab; the sync on opening the site;
  - offline and back online;
  - Turkish, and 375 px with no sideways scroll;
  - Disconnect (token gone, cards kept, nothing sent after);
  - "Remember" unticked (session only);
  - no console errors.
- **Not tested against the real GitHub**, since that needs your token. The
  first real connect is the check.

## 14. What was built (market price history)

Built on 2026-11-17 and published the same day as release r13 (site
6807374, source 48ef562), then r13.1 (site 298506e, source 7eb5a73) with
market prices only, both with the history files from the build on this PC. The weekly catalog Action keeps
them up to date from then on.

**What you asked for**
- Value over time shows what the cards you have now were worth each week,
  from their market prices, since the cards were first priced. It no longer
  waits for the days you open My binder.
- Top movers compare with the market price a week, 30 days or a year back,
  ready at once.
- The pulled-out card in My binder wears its own Pokémon's colours and
  sprite. Before, it kept the page's theme (Charizard's, in the screenshot).

**Where the prices come from**
- The price service has only today's prices, and TCGplayer's own API is
  closed (403). TCGCSV keeps a 7z archive of every TCGplayer price for each
  day since **2024-02-08**, so nothing older exists anywhere free. Charts
  start on 2024-02-12 at the earliest.
- `search/build_history.py` takes one day a week (Mondays; the day before
  stands in if a Monday is missing), keeps the Pokémon categories (3 and 85),
  and writes `history/<key>.json` per Pokémon:
  `{"v":1,"start":"2024-02-12","step":7,"n":145,"s":{"<pid>|<subtype>":[first week, cents|null, ...]}}`,
  one series per line, so each week's update is a small diff.
- Only TCGplayer's **market price** (from sales) is kept. r13 also took
  the mid price when a week had no market price, and a single listing then
  showed as the price: $989.99 for a new Gengar in its first week, $100,000
  for a Base Set Charizard. Found in the live check and fixed the same day
  (r13.1); the weekly cache is versioned, so those days were read again.
  The card file adds today's price to its chart only when it's a market
  price too.
- Each Monday's prices are cached in `cache/tcgcsv-history/` (gzipped), so a
  re-run downloads only the new week. The first run downloads about 146
  archives (about 450 MB).
- The weekly catalog Action builds them (after the catalog, with
  `continue-on-error`, so a failure never holds the catalog back), keeps the
  cache with `actions/cache`, and publishes `history/` next to `data/`.
- Extracting needs the `7z` command (the Action installs p7zip if it's
  missing; on Windows it's found in `C:\Program Files-Zip`) or the
  `py7zr` package. Only the two Pokémon categories are unpacked (3 s a day
  instead of 10 s, with the same prices); if that pattern ever matches
  nothing, the whole archive is. A day whose archive has no Pokémon prices
  isn't kept: the day before stands in, and a later run tries it again.

**In the site**
- `search/price-history.js` (PullfolioHistory): checks a file, dates its
  weeks, picks the card's series (the subtype it's priced with today, else
  the price rule's pick on the latest prices), and loads each Pokémon's file
  once per page (a missing file is fine; a failed one is tried again).
- My binder merges those weekly prices under this browser's saved days (a
  day both have keeps this browser's), counts every copy you have now on
  every date (`opts.allAlong` in `valueSeries` and `firstDay`), and draws
  Paid as one flat line: all you paid for them. The range starts on All.
- The scale shows cents when it tops out under $10.
- The card file shows a "Price history" chart under the price for any
  printing with a history, ending on today's price, with a note on where the
  prices come from. It's the binder's chart, shorter.
- Until the files are published, everything falls back to what it did
  before.

**Tested**
- `tests/test_build_history.py` (7 tests): the Mondays, cents, reading only
  the Pokémon categories, series offsets and gaps, the file format, the
  stand-in day and the cache, unchanged files left alone, product ids per
  Pokémon.
- `tests/price-history.test.js` (5 tests) and 1 new core test.
- The whole suite: 68 tests pass.
- A browser check in a fresh headless Chrome on localhost, with made-up
  history files for 12 Gengar, Charizard and Pikachu cards (in the ignored
  `search/dist/history/`):
  - the chart from Feb 2024 and the 90-day range;
  - movers for 7, 30 and 365 days;
  - the Mega Gengar ex card file in Gengar's purple with its sprite, and a
    Charizard ex card file in Charizard's;
  - cents on the scale of a $3 card;
  - Turkish at 375 px, with no sideways scroll and no console errors.
- **The real build, on this PC with 7-Zip (2026-11-17):** 145 weeks
  (2024-02-12 to 2026-11-16, none missing), all 1,025 Pokémon. With
  market prices only (r13.1): 54,306 series, 24 MB of files (Pikachu's is
  the biggest, under 300 KB, about 80 KB gzipped), and 95.8% of the
  catalog's product ids (40,334 of 42,105) have a history; the rest have
  only ever been listed, never sold. The weekly cache is about 37 MB. The same browser check on the real
  files passed, with no console errors.
- **Found on the way, fixed in r13.3** (site 2e1f4ae, source 034ae22,
  from its own session): the price rule picked
  "1st Edition Holofoil" for Base Set Charizard "2nd Print (Shadowless)"
  (product 106999), because the variant name doesn't say Holo and the
  product has only 1st Edition and Unlimited rows. Today's price is a lone
  $100,000 listing instead of the $2,172 Unlimited market price. Since
  r13.1 the history has no series for that listing, so the chart follows
  the Unlimited market price. Since r13.3 a card that doesn't ask for 1st
  Edition or reverse holo takes any other priced row first, so it shows
  $2,172.24 (checked live); of 5,575 sampled cards, only this one changed.
- **Prices: only what TCGplayer itself shows, live as r13.4** (site
  f5c45ca, source 8d964d5, 2026-11-17). Checked against TCGplayer's own
  product pages: the feed's market price and its cheapest TCGplayer Direct
  listing match them to the cent, but its low and mid don't (the low is a
  day-old cheapest listing in any condition, and TCGplayer shows no mid).
  So the price sticker, the card file and My binder's totals now show the
  market price, else the cheapest Direct listing, else no price. The
  "Listed low–mid" line is gone; when a market price has a Direct listing
  beside it, the card file adds "Cheapest on TCGplayer Direct: $x" (Turkish
  too). The low and mid still help pick a printing's row. Of 5,296 sampled
  printings, 4,721 market prices didn't change, 1,359 gained the Direct
  line, and 247 (about 5%) lost the price they had, because they have no
  sales and no Direct listing; their card file says so and points to the
  other sites. Live check on Gengar's 167 printings: 136 market prices,
  31 without one, 43 with a Direct line, no console errors. A Direct
  listing can sit far above the market price (Legend Maker Gengar: $198.31
  market, $2,491.22 cheapest on Direct); that is what TCGplayer lists.
