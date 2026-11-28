# Pullfolio design and Collectr integration

The search site is called **Pullfolio** (it was CardDex until 2026-11-16; that
name belongs to another card site). The brand name lives in one place,
`BRAND` in `search/i18n.js`, plus the static fallbacks in `search/index.html`.

The public search app uses `search/theme.css` on top of the shared card styles.
Keep `theme.css`, `i18n.js`, `binder.js` and `assets/` alongside `index.html`
when publishing. `search/build_site.py` copies them next to the data. The Windows server serves the same files from `search/`.

## Brand and binder assets

No image generator was used for the logo or the favicon. The favicon and the
logo's card are hand-built pixel art, and the logo's wordmark is the site font
converted to outlines. The binder textures were generated on 2026-11-16 (Europe/Istanbul)
with Higgsfield MCP, model `gpt_image_2_6`, quality `high`, and processed
locally:

| File in `search/assets/` | Use | Source | Processing |
|---|---|---|---|
| `pullfolio-logo.svg` | header logo (252×56; 42 px tall on phones, 28 px under 330 px wide) and footer logo (126×28) | `design/logo-font/logo-4c.svg`, built by its `src/build.py` | pixel card on a 4 px grid beside the wordmark in Bricolage Grotesque 800, as outlines |
| `pullfolio-icon.svg` | favicon | `design/logo-pixel/icon-2.svg`, hand-built | 16×16 pixel grid, crisp edges |
| `binder-charcoal.webp` | binder fabric under the sprite print (`--fabric`) | Higgsfield `7fd6cf47-1021-4707-92ea-4fddf8e1c662` | black leather tile lifted to charcoal (×1.25 + 28), 512 px WebP, shown at 384 px |
| `binder-page.webp` | binder pages (`--page-paper`) | Higgsfield `ef931eda-b890-4c0b-b530-dbbc74c07bab` | mirrored 2×2, grain contrast raised 2.4× so it survives compression, 512 px WebP |

The first Higgsfield logo, the `pullfolio-logo.webp` sticker (job
`424b0321-fc05-48f9-8297-38c05d3d73bb`) and the `pullfolio-mark.svg` mark (job
`280cdaf8-0031-4aaa-ae66-000d164588f2`), was removed from the site and the
source on 2026-11-17 (still in the git history).

Its favicon (job `ca25f695-b732-43b1-9852-9964eba9b548`) was replaced by the
pixel icon and is kept as `design/archive/pullfolio-icon-higgsfield.svg`.

The binder is a zip-around binder printed with pixel sprites: PokeAPI's
Generation VII box icons (40×30, drawn 1:1 and crisp) in staggered rows.
Pokémon after #807 have no box icon, so their front sprite is shown smaller
instead. The rest is CSS in `theme.css`: a darker spine, a zipper (dotted teeth
on a dark tape) around the other three edges with its pull at the top left, and
a cream label with a notched pixel frame and a hard shadow. Only the logo uses
pixel lettering; the label text is in the site font (Bricolage Grotesque).

The front page is that binder, closed, with the search as its name label.
- **Idle:** every sprite on the cover is a different Pokémon. `COVER_CREW`
  is all 1,025 in a new random order on every visit, and `planCover()` gives
  each sprite its own Pokémon whenever there are enough to go round (the idle
  cover, or a broad search). A narrow search repeats its matches, but never
  next to themselves. The sprite flips are random too. (`PRINT_CREW`, 40
  random Pokémon, is only the fabric of a binder before its Pokémon is known.) Every sprite is an `<img>` laid out by `app.js` `layoutCover()`,
  so each one can be pointed at or clicked for its info card. Now and then one
  hops.
- **Label pocket:** the search label sits in a pocket sewn into the cover: a
  recessed window with a stitched edge, centred between the spine and the
  zipper. `layoutCover()` leaves out every sprite that would touch the pocket,
  so the print runs around it and nothing hides under the label. Under the
  label, the pocket's strip shows the Pokémon in play: its box icon, name,
  number and card count on a yellow chip, plus a ↵ key cap when Enter would
  open it. It also shows a hint when idle, "no match" in coral, and the binder
  opening with a blinking pixel.
