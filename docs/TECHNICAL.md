# cardgrid

Reusable renderer for Dex and Pricecheck price answers. One command turns a JSON list of cards into a self-contained, interactive HTML page (images base64-embedded, works offline from a `file://` URL and on a phone). Preview stills (`grid.jpg`, `grid.png`) are also written; **grid.html is what gets sent**.

## Usage

```bash
python3 /workspace/cardgrid/render.py input.json out_dir
```

Writes `out_dir/grid.html`, `out_dir/grid.jpg`, and `out_dir/grid.png`.

The first run creates `.venv` in the project and installs `requirements.txt` if needed (Playwright, Pillow, and tzdata). Windows uses `.venv/Scripts/python.exe`; Unix uses `.venv/bin/python`. Screenshots use installed Chrome when present; otherwise the script runs `python -m playwright install chromium`. Both steps are non-interactive. See [Windows setup](WINDOWS.md) for the local search server and double-click launcher.

- HTML: phone-first, vanilla JS, no CDN. Grid tiles use ~240px JPEG thumbs; the tap-open panel uses a sharper ~500px JPEG q75. A 12-card page should stay under ~2 MB. Master-set pages (~180 tiles) use ~180px thumbs, reuse that image in the panel, and target under ~6 MB.
- PNG / JPG: full-page preview, 1080px CSS width, 2× device scale.

## Input JSON

```json
{
  "title": "Nami · One Piece TCG",
  "subtitle": "8 printings · SEC/SP/AA · ENG+JP · Raw NM",
  "footer": "USD unless €. eBay sold = 30-day avg (sales). 15 Nov 2026. — = no data.",
  "cards": [
    {
      "image": "/workspace/cards/xxx.jpg",
      "name": "Nami",
      "lang": "JP",
      "rarity": "SP",
      "headline": "$420",
      "headline_note": "18 sales",
      "try": "≈ ₺14,500",
      "prices": [
        ["PC", "$410", "https://www.pricecharting.com/..."],
        ["eBay list", "$460", "https://www.ebay.com/sch/i.html?_nkw=Nami+OP01-016"],
        ["CM", "€380", "https://www.cardmarket.com/en/OnePiece/Products/Search?searchString=Nami+OP01-016"]
      ],
      "markets": [
        {"name": "eBay sold", "price": "$420", "note": "18 sales · 30d", "range": "$390–$455", "url": "https://www.ebay.com/sch/i.html?_nkw=Nami+OP01-016&LH_Sold=1&LH_Complete=1"},
        {"name": "PriceCharting", "price": "$410", "url": "https://www.pricecharting.com/..."}
      ],
      "sources": {
        "pricecharting_url": "https://www.pricecharting.com/...",
        "ebay_sold_url": "https://www.ebay.com/sch/i.html?_nkw=Nami+OP01-016&LH_Sold=1&LH_Complete=1",
        "ebay_url": "https://www.ebay.com/sch/i.html?_nkw=Nami+OP01-016",
        "cardmarket_url": "https://www.cardmarket.com/en/OnePiece/Products/Search?searchString=Nami+OP01-016",
        "tcgplayer_url": "https://www.tcgplayer.com/search/one-piece-card-game/product?q=Nami+OP01-016"
      },
      "set": "Romance Dawn · OP01-016",
      "link": "https://www.pricecharting.com/..."
    }
  ]
}
```

