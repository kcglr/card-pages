#!/usr/bin/env python3
"""Serve the search app on loopback, caching the published catalog on demand."""

from __future__ import annotations

import argparse
import json
import mimetypes
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from market_links import resolve_pricecharting
from cardmarket_links import resolve_cardmarket

ROOT = Path(__file__).resolve().parent
SEARCH = ROOT / "search"
CATALOG_CACHE = ROOT / "cache" / "local-catalog"
CATALOG_URL = "https://kcglr.github.io/card-pages/data/"
CACHE_SECONDS = 24 * 60 * 60
_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def catalog_bytes(name: str) -> bytes:
    if not re.fullmatch(r"(?:index|\d+-[a-z0-9-]+)\.json", name):
        raise FileNotFoundError(name)
    built = SEARCH / "dist" / "data" / name
    if built.is_file():
        return built.read_bytes()
    with _locks_guard:
        lock = _locks.setdefault(name, threading.Lock())
    with lock:
        cached = CATALOG_CACHE / name
        if cached.is_file() and time.time() - cached.stat().st_mtime < CACHE_SECONDS:
            return cached.read_bytes()
        request = urllib.request.Request(
            CATALOG_URL + name, headers={"User-Agent": "CardPagesLocal/1.0", "Accept": "application/json"}
        )
        try:
            with urllib.request.urlopen(request, timeout=25) as response:
                body = response.read()
            payload = json.loads(body)
            field = "species" if name == "index.json" else "cards"
            if not isinstance(payload, dict) or not isinstance(payload.get(field), list):
                raise ValueError("The published catalog has an unexpected format.")
            CATALOG_CACHE.mkdir(parents=True, exist_ok=True)
            temporary = cached.with_suffix(".json.tmp")
            temporary.write_bytes(body)
            temporary.replace(cached)
            return body
        except (OSError, ValueError):
            if cached.is_file():
                print(f"Using saved catalog data for {name}; refresh unavailable.", flush=True)
                return cached.read_bytes()
            raise


def history_bytes(name: str) -> bytes:
    """A Pokémon's weekly price history: the one built here
    (search/build_history.py), else the published one."""
    if not re.fullmatch(r"\d+-[a-z0-9-]+\.json", name):
        raise FileNotFoundError(name)
    built = SEARCH / "dist" / "history" / name
    if built.is_file():
        return built.read_bytes()
    request = urllib.request.Request(
        CATALOG_URL.replace("/data/", "/history/") + name, headers={"User-Agent": "CardPagesLocal/1.0", "Accept": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=25) as response:
        return response.read()


def static_path(url_path: str) -> Path | None:
    app_files = {"/": "index.html", "/index.html": "index.html", "/app.js": "app.js", "/market-links.js": "market-links.js", "/cardmarket-resolver.js": "cardmarket-resolver.js", "/styles.css": "styles.css", "/card-tilt.js": "card-tilt.js", "/binder.js": "binder.js", "/i18n.js": "i18n.js", "/price-pick.js": "price-pick.js", "/collection-core.js": "collection-core.js", "/collection-store.js": "collection-store.js", "/collection-sync.js": "collection-sync.js", "/collection-supabase.js": "collection-supabase.js", "/account.js": "account.js", "/price-history.js": "price-history.js", "/price-fallback.js": "price-fallback.js", "/image-fallback.js": "image-fallback.js", "/collection.js": "collection.js", "/card-tilt.css": "card-tilt.css"}
    if url_path in app_files:
        return SEARCH / app_files[url_path]
    if url_path == "/theme.css":
        return SEARCH / "theme.css"
    if url_path in {"/assets/pullfolio-logo.svg", "/assets/pullfolio-icon.svg", "/assets/binder-charcoal.webp", "/assets/binder-page.webp",
                    "/assets/icon-32.png", "/assets/icon-180.png", "/assets/icon-192.png", "/assets/icon-512.png", "/assets/share.png",
                    "/manifest.webmanifest", "/404.html"}:
        return SEARCH / url_path.lstrip("/")
    if re.fullmatch(r"/assets/markets/[a-z]+\.png", url_path):
        return SEARCH / url_path.lstrip("/")
    if re.fullmatch(r"/assets/backs/[a-z-]+\.webp", url_path):
        return SEARCH / url_path.lstrip("/")
    if url_path in {"/scan-core.js", "/scan.js"}:
        return SEARCH / url_path.lstrip("/")
    if re.fullmatch(r"/vendor/tesseract/(?:(?:tesseract|worker)\.min\.js|core/tesseract-core-(?:relaxedsimd-|simd-)?lstm\.wasm\.js|"
                    r"lang/eng\.traineddata\.gz|LICENSE|NOTICE\.txt)", url_path):
        return SEARCH / url_path.lstrip("/")
    if re.fullmatch(r"/(links|details|prices)/\d+-[a-z0-9-]+\.json", url_path):
        return SEARCH / "dist" / url_path.lstrip("/")
    return None


class Handler(BaseHTTPRequestHandler):
    def respond(self, body: bytes, content_type: str, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self) -> None:
        path = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path)
        try:
            if path == "/health":
                self.respond(b'{"app":"card-pages","status":"ok"}', "application/json")
            elif path in {"/api/pricecharting", "/api/cardmarket"}:
                params = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                species = params.get("species", [""])[0]
                card_id = params.get("card", [""])[0]
                if not species or not card_id or len(card_id) > 200:
                    self.send_error(400)
                    return
                data = json.loads(catalog_bytes(species + ".json"))
                card = next((c for c in data["cards"] if c.get("id") == card_id), None)
                if card is None:
                    self.send_error(404)
                    return
                resolver = resolve_cardmarket if path == "/api/cardmarket" else resolve_pricecharting
                self.respond(json.dumps(resolver(card)).encode(), "application/json")
            elif path.startswith("/data/"):
                body = catalog_bytes(path[len("/data/"):])
                self.respond(body, "application/json; charset=utf-8")
            elif path.startswith("/history/"):
                self.respond(history_bytes(path[len("/history/"):]), "application/json; charset=utf-8")
            else:
                file = static_path(path)
                if not file or not file.is_file():
                    self.send_error(404)
                    return
                mime = mimetypes.guess_type(file.name)[0] or "application/octet-stream"
                if file.suffix == ".js":
                    mime = "text/javascript"
                if mime.startswith("text/") or mime == "application/json":
                    mime += "; charset=utf-8"
                self.respond(file.read_bytes(), mime)
        except (FileNotFoundError, urllib.error.HTTPError) as exc:
            self.send_error(404 if isinstance(exc, FileNotFoundError) or exc.code == 404 else 502)
        except (OSError, ValueError) as exc:
            print(f"Catalog request failed: {exc}", flush=True)
            self.respond(
                b'{"error":"Could not download card data. Check your internet connection and retry."}',
                "application/json", 502,
            )

    do_HEAD = do_GET


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--open", action="store_true", help="Open the app in your browser")
    args = parser.parse_args()
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    except OSError as exc:
        raise SystemExit(f"Could not start on port {args.port}: {exc}. Try start.ps1 -Port 8001.") from exc
    url = f"http://127.0.0.1:{server.server_port}/"
    print(f"Card search: {url}", flush=True)
    print("Card data downloads on first use. Images and live prices need internet.", flush=True)
    print("Press Ctrl+C to stop.", flush=True)
    if args.open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.", flush=True)
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
