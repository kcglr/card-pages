#!/usr/bin/env bash
# Publish the search app + data/ to github.com/kcglr/card-pages without
# removing existing grid HTML pages. Prints the live root URL.
set -euo pipefail
[ -n "${GH_PAGES_TOKEN:-}" ] || { echo "GH_PAGES_TOKEN missing" >&2; exit 1; }
DIST="${1:-/workspace/cardgrid/search/dist}"
[ -f "$DIST/index.html" ] || { echo "index.html not found in $DIST — run build_index.py first" >&2; exit 1; }
# `rm -rf data` below replaces the live catalog with $DIST/data. Where no
# catalog was built (this repo's Windows PC, for one) that folder is missing
# or partial and the live site would lose every Pokémon, so refuse. The
# weekly catalog Action (.github/workflows/catalog.yml) publishes data/ now;
# app-only releases go through a clone of kcglr/card-pages (docs/PULLFOLIO.md).
CATALOG=$( (find "$DIST/data" -maxdepth 1 -name '*.json' ! -name '_etags.json' 2>/dev/null || true) | wc -l)
if [ ! -f "$DIST/data/index.json" ] || [ "$CATALOG" -lt 1000 ]; then
  echo "Refusing to publish: $DIST/data has $CATALOG catalog files, not a full catalog, so the live data/ would be emptied." >&2
  exit 1
fi
REPO=/workspace/cardgrid/pages-repo
AUTH="Authorization: Basic $(printf 'x-access-token:%s' "$GH_PAGES_TOKEN" | base64 -w0)"
if [ ! -d "$REPO/.git" ]; then
  git -c http.extraHeader="$AUTH" clone -q https://github.com/kcglr/card-pages.git "$REPO"
fi
cd "$REPO"
git -c http.extraHeader="$AUTH" pull -q --rebase origin main || true
LIVE=$( (find data -maxdepth 1 -name '*.json' 2>/dev/null || true) | wc -l)
if [ "$CATALOG" -lt $((LIVE * 9 / 10)) ]; then
  echo "Refusing to publish: $DIST/data has $CATALOG catalog files and the live site has $LIVE." >&2
  exit 1
fi
# Copy the app and data, leaving existing dated grid HTML files alone.
cp "$DIST/index.html" "$DIST/app.js" "$DIST/market-links.js" "$DIST/cardmarket-resolver.js" "$DIST/styles.css" "$DIST/card-tilt.js" "$DIST/card-tilt.css" "$DIST/binder.js" "$DIST/i18n.js" "$DIST/price-pick.js" "$DIST/collection-core.js" "$DIST/collection-store.js" "$DIST/collection-sync.js" "$DIST/price-history.js" "$DIST/price-fallback.js" "$DIST/image-fallback.js" "$DIST/collection.js" .
cp "$DIST/theme.css" .
mkdir -p assets
cp "$DIST/assets/pokemon-hero.webp" "$DIST/assets/pokeball.svg" "$DIST/assets/pullfolio-logo.webp" "$DIST/assets/pullfolio-logo.svg" "$DIST/assets/pullfolio-mark.svg" "$DIST/assets/pullfolio-icon.svg" "$DIST/assets/binder-charcoal.webp" "$DIST/assets/binder-page.webp" assets/
mkdir -p assets/markets
cp "$DIST/assets/markets/"*.png assets/markets/
mkdir -p assets/backs
cp "$DIST/assets/backs/"*.webp assets/backs/
cp "$DIST/.nojekyll" . 2>/dev/null || touch .nojekyll
rm -rf data
mkdir -p data
# Copy json only; skip etag bookkeeping from the public tree
find "$DIST/data" -maxdepth 1 -name '*.json' ! -name '_etags.json' -exec cp {} data/ \;
# Keep the repo README if we didn't ship one of our own
if [ -d "$DIST/links" ]; then mkdir -p links; cp "$DIST/links/"*.json links/; fi
# Card details (search/build_details.py), without its etag bookkeeping
if [ -d "$DIST/details" ]; then mkdir -p details; find "$DIST/details" -maxdepth 1 -name '*.json' ! -name '_etags.json' -exec cp {} details/ \;; fi
if [ -f "$DIST/README.md" ]; then cp "$DIST/README.md" .; fi
if [ -f "$DIST/THIRD_PARTY_NOTICES.txt" ]; then cp "$DIST/THIRD_PARTY_NOTICES.txt" .; fi
git add index.html app.js market-links.js cardmarket-resolver.js styles.css card-tilt.js card-tilt.css binder.js i18n.js price-pick.js collection-core.js collection-store.js collection-sync.js price-history.js price-fallback.js image-fallback.js collection.js .nojekyll data
git add theme.css assets/pokemon-hero.webp assets/pokeball.svg assets/pullfolio-logo.webp assets/pullfolio-logo.svg assets/pullfolio-mark.svg assets/pullfolio-icon.svg assets/binder-charcoal.webp assets/binder-page.webp
if [ -d links ]; then git add links; fi
git add assets/markets assets/backs
if [ -d details ]; then git add details; fi
if [ -f THIRD_PARTY_NOTICES.txt ]; then git add THIRD_PARTY_NOTICES.txt; fi
git -c user.name="card bots" -c user.email="bots@users.noreply.github.com" commit -qm "update live card search" || {
  echo "No changes to publish"
  echo "https://kcglr.github.io/card-pages/"
  exit 0
}
git -c http.extraHeader="$AUTH" push -q origin main
URL="https://kcglr.github.io/card-pages/"
for i in $(seq 1 30); do
  code=$(curl -s -o /dev/null -w '%{http_code}' "$URL")
  if [ "$code" = 200 ]; then echo "$URL"; exit 0; fi
  sleep 5
done
echo "$URL (pushed, not live yet)"