| Field | Required | Notes |
|---|---|---|
| `title`, `subtitle`, `footer` | no | Page header / italic footer. Empty strings are omitted. |
| `cards` | yes | Array, rendered in given order. The page defaults to price high→low. |
| `image` | no | Local path or `http(s)` URL. Relative local paths resolve against the input JSON's directory. Downscaled and embedded. Remote URLs are downloaded in parallel and cached in the project's `cache/images/`. Missing images show a “no img” placeholder. |
| `image_large` / `panel_image` | no | Optional sharper picture for the tap-open panel. On large master-set pages the tile thumb is reused instead, to keep the file small. |
| `name` | yes | Printed as `Name (ENG)`, `Name (JP)`, or `Name (CN)` when `lang` is set. |
| `rarity` | no | Small tag. Manga / SP / AA (and aliases) get a tinted chip. |
| `headline` | no | Big price; typically the 30-day eBay sold average. Use `"—"` when unknown. If there is no numeric price at all, the tile shows “tap for links” instead of a price. Numeric sort parses this, falling back to the first `prices` / `markets` value. |
| `headline_note` | no | Tiny note next to the price, e.g. `"18 sales"`. |
| `try` | no | Optional lira conversion, e.g. `"≈ ₺14,500"`. |
| `prices` | no | Other sources as `[label, value]` or `[label, value, url]`, shown on one wrapping line separated by ` · `. Never a table. |
| `markets` | no | Optional detailed rows for the expanded panel: `{name, price, note, range, url}`. If omitted, the panel is built from `headline` + `prices`. |
| `sources` | no | Optional URLs: `pricecharting_url`, `ebay_sold_url`, `ebay_url` (listings), `cardmarket_url`, `tcgplayer_url`, `collectr_url`, `jp_url`. Used when a market row has no `url`. |
| `ebay_url` | no | Optional top-level listings URL (same as `sources.ebay_url`). |
| `set` | no | Set name last, small muted text. |
| `link` | no | Legacy product link. Recognized PriceCharting `/game/` and TCGplayer `/product/` URLs are assigned to their own market when an explicit source is absent. A TCGplayer link is never reused as a PriceCharting link. |
| `variant` | no | Optional printing variant (Holo, Reverse Holo, …). Used by the variant filter. |
| `released` / `releaseDate` | no | ISO date (`YYYY-MM-DD`). Enables Newest / Oldest sort. |
| `id` | no | Stable id, used when merging prices in master-set mode. Ignored by the renderer. |
| `sort` / `sort_default` | no | Page-level default sort: `newest`, `oldest`, `price-desc`, `price-asc`, `name`, or `set`. |
| `source_url` | no | Optional source link. If the footer mentions PokéCottage, that word becomes the link. |

All schema additions are backward compatible with the original cards array.

## Interactivity

The HTML page (not the PNG) is the deliverable:

- Slim sticky toolbar: sort (Price high→low, Price low→high, Name, Set; Newest/Oldest when release dates are present), language chips (All / ENG / JP / CN, only languages present), rarity chips (only rarities present, multi-select; a Variant select when there are many), a “Hide Reverse Holo” chip when reverse holos exist, a search box on large pages, live card count. Hidden when there is only one card.
- Tap a tile to open a detail panel (bottom sheet on a phone, centered dialog on a wide screen): large picture, then each market as its own row (name, price, sales note, low–high range when given, link in a new tab). “Open on PriceCharting” and “Open on eBay” sit at the bottom when those URLs exist. Close with ×, backdrop tap, or Esc.
- External links use `target="_blank"` and a click handler that calls `window.open` so they open in the real browser, not the in-app file viewer. If the popup is blocked, the URL is copied to the clipboard and a toast shows “Link copied, paste it in your browser” with the URL visible. The page never navigates itself.
- A single-card input still uses the large side-by-side tile, with market rows and links shown inline, and the same tap-to-expand panel.

If a market URL is omitted, the renderer will infer an eBay sold / eBay listings / Cardmarket / TCGplayer search URL from the card name, set number, rarity, and language.

## Layout

Each grid tile, top to bottom: compact card thumbnail (63:88, about 110–130px wide; 3 columns on a phone, 5–6 on a wide desktop) → name with `(ENG)`/`(JP)`/`(CN)` and rarity tag → headline price (or “tap for links” when no price is given) → one compact muted line of the other prices → set name last (long set names ellipsis). The expanded panel shows the large picture.

## Samples

- `/workspace/cardgrid/sample/` — six real Nami printings (Manga / SP / AA, ENG+JP)
- `/workspace/cardgrid/sample_single/` — one card, Pricecheck-style (ENG Manga, with PSA 10 and JP market)
- `/workspace/cardgrid/out/piplup/` — Dex’s Piplup answer (8 printings, ENG+JP)

Prices in the samples were looked up on 15 Nov 2026. eBay listing averages and Collectr were not available (rows still link out to eBay listings). Official One Piece scans include a SAMPLE watermark. Low–high sold ranges were not in the source data, so those fields are omitted rather than invented.


## Master set mode

Shows **every printing** of a Pokémon (ENG / JP / CN) as one grid, using PokéCottage’s public master-set data. There is no 12-card cap in this mode; that cap stays on Dex’s normal priced search only.

```bash
python3 /workspace/cardgrid/masterset.py Vaporeon /workspace/cardgrid/out/vaporeon-master
python3 /workspace/cardgrid/masterset.py Vaporeon /workspace/cardgrid/out/vaporeon-master --regions ENG,JP
python3 /workspace/cardgrid/masterset.py Vaporeon /workspace/cardgrid/out/vaporeon-master --prices prices.json
```

Then publish as usual:

