# Run locally on Windows

Double-click `start.cmd` in the project folder. It creates a project-local Python environment on first use and opens <http://127.0.0.1:8000/>. Keep its terminal window open; press Ctrl+C to stop. No account, GitHub token, Node.js, or full catalog rebuild is required.

If this app is already running on that port, the launcher opens the existing instance.

Python 3.10 or newer is required. The setup checks installed Python commands and standard Windows installation directories. If none work, install Python from <https://www.python.org/downloads/windows/> and retry.

The launcher uses a process-local PowerShell execution policy; it does not change your system policy or PATH.

## Search and sample pages

- Search: <http://127.0.0.1:8000/>. Try Vaporeon, Umbreon, or Pikachu.
- One Piece grid: <http://127.0.0.1:8000/sample/grid.html>.
- Single-card example: <http://127.0.0.1:8000/sample_single/grid.html>.

The search UI is served directly from `search/`, so editing its HTML, CSS, or JavaScript takes effect on browser refresh. The server prefers a catalog built in `search/dist/data/`; otherwise it downloads the published catalog index and each selected Pokémon's JSON as needed. Downloads stay in `cache/local-catalog/` for 24 hours. When a refresh fails, previously cached JSON remains usable. Card images and current prices still require internet; the bundled sample HTML files embed their images and can be used offline.

Opening a card looks up its exact PriceCharting page. The card's set is paired with one PriceCharting set: every word of PriceCharting's set name must appear in ours, spacing is ignored ("FireRed" = "Fire Red"), and promo sets pair only with promo sets. Within that set the card needs the same number, the same name (a close spelling is accepted only when no exact name exists), and the same printing (1st Edition, Reverse, Poké Ball, Prize Pack, …). When more than one product is left, no link is shown rather than a guess. Without an exact link, **Search PriceCharting** searches only for the name, number, and language (for example `Mew ex 151` or `Bulbasaur 1 Japanese`). PriceCharting shows "no results found" when any search word is missing from a product title, so a "no results" page now means it does not list that printing. Results are cached in `cache/market-links/` for 30 days (one hour for no match). A network failure can be retried by closing and reopening the card. Restart the server after Python changes, then refresh your browser.

TCGplayer uses the catalog's product ID when available. eBay sold and active listings use separate searches with the card's printing details. Cardmarket resolves exact product IDs from TCGdex's per-variant metadata, checking the card name, set, number, and finish. Japanese cards use their official set code and Pokémon identity. Language, reverse-holo, and first-edition offer filters are retained where applicable. The public metadata is cached in `cache/cardmarket/` for one day. Missing or ambiguous mappings, including unsupported Chinese sets, show a separate **Search Cardmarket** fallback. Cardmarket may still ask the browser to complete its own security verification.

The local server provides on-demand marketplace lookups. Both local and GitHub Pages first use saved exact matches in `links/<species-key>.json`. PriceCharting matches come from real set listings, including RGB identifiers without a `#`, promo prefixes and gallery subsets. PriceCharting's category page lists only part of its sets, so `build_market_links.py` finds the rest by searching for one card from each unpaired set. The known sets are kept in `cache/pricecharting-consoles.json` and refreshed weekly. Cardmarket matches come from TCGdex's per-variant product IDs. Cardmarket also checks TCGdex's public CORS API for cards without a saved link. Missing or ambiguous matches keep a labeled search fallback. No local PC or Python server is required by the published site.

Collectr opens the exact public product page using the card's TCGplayer product ID (or an explicit `collectrUrl`). The "View price on Collectr" row does not display a fabricated or reused TCGplayer price. Embedding Collectr's price data requires an approved API account: https://getcollectr.com/api. Do not put API keys in this static site's JavaScript or published data.

The search site files each Pokémon's printings in a ring binder (`search/binder.js`): two facing 3×3 pages on wide screens, one page on phones. Turn pages with the arrows, the page slider, the folded page corners, the arrow keys, or a sideways swipe. Language filters are the divider tabs on the binder's top edge, and the yellow sticker on a sleeve is its TCGplayer price. Clicking a card slides it out of its sleeve and flies it to the inspect view; closing puts it back. In the inspect view the card tilts away from the pointer with a holo shine. On touchscreens, press and slide across the artwork. All of this respects the system's reduced-motion preference. Newly rendered standalone pages keep their grid, with the tilt effect on each tile.

The site is named Pullfolio and is available in English and Turkish. The EN/TR switch in the top bar changes the language in place and is remembered in that browser; a Turkish browser starts in Turkish, and `?lang=tr` or `?lang=en` in the address chooses one. All interface text lives in `search/i18n.js`. The logo, favicon and binder textures in `search/assets/` were generated with Higgsfield; [PULLFOLIO.md](PULLFOLIO.md) lists their jobs and processing.

## PowerShell commands

Run these in the project folder:

```powershell
# Start on the default port, or choose another port
.\start.cmd
.\start.cmd -Port 8001

# Start without opening a browser
.\start.cmd -NoBrowser

# Repeat setup, or select a particular Python installation
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1 -Python 'C:\path\to\python.exe'

# Render the bundled samples
.\.venv\Scripts\python.exe render.py sample/input.json out/demo
.\.venv\Scripts\python.exe render.py sample_single/input.json out/single

# Fetch and render a Pokemon master set
.\.venv\Scripts\python.exe masterset.py Vaporeon out/vaporeon --regions ENG,JP,CN

# Optional: rebuild the entire catalog from its upstream sources
.\.venv\Scripts\python.exe search/build_index.py --out search/dist

# Build exact PriceCharting links before publishing the static site
.\.venv\Scripts\python.exe search/build_market_links.py --data search/dist/data --out search/dist/links

# Build exact Cardmarket links from TCGdex's official metadata (no TS execution)
Invoke-WebRequest 'https://codeload.github.com/tcgdex/cards-database/zip/refs/heads/master' -OutFile cache/cardmarket/tcgdex-source.zip
.\.venv\Scripts\python.exe search/build_cardmarket_links.py --data search/dist/data --out search/dist/links

# Run local regression tests
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
# Optional JavaScript checks (requires Node.js)
node --test tests/market-links.test.js tests/cardmarket-resolver.test.js tests/card-tilt.test.js
```

Rendered files are available at `out/demo/grid.html`, `grid.png`, and `grid.jpg`. While the server runs, the HTML can also be opened at <http://127.0.0.1:8000/out/demo/grid.html>.

The renderer uses installed Google Chrome when available. Otherwise it downloads Playwright Chromium on its first render. Image caches and generated files stay inside this project. Sample image paths are relative to their JSON files; the restored JPEGs came from the supplied sample HTML.

## Troubleshooting

- **Port already in use:** open the existing local app or run `start.cmd -Port 8001`.
- **Catalog fails to load:** check the internet connection and reload. Initial catalog requests need access to `kcglr.github.io`; images and prices use PokéCottage and exchange-rate services.
- **Missing Python packages:** rerun `setup.ps1` using the command above. No virtual-environment activation is required.
- **No prices for some cards:** upstream coverage varies, especially for Chinese and special printings. Their market search links still work.

The server listens only on `127.0.0.1`. Publishing remains a separate Bash workflow; the Windows launcher never publishes or schedules updates.