- **Info card:** clicking a sprite opens a card about that Pokémon's trading
  cards, in the binder's own materials (cream card, notched ink frame). It
  shows no game stats.
  - **Contents:**
    - the Pokémon's in-game sprite on a plate, its number and name, and the
      year it first appeared on a card;
    - its first and newest card, each with a thumbnail, the set, the card
      number, the release date and the card's language;
    - a bar chart of printings per year, with the busiest year in red;
    - its card, printing and set counts and a chip per language (ENG, JP, CN);
    - a red button that opens its binder.
  - **Sprites:** Pokémon up to #649 use their animated Black and White battle
    sprite. Later Pokémon have no 2D battle sprite in their games, so they use
    PokeAPI's default front sprite, falling back to the box icon. `app.js`
    (`fitPortrait`) measures the drawn part of the first frame and scales the
    sprite so every Pokémon fills the plate about the same.
  - **Release dates:** the catalog gives most promo cards their set's start
    date (a 2023 Pokémon dated 2001 in "Unnumbered Promos"), so the dates and
    the chart leave out every set with "promo" in its name. They also leave
    out dates more than a year before the Pokémon's generation came out
    (`GEN_START`). If that leaves nothing, promos are used, then any dated
    card. The counts and language chips include every card.
  - **Placement:** on wide screens the card sits left of the binder, over the
    dimmed hero text. A yellow cable joins them: an ink edge, a lit edge, a
    hard shadow and a soft dark band so it reads over the busy print. It
    leaves the sprite from a square socket (`#dex-jack` in `index.html`) and
    ends in a plug pushed into the card's edge (`#dex-plug`: a boot, a body
    with two grip ridges, and prongs that tuck under the card). The plug turns
    with the cable, so it is drawn the same top and bottom. Pulses in the
    Pokémon's colour step along it from the sprite to the card. Sprites in
    the cover's edge columns are half hidden past its edge, so for them the
    socket sits at the edge, by the half that shows. The sprite hops, glows
    softly in its own colour (read from the sprite, as for the slider below;
    the glow sits low, under its feet) and is framed by pixel corner brackets
    that snap on and tick in and out. Where there is no room on the left (phones and
    tablets) it sits over the cover, under or above the sprite, and the page
    scrolls it into view.
  - **Motion:** the line draws out from the sprite, the card opens from the
    edge the line meets, and its rows and chart bars follow. Clicking another
    sprite slides the open card to its new place and swaps its contents.
  - **Closing:** ×, Escape, clicking elsewhere, clicking the same sprite again
    or typing in the search all close it.
  - **Data:** the card loads `data/<pokemon>.json`, the same file the binder
    uses, so opening the binder from the card needs no second download. While
    it loads, the card shows placeholder lines. If it fails, the card says
    the cards can't be loaded.
- **Typing:** an index card drops from the label with the matches: 6 rows
  (5 on phones), each with the Pokémon's box icon, its name with the untyped
  part in bold, and its number and card count. Matches that start with what was
  typed come first, the ones with the most cards on top, so "ch" lists
  Charizard, Charmander and Charmeleon. The print changes to the same Pokémon:
  sprites shrink away and the new ones pop in, in a ripple from the label.
  Typing a full name prints only that Pokémon. A name with no match greys the
  print out and the tag says so.
- **The list and the print are linked:** the yellow row is what Enter opens,
  and its sprites bob. The arrow keys loop through the rows. Pointing at a row,
  or at a sprite of a listed Pokémon, moves the yellow row there. The first
  Escape closes the card and leaves the choice on the pocket's strip, ArrowDown
  opens it again, and a second Escape clears the field. Leaving the field also
  closes the card.
- **Focus:** the label lifts off the cover and its magnifier and caret turn
  red. There is no browser ring and no line inside the label.