```bash
/workspace/cardgrid/publish.sh /workspace/cardgrid/out/vaporeon-master vaporeon-master
```

`masterset.py` resolves the National Dex number (PokeAPI, with a page-key fallback), fetches `https://pokecottagecdn.com/mastersets/data/<dex>-<slug>.json`, writes `out_dir/input.json`, and runs `render.py`.

- Title: `<Name> · Master Set`. Subtitle: `<N> cards · <M> variants · ENG+JP+CN`. Footer names the price source and date, e.g. `Card list: PokéCottage. Prices: TCGplayer market via PokéCottage, 15 Nov 2026. USD unless ₺. Prices only where shown.` The word PokéCottage links to the PokéCottage page.
- Tiles are sorted newest first. Price high→low / low→high uses the filled headlines.
- Prices are filled automatically. The primary feed is PokéCottage’s price worker (`/prices?ids=…`, the same API their page uses when you tap a card), keyed by the TCGplayer product id in `tcgplayerUrl`. It returns market / mid / low per `subTypeName` (Normal, Holofoil, Reverse Holofoil, 1st Edition, …). The variant is matched to that subtype. Headline is the TCGplayer market price when one exists (otherwise mid, then low, labelled as such). `try` is converted at today’s live USD/TRY rate. Each priced tile’s panel has a TCGplayer row with the real number and product URL, plus eBay sold and PriceCharting search links.
- Product ids missing from PokéCottage are looked up in the tcgcsv.com daily dump (category 3 = English, 85 = Japan) and then priced through the same worker, or tcgcsv prices if the worker has no row. All price and FX responses are cached for the calendar day under `/workspace/cardgrid/cache/<YYYY-MM-DD>/`.
- A card with no matching price stays “tap for links”. Nothing is guessed. Stamped / special printings (championships, expansion stamp, jumbo, no symbol, Meiji, Play! Pokémon, …) are only priced when they have their own product page. Chinese cards usually have no TCGplayer listing, so they often stay unpriced.
- `--regions ENG,JP,CN` (default all three) filters by language.
- `--prices prices.json` is an optional override Dex can use for a handful of top picks. The file is an object keyed by PokéCottage card `id`:

```json
{
  "134-swsh8-149-illustrationRare": {
    "headline": "$189",
    "headline_note": "29 sales",
    "try": "≈ ₺9,500",
    "prices": [["PC", "$189", "https://www.pricecharting.com/..."]],
    "markets": [
      {"name": "eBay sold", "price": "$189", "note": "29 sales · 30d", "url": "https://www.ebay.com/sch/..."}
    ]
  }
}
```

Listed ids replace the automatic headline / markets. Every other card keeps the automatic TCGplayer price, or “tap for links” if there isn’t one.

Limitations: PokéCottage publishes master sets for a subset of Pokémon (about 416 species on the catalog), not the full National Dex, and the data file can lag new releases. One Piece is not covered. If the file is missing, the command exits with an error and does not invent a list. Japanese coverage depends on TCGplayer’s “Pokemon Japan” catalog; many older or promo printings have a product page but no current market price. There is no free bulk feed for Chinese cards.

## Live search page

The site root, https://kcglr.github.io/card-pages/, is a static search app (`index.html` + `app.js` + `styles.css` + `data/`). Type a Pokémon name (Turkish letters, case, and small typos are tolerated) to load every printing in the same grid as `render.py`. Prices are fetched live in the browser from the PokéCottage TCGplayer worker; ₺ uses a live USD/TRY rate. Existing dated grid HTML files are left in place.

Rebuild the mirrored catalog (idempotent, safe to run weekly) and publish:

```bash
python3 /workspace/cardgrid/search/build_index.py --out /workspace/cardgrid/search/dist
/workspace/cardgrid/search/publish.sh /workspace/cardgrid/search/dist
```

`build_index.py` walks National Dex 1–1025, probes `https://pokecottagecdn.com/mastersets/data/<num>-<slug>.json`, writes slim `data/<key>.json` files (with TCGplayer product ids pre-resolved via tcgcsv) and `data/index.json`. Re-runs use ETags and keep already-resolved ids. Thumbnails are hotlinked from pokecottagecdn (images do not need CORS).

## Publishing

Run `/workspace/cardgrid/publish.sh <out_dir> <slug>` after rendering. It pushes grid.html to github.com/kcglr/card-pages (GitHub Pages) using $GH_PAGES_TOKEN and prints the live https://kcglr.github.io/card-pages/<slug>-<stamp>.html link. Send that link plus grid.jpg, never the html file.
