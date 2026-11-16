#!/usr/bin/env bash
# usage: publish.sh <out_dir_with_grid.html> <slug>   -> prints public URL
set -euo pipefail
OUT="$1"; SLUG=$(echo "$2" | tr 'A-Z ' 'a-z-' | tr -cd 'a-z0-9-')
[ -n "${GH_PAGES_TOKEN:-}" ] || { echo "GH_PAGES_TOKEN missing" >&2; exit 1; }
REPO=/workspace/cardgrid/pages-repo
AUTH="Authorization: Basic $(printf 'x-access-token:%s' "$GH_PAGES_TOKEN" | base64 -w0)"
if [ ! -d "$REPO/.git" ]; then git -c http.extraHeader="$AUTH" clone -q https://github.com/kcglr/card-pages.git "$REPO"; fi
cd "$REPO"
git -c http.extraHeader="$AUTH" pull -q --rebase origin main || true
FILE="$SLUG-$(date +%Y%m%d-%H%M).html"
cp "$OUT/grid.html" "$FILE"
git add "$FILE"
git -c user.name="card bots" -c user.email="bots@users.noreply.github.com" commit -qm "add $FILE"
git -c http.extraHeader="$AUTH" push -q origin main
URL="https://kcglr.github.io/card-pages/$FILE"
for i in $(seq 1 30); do [ "$(curl -s -o /dev/null -w '%{http_code}' "$URL")" = 200 ] && { echo "$URL"; exit 0; }; sleep 5; done
echo "$URL (pushed, not live yet)"