- **Picking** (Enter, the red button, a row, or the info card's button): every sprite turns
  into the chosen Pokémon and they all jump. The cover peeks open while the
  cards load, then the front page is put away and the open binder's cover
  swings open.
- **Accessibility:** the field is an ARIA combobox (list autocomplete) and the
  card is its listbox. The field keeps focus and points at the yellow row with
  `aria-activedescendant`.
- **Reduced motion:** the index card appears without dropping, the cover
  changes without the ripple, jumps or peeks, and the info card and its line
  appear and close at once, without the draw, the reveal or the slide. The
  chosen sprite's brackets and glow stay still, the light on the cable stops,
  and the slider's Pokémon doesn't hop.

On the open binder, `paintSpritePrint()` draws the same icons on a canvas tile
that is set as `--sprite-print`. In a Pokémon's binder the tile repeats only
that Pokémon, over the cover that swings open and the binder's edge. Each print
is the same every time, because the random order is seeded with the Pokémon's
number. "Find another Pokémon" above the title, or "Find a Pokémon" in the
top bar, goes back to the cover.

Small previews of the earlier attempts are kept in `design/archive/`. The
full-size files (`design/cover/`, `design/cover-90s/`) were removed on
2026-11-17 and are still in the git history:
- the red leather texture (job `e3783826-4673-4567-ae0e-7d9d052835fc`);
- a black leather and gold cover (jobs `c838348a-eb12-44b1-8bf3-c6deead007df` and `50f90a94-9749-4a46-9f81-feab686f02fa`);
- a glossy teal 90s vinyl cover with official artwork on it (jobs `3384ce07-399d-46be-bee9-25e8ea0396b7` and `2caaaaa9-b4d0-4bee-a310-f1015f98c972`, texture `f4cdac11-add3-446e-a3b9-a71a800f3e31`).

The Pokémon logo, the "Gotta catch 'em all!" slogan and the artwork of official
binders are The Pokémon Company's trademarks and art, so they are not generated
or imitated. The site only shows the card images and sprites it uses to identify
cards.

The prompts ask for no characters, game logos or Poké Balls; Pokémon card
artwork continues to use the existing catalog sources.

### Logo

The logo in use is option 4c from `design/logo-font/` (chosen 2026-11-16).
It is the small yellow and red pixel card from the earlier pixel logo, next to
"Pullfolio" in the site's own font. The letters are cream with a red extrusion
inside an ink outline. It is 252×56. The card's pixels sit on a 4 px grid, so
show the logo only at 56, 42 or 28 px tall, and don't rotate it. The favicon is
still the pixel card (`design/logo-pixel/icon-2.svg`, the same image as
`icon-4c.svg`).

`design/logo-pixel/` has the earlier all-pixel variants, each with a matching
favicon:
1. sticker yellow;
2. cream label (in use until 2026-11-16);
3. ink and gold.

`compare.png` shows the three at top-bar size on light and dark backgrounds.
To switch variants:
1. Copy `logo-N.svg` to `search/assets/pullfolio-logo.svg`.
2. Copy `icon-N.svg` to `search/assets/pullfolio-icon.svg`.
3. Raise the favicon's `?v=` in `index.html`.
4. For variant 1, which is 77 units wide, set the header and footer `<img>`
   widths to 308 and 154.

`design/logo-font/` has three more options with the wordmark set in the site's
font (Bricolage Grotesque 800, converted to outlines, so no font loads):
- 4a, an ink wordmark on a cream name label (184 px wide at 56 px tall);
- 4b, cream letters with a red extrusion inside an ink outline (208 px);
- 4c, the pixel card next to the 4b wordmark (252 px; in use).

Its `compare.png` sets them beside variant 2, and its README covers rebuilding
them and the font's SIL Open Font License. To switch to one, copy its logo and
icon in as for the pixel variants, and set the header and footer `<img>` widths
to its width at 56 and 28 px.

`design/logo-pixel/src/build.py` regenerates all of them. It needs Pillow, so
run it with the project venv. The 12 Higgsfield logo options rejected
earlier were in `design/logo-options/`, removed on 2026-11-17 (still in the
git history).

`pokemon-hero.webp` (job `a107f38e-1cdc-4d7a-b921-d4955649227d`) and
`pokeball.svg` belonged to the earlier design. Neither was used by the page,
so both were removed from the site and the source on 2026-11-17 (still in the
git history).

## Interface

Each Pokémon's printings are filed in a ring binder (`search/binder.js`):
turning pages, divider-tab language filters, price stickers, a pull-out
animation into the inspect view, and pointer/touch tilt there.

The language tabs on the binder's top edge filter by language. "All" shows
every card. Each language tab is a toggle with a tick box, so any mix can be
picked, for example English and Japanese without Chinese. Picking every
language, or unticking the last one, goes back to "All". The pick is saved in
the browser (`localStorage` key `pullfolio.langs`) and applied to the next
binder for the languages it has. If it has none of them, or exactly those, it
shows "All".

Above the binder are the sort menu, a variant button and the set field. The
button and the field open a shelf under the toolbar, an index card in the
card file's style, that pushes the binder down instead of covering it:

- **Sets:** clicking the field lists every set the Pokémon has a card in,
  grouped by language in binder-tab order, newest first, each with its year
  and card count. Typing narrows the list by set name (and still filters the
  binder by any text, such as a number). Enter or a click picks a set, which
  fills the field in sticker yellow and closes the shelf. The arrow keys move
  through the list without turning pages.
- **Variants:** the button shows only when the Pokémon has more than one
  variant. It lists them, most cards first, as tick boxes, so several can be
  picked. The button names the first one and "+n" for the rest.
- **Counts:** each list counts the cards left by the other filters (language
  tabs, hidden reverse holos, the other picker) and leaves out anything with
  no cards. A picked set stays listed so it can be cleared.
- **Updates:** the lists are worked out from the binder's loaded cards
  (`setOptions()` and `variantOptions()` in `app.js`) every time they show,
  so a catalog update changes them with no other step.

The shelf closes with ×, Escape, picking a set, or a click outside the
toolbar. Focus on the toolbar's fields is a sticker-yellow border, not the
browser's blue ring.

The page slider under the binder takes the Pokémon's own colour.
`paintPokemonTheme()` in `app.js` reads it from the Pokémon's box icon: the
most common hue, ignoring the outline, or grey and white for mostly grey
Pokémon, lightened to show on the dark page. It sets the colour as
`--poke-rgb`. The bar is one segment per spread (the dividers show when each
segment is at least 7 px wide). It fills in that colour up to and including
the open spread, so it is full on the last one. The thumb is
the Pokémon itself, cropped from its icon, scaled in whole pixel steps and
standing on the bar. It faces the way the pages last turned and hops on each
turn. Before the icon loads, a small cream knob stands in. The site is in
English and Turkish (`search/i18n.js`); the EN/TR switch is remembered per
browser, Turkish browsers start in Turkish, and `?lang=tr` or `?lang=en` picks a
language for a shared link. Reduced-motion preferences disable the cover's
sprite animations, the page turns, the pull-out, the tilt and smooth scrolling.

### The pulled-out card

Clicking a card pulls it out onto a stage lit in the Pokémon's colour
(`--poke-rgb`). Beside it is the card's file: a cream card with the notched ink
frame, the binder's Pokémon sitting on its top edge (the slider's sprite), and
a header tinted in the same colour. Its colours stay light in dark mode too.

