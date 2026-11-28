#!/usr/bin/env python3
"""Copy the site's app files (the page, scripts, styles and pictures) into a
folder, next to the data search/build_catalog.py writes there.

    python search/build_site.py                  # into search/dist
    python search/build_site.py --out some/folder

App releases go through a clone of kcglr/card-pages's main (docs/PULLFOLIO.md);
the weekly catalog Action publishes only the data folders. local_server.py serves
these files straight from search/.
"""
from __future__ import annotations

import argparse
from pathlib import Path

HERE = Path(__file__).resolve().parent

APP_FILES = (
    "index.html", "app.js", "market-links.js", "cardmarket-resolver.js", "styles.css", "card-tilt.js",
    "card-tilt.css", "binder.js", "i18n.js", "price-pick.js", "collection-core.js", "collection-store.js",
    "collection-sync.js", "collection-supabase.js", "account.js", "price-history.js", "price-fallback.js", "image-fallback.js", "collection.js",
    "theme.css",
    # The page's wrapper: the manifest, the home-screen icons, the picture a
    # shared link shows, and the page GitHub Pages serves for a wrong address.
    "manifest.webmanifest", "404.html",
    "assets/icon-32.png", "assets/icon-180.png", "assets/icon-192.png", "assets/icon-512.png", "assets/share.png",
    "assets/pullfolio-logo.svg", "assets/pullfolio-icon.svg", "assets/binder-charcoal.webp",
    "assets/binder-page.webp",
    "assets/markets/tcgplayer.png", "assets/markets/ebay.png", "assets/markets/pricecharting.png",
    "assets/markets/cardmarket.png", "assets/markets/collectr.png",
    "assets/backs/en.webp", "assets/backs/jp.webp", "assets/backs/jp-old.webp",
    # "Scan a card": scan-core.js reads the text, scan.js is the camera sheet,
    # and the text reader (tesseract.js) loads from here the first time a
    # card is scanned, never with the page.
    "scan-core.js", "scan.js",
    "vendor/tesseract/tesseract.min.js", "vendor/tesseract/worker.min.js",
    "vendor/tesseract/core/tesseract-core-lstm.wasm.js", "vendor/tesseract/core/tesseract-core-simd-lstm.wasm.js",
    "vendor/tesseract/core/tesseract-core-relaxedsimd-lstm.wasm.js",
    "vendor/tesseract/lang/eng.traineddata.gz", "vendor/tesseract/LICENSE", "vendor/tesseract/NOTICE.txt",
)


# The scheduled jobs. They run from the site's main branch (GitHub runs
# schedules only there) and check the source out from the branch "source".
WORKFLOWS = (".github/workflows/catalog.yml", ".github/workflows/prices.yml", ".github/workflows/keepalive.yml")


def copy_app(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in APP_FILES:
        dest = out_dir / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes((HERE / name).read_bytes())
    for name in WORKFLOWS:
        dest = out_dir / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes((HERE.parent / name).read_bytes())
    (out_dir / ".nojekyll").write_text("", encoding="utf-8")


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", default=str(HERE / "dist"))
    args = parser.parse_args(argv)
    copy_app(Path(args.out).expanduser().resolve())


if __name__ == "__main__":
    main()
