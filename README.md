# Pullfolio

A Pokémon card search and digital binder. Search for a Pokémon and every
printing of its cards opens in a zip binder: flip the pages, pull a card out
of its pocket for prices, set details and price history, and save the cards
you own in My binder.

- Live site: https://kcglr.github.io/card-pages/ (built output, repo
  kcglr/card-pages)
- Source: this folder, the `source` branch of the same repo, kcglr/card-pages
  (public; the site is its `main` branch)
- The name will change before a public launch; see
  [docs/NAME-OPTIONS.md](docs/NAME-OPTIONS.md).

## Run it on Windows

Double-click `start.cmd`. The first run makes a project `.venv` and installs
the packages in `requirements.txt`, then opens http://127.0.0.1:8000/.
Details and troubleshooting: [docs/WINDOWS.md](docs/WINDOWS.md).

Run the tests with:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

## Folders

| Path | What it holds |
| --- | --- |
| `search/` | the site (HTML, JS, CSS, assets) and the catalog, link, detail and price-history builders |
| `tests/` | Python tests and the browser modules' tests (run in headless Chrome) |
| `prices.py`, `market_links.py`, `cardmarket_links.py` | shared code the builders and the local server import |
| `local_server.py`, `start.cmd`, `start.ps1`, `setup.ps1` | the local server and the Windows launcher |
| `supabase/` | the accounts table and save rules (not wired in yet) |
| `design/` | the logo sources (`logo-font/`, `logo-pixel/`) and small previews of rejected designs (`archive/`) |
| `docs/` | how the site works and the plans |
| `.github/workflows/` | the weekly catalog, daily prices and Supabase keep-alive jobs (masters; they run from the site's `main`) |
| `cache/` | downloads and the `pages-repo` clone used for releases (not in git) |

## Publishing

The weekly job publishes `data/`, `links/`, `details/` and `history/` to the
live site every Monday at 05:00 Istanbul time, and the daily job `prices/`. App releases go through the
`cache/pages-repo` clone of kcglr/card-pages: pull first, copy the changed
files in, raise the `?v=` numbers in `index.html`, then commit and push.
[docs/PULLFOLIO.md](docs/PULLFOLIO.md) has the full story, the data sources
and the design notes.