- **Header:** a language tab in the binder-tab colours, the variant, the
  National Dex number and the card's name.
- **Price:** one price only, TCGplayer's (market, else the cheapest TCGplayer
  Direct listing), on a yellow sticker with the lira beside it and its
  subtype. Cards without one say so. Below it is a row of logo tiles,
  one per site: TCGplayer (product page or search), eBay (sold listings),
  PriceCharting and Cardmarket (the exact card once found, a search until
  then, "Finding the card…" while it looks), and Collectr when a link exists.
- **Card details:** set and series, number, release date, illustrator, the
  official rarity, the product a card was first found in, and the catalog's
  collector's note.

The card list and pictures come from PokéCottage's master sets
(`search/build_index.py`). The prices are our own, from TCGCSV's daily
archives. The details come from `search/build_details.py`, built from the
same PokéCottage downloads: the illustrator, series, the "found in" product
and the collector's note. There is one small file per Pokémon in
`search/dist/details/<key>.json`, and the site fetches it when that
Pokémon's binder opens.

For a few hours on 2026-11-17 (r14) the site ran on our own list from TCGdex
and TCGCSV. It went back to PokéCottage the same day, because Pullfolio stays
a non-commercial, friends-and-family project. The own list
(`search/build_catalog.py`) stays as a standby; docs/OWN-CATALOG-SWITCH.md
has both switches.

The site logos in `search/assets/markets/` are each company's own icon,
downloaded once from its own domain and kept at 64×64:

| File | Source |
| --- | --- |
| `tcgplayer.png` | `https://www.tcgplayer.com/favicon.ico` |
| `ebay.png` | `https://pages.ebay.com/favicon.ico` |
| `pricecharting.png` | `https://www.pricecharting.com/images/apple-touch-icon.png` |
| `cardmarket.png` | `https://static.cardmarket.com/img/favicon.ico` |
| `collectr.png` | `https://getcollectr.com/assets/webclip.png` |

They are used only to name the site each tile links to. `build_site.py`
copies the logos.

### Card backs

While a scan loads, its pocket shows the back printed on that card
(`cardBack()` in `app.js`, the `back-*` classes in `theme.css`):

- **English cards:** the English back.
- **Japanese cards from before Pokémon VS (19 July 2001):** the original
  "Pocket Monsters Card Game" back.
- **Later Japanese cards, and Chinese cards:** the current Japanese back. No
  Simplified Chinese back image was found, so Chinese cards borrow this one.

Until an image arrives, the drawn blue-and-gold back stays underneath. The
images live in `search/assets/backs/` as small WebP files, made from
Bulbagarden Archives scans:

| File | Source |
| --- | --- |
| `en.webp` | `https://archives.bulbagarden.net/media/upload/1/17/Cardback.jpg` |
| `jp.webp` | `https://archives.bulbagarden.net/media/upload/2/2a/TCG_Card_Back_Japanese.jpg` |
| `jp-old.webp` | `https://archives.bulbagarden.net/media/upload/1/11/JPCardback.jpg` |

They are The Pokémon Company's card art, used, like the card scans, only to
show the cards themselves. `build_site.py` and `local_server.py` include
them.

## Finish: motion, touch and type (r19)

One pass over the whole site on 2026-11-25. The look didn't change; how it
moves and answers did. The rules, for anything added later:

- **One set of curves and times.** `theme.css` starts with `--ease-out`
  (settles), `--ease-in-out` (goes from A to B), `--ease-spring` (a small
  overshoot, for stickers and toasts) and `--t-fast` .12s, `--t-base` .2s,
  `--t-slow` .36s. New motion uses these.
- **Every control answers.** They share one transition. Pressing a button with
  a hard shadow pushes it into the shadow, a flat one gives a little
  (`scale(.95)`), a row darkens. The rules are in the "finish" block near
  the end of `theme.css`.
- **Hover only where a pointer can hover.** Every `:hover` rule sits inside
  `@media (hover: hover)`. On a phone a tapped control used to keep its hover
  look, and a tapped card stayed lifted, until the next tap. Write new hover
  rules the same way; keyboard focus styles stay outside.
- **Focus.** A control with an ink edge gets a yellow halo. One without gets
  the `--focus` ring: ink on the desk and on cream cards, yellow on the dark
  desk. No browser blue.
- **Arriving softly.** The pitch and the binder rise in on the cover. A binder
  that was just opened gets `is-entering` on `#result` (`paintResult(true)`
  in `app.js`): header, summary and toolbar rise in turn, and the pages only
  fade, because they hold the 3D page turns. A scan still loading fades in over
  the card's back (`softImages()` in `binder.js`); one already loaded shows
  at once, so a turned page never blinks. A price that has just arrived is
  pressed on like a sticker (`.pk-price.is-new`). My binder's total counts to
  a new amount (`tweenTotal()` in `collection.js`), and its drawer unfolds
  once when opened (`.mine-shelf.is-fresh`).
- **Sheets follow the finger.** On a phone the Filters sheet and the card's
  file can be pulled down by their top edge (`dragToClose()` in `app.js`,
  through `--drag`). A good pull or a quick flick closes; otherwise the sheet
  settles back. Escape and the close buttons are unchanged.
- **The shelf and a click.** The set and variant shelf now closes on the
  click, not the press. Closing on the press moved the binder up under the
  pointer, so a click on a card landed on nothing. Escape closes an open shelf
  from anywhere (Safari doesn't focus a clicked button).
- **The top bar keeps one row** at every width from 320 px, in both
  languages, with the account button or without. The breakpoints are listed
  in the comment above them in `theme.css`.
- **No jump when the font arrives.** `theme.css` starts with stand-in faces:
  the system's own Segoe UI or Arial, resized to take the room Bricolage
  Grotesque takes, with separate sizes for big headlines (`--font-heading`,
  `--font-display`). Before, the cover's headline re-wrapped and the page
  below it moved 34 px on a first visit.
- **Small things.** Headings break into even lines (`text-wrap: balance`).
  Four price sites sit two by two on a phone. Fields are 16 px on touch
  screens, so iOS doesn't zoom the page. "How prices work" opens smoothly where
  the browser can animate to an unknown height.
- **The wrapper.** `manifest.webmanifest`, home-screen icons
  (`assets/icon-180.png`, `-192`, `-512`), the picture a shared link shows
  (`assets/share.png`, drawn from the logo alone) and `404.html`, the page
  GitHub Pages serves for a wrong address. `index.html` names the address
  `https://kcglr.github.io/card-pages/` in its canonical and share tags;
  change those if the site moves to its own domain.

Reduced-motion settings turn off every one of these movements. Checked in
Chrome, Firefox and WebKit at phone and desktop size, light and dark.

### r20: a smooth pull-out, charts you can read, a quieter account

**When things update** (asked on 2026-11-25): prices once a day at 21:30 UTC
(00:30 Istanbul), after TCGCSV's own daily update (`prices.yml`); the card
list, pictures, links, details and the weekly price history every Monday at
02:00 UTC (05:00 Istanbul) (`catalog.yml`); the lira rate each time the page
loads. A binder's prices are fetched when it opens, once per visit to the
page. Each day's file holds the day before's TCGplayer market prices (the
footer names the date). GitHub starts scheduled jobs late: in the week before
2026-11-25 the daily prices landed between 01:30 and 05:30 UTC (04:30 to
08:30 Istanbul) and the Monday refresh at 10:00 UTC.

**Pulling a card out.** Measured with Chrome's trace and the processor slowed
four times (a stand-in for a mid-range phone): the pull dropped 53 of about
300 frames on a phone-sized window and 40 on a desktop one, with about 480 to
610 repaints. After the changes it drops 1 to 3, with about 150 to 220
(putting the card back went from 4 and 13 dropped frames to 0 and 1). What
cost frames, and the rule that replaced it:

- *The flying card animated its shadow.* A shadow is repainted on every
  frame, on the main thread. The flight is now a transform alone; the shadow
  is drawn once with the card's layer (`.card-fly`).
- *Pieces animating inside a panel that is itself moving.* The card file slid
  in while its three sections and the sprite on its edge each ran their own
  animation inside it; together they made the browser repaint the panel on
  every frame. The file now comes in as one panel. Don't nest entrance
  animations inside an element that is animating.
- *The card's hover transition fought the lift.* Two movements of one
  element's transform keep both off the compositor. A pocket being lifted
  drops its transitions (`.pocket.is-lifting`).
- *Gradients repainted to move them.* The foil shine swept by animating
  `background-position`, and the light followed the pointer by redrawing a
  gradient. Both are now sheets bigger than the card that slide under its
  rounded edge (`translate`/`transform`), which costs nothing to draw. The
  waiting bars in the card's facts pulse (opacity) instead of sweeping.
- *The blurred backdrop.* Blurring the whole window behind a moving card and
  its file was the most the graphics chip did per frame. The backdrop dims at
  once and goes soft only when the card has landed (`settleSheet()` in
  `app.js` adds `is-settled`). On a phone the file covers the window, so
  there is no blur layer at all.
- *The sharper scan.* It used to replace the small picture whenever it
  arrived, often mid-flight. It is decoded first and swapped in after the
  card has landed.
- The shadow no longer follows the pointer while the card is tilted (a
  blurred shadow repainted on every move); it deepens once.

Picture and download sizes were checked and left alone: scans are 360 px wide
and about 37 KB each, and the pages ahead are fetched at low priority.

**Charts you can read** (`chartHtml()` and "reading a chart" in
`collection.js`). My binder's Value over time and the card file's Price
history share one chart:

- Pointing at it, tapping or sliding a finger on it, or pressing the arrow
  keys on it (it is a slider to a screen reader) shows a dashed line, a dot
  and a small card with the day, the value, what was paid and the gain or
  change. Home and End go to the ends; Escape puts the reader away.
- The scale fits what is drawn instead of starting at $0, so a move from
  $480 to $640 fills the frame. Paid is drawn only when something was paid.
- Under it: where the stretch started, its lowest and highest days, and the
  change over it.

**The summary's trend.** Beside Paid and Gain/loss: a small line of the last
30 days and the change (`trendHtml()`). It opens Value over time at 30 days.
The market prices behind it are fetched when My binder opens if it holds up
to 24 different Pokémon (one file each); a bigger binder gets it once History
or Movers has been opened.

**The account.** The top bar's picture sits in a plain ring; open or in
keyboard focus it gets a second ring, the same width all round, in the page's
ink (the yellow halo with a shadow off to one side is gone). Its menu has
three parts: who you are with how saving is going as one line under the name;
Sign out and Sync with GitHub; and, apart and small, Delete my data.

### r21: Sign in on every device

Until r21 the Sign in button showed only on a device that had opened the
site once with `?accounts=1`, and the user's phone had never done that
(2026-11-26: "on phone there is still no sign in selection with google").
The user chose to show it everywhere. `enabled()` in `search/account.js` now
answers yes unless this device opened `?accounts=0`, which still hides
accounts there (remembered; `?accounts=1` shows them again). A device that
kept the old "1" just shows them, and while signed in they always show.

Google sign-in is still in Testing, so only its test users can sign in;
anyone else gets Google's "Access blocked" page until the app is published
(supabase/README.md, "Still to do").

### r22: Scan a card

On 2026-11-28 the user asked for a card scan ("can we add a card scan or
no", then "sure"). A camera button in the cover's search box (it takes the
magnifier's place, and the placeholder is a touch smaller, so "Type a
Pokémon…" still fits from 390 px up) and a "Scan a card" button at the top
of My binder open a sheet. It shows the back camera with a card-shaped
frame. A tap on the shutter reads the card in the frame; "Use a photo" reads
a picture instead, which is also the fallback when there is no camera or it
was refused. Closing the sheet stops the camera and, once its current step
is done, the reader.

- **Reading happens on the device.** `search/scan.js` loads tesseract.js
  7.0.0 the first time a card is read (about 7 MB, then kept by the browser).
  It is vendored in `search/vendor/tesseract/` with its licences and an
  update note in `NOTICE.txt`. The picture never leaves the phone.
- **Name and number.** `search/scan-core.js` (pure, tested in
  `tests/scan-core.test.js`) picks the Pokémon's name from the words at the
  top, the biggest word that is a catalog name, allowing one misread letter
  (two in a long name, if the first is right) and suffixes like V, ex or
  VMAX. It then picks the number from the bottom
  strip: 025/165, 4/102, TG12/TG30, promos like SVP 052, and numbers whose
  slash was lost or read as a 1. The strip is tried a few ways (grey, a
  negative for white type, the left part alone) until a number the catalog
  has for that Pokémon turns up. A short number the catalog doesn't know
  ("1/95" from the copyright line) is left out, so the field asks for the
  number instead of offering the wrong cards.
- **What it offers.** The printings that fit come up as cards with art, set,
  number, language and variant. One tap adds a copy, with the usual Undo
  toast, and the card then says how many are in the binder. Name and number
  stay editable (with name suggestions), so a misread is fixed by typing.
- **Limits.** Light and glare on foils matter. Japanese
  and Chinese names are not read (the number still is). Lookalike variants
  (reverse holo, stamps) cannot be told apart from a photo, so every
  variant with that number is offered.

## Scheduled publisher follow-up

On 2026-11-16, the existing scheduled `update live card search` job (commit
`71a3382`) replaced `index.html` and `app.js` with an older version after the
CardDex deployment (the site's name before Pullfolio). Commit `90683a3` restored the tested interface while retaining
the refreshed `data/index.json`. The restored public HTML and JavaScript were
verified against the deployment checkout.

That scheduler was never found on this PC (not in Scheduled Tasks, not a
Claude routine). It ran `search/publish.sh` from `/workspace/cardgrid` on
another machine with a `GH_PAGES_TOKEN`.

**Resolved 2026-11-16.** The old job has been replaced, in three steps:

- **Guard, as a stopgap.** `.github/workflows/card-bots-guard.yml` went into
  kcglr/card-pages (`aaaa6d7`).
  - After each "card bots" push, it put every file outside `data/` back.
  - It was tested with a fake bots commit (`a87caed`), which it undid in
    `cf411a7`.
- **New weekly job.** The catalog is now refreshed by
  `.github/workflows/catalog.yml` in this repo (kcglr/card-pages-project),
  Mondays 02:00 UTC (05:00 Istanbul).
  - It rebuilds `data/`, `links/` and `details/` and pushes only those folders
    to kcglr/card-pages, as "Pullfolio catalog".
  - It uses the `PAGES_TOKEN` secret. The first live run was `267a9e2`.
  - It never touches the app files.
- **Old bot retired.** The user revoked the old `GH_PAGES_TOKEN`, and the guard
  was deleted (`5570fbd`).

App releases still go through `cache/pages-repo` under your own name. Pull
first, because the weekly job adds catalog commits.

**`search/publish.sh` was removed (2026-11-17).** It needed the revoked
`GH_PAGES_TOKEN` and a `/workspace/cardgrid` checkout, so it no longer
worked, and it replaced the live `data/` with `search/dist/data`, which could
have emptied the site from this PC. The weekly Action publishes the data; app
releases go through `cache/pages-repo` as above. The root `publish.sh`,
`render.py`, `masterset.py`, `sample/` and `sample_single/` (the old CardGrid
pages) went at the same time; they are in the git history.

### One repo (2026-11-28)

The private source repo, kcglr/card-pages-project, was deleted on
2026-11-27, and everything now lives in the public **kcglr/card-pages**:

- **`main`** is the site, as before. GitHub Pages serves it, and the
  scheduled jobs run from its `.github/workflows/` (GitHub runs schedules
  only on the default branch).
- **`source`** is this folder, with its whole history. Locally, `main` here
  pushes to `source` there (`remote.origin.push`). The site branch is still
  `cache/pages-repo`.
- **The jobs** (`catalog.yml`, `prices.yml`, `keepalive.yml`) check the
  source out from `source` and the site from `main`. They push data with the
  run's own token (`contents: write`), so `PAGES_TOKEN` is no longer needed.
- **Their master copies** stay in this folder's `.github/workflows/`.
  `search/build_site.py` copies them to the site with the app files, so an
  app release also carries a changed job.

The source is public now. It holds no secret: only the Supabase project's
publishable key, which the page has anyway. Never commit a secret key or a
token here.

## Collectr prices

Current Collectr entries open the corresponding product page. Numeric prices
are not fetched from Collectr because an approved API account is not configured.

Request access at https://getcollectr.com/api and describe the public website,
the intended display of individual card prices, attribution, and links back.
Ask for approval of that use, subscription pricing, quotas, caching limits,
product matching documentation, and an approved integration method.

API terms: https://getcollectr.com/api-terms-and-conditions.html

GitHub Pages is static hosting. Do not put an Application Key in frontend code,
HTML, the repository, or a browser request. Once access is approved, configure a
server-side service or serverless endpoint with a secret-managed credential.
Implement caching and attribution according to Collectr's approved terms.

Suggested application message:

> I run https://kcglr.github.io/card-pages/, an independent Pokémon card explorer.
> I would like approved API access to display Collectr prices on individual card
> pages with attribution and links back to Collectr. Please confirm public
> display permission, pricing, request limits, caching rules, and integration
> documentation.
