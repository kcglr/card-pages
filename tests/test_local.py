import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

import local_server


class LocalServerTests(unittest.TestCase):
    def test_private_files_and_traversal_are_not_served(self):
        for path in ("/.venv/pyvenv.cfg", "/prices.py", "/sample/../README.md", "/out/grid.html", "/cache/local-catalog/index.json"):
            self.assertIsNone(local_server.static_path(path))
        self.assertEqual(local_server.static_path("/app.js"), local_server.SEARCH / "app.js")
        for path in ("theme.css", "binder.js", "i18n.js", "assets/pullfolio-logo.svg", "assets/pullfolio-icon.svg", "assets/binder-charcoal.webp", "assets/binder-page.webp"):
            self.assertEqual(local_server.static_path("/" + path), local_server.SEARCH / path)
        self.assertIsNone(local_server.static_path("/assets/../../README.md"))
        # Removed from the site on 2026-11-17: the page no longer used them.
        self.assertIsNone(local_server.static_path("/assets/pokeball.svg"))
        for path in ("/links/134-vaporeon.json", "/details/134-vaporeon.json", "/prices/134-vaporeon.json"):
            self.assertEqual(local_server.static_path(path), local_server.SEARCH / "dist" / path.lstrip("/"))
        self.assertIsNone(local_server.static_path("/prices/../app.js"))

    def test_every_page_file_is_served_and_built(self):
        # A script or stylesheet the page loads but a list leaves out works on
        # this PC and breaks on Pages (or the other way round).
        import re
        page = (local_server.SEARCH / "index.html").read_text(encoding="utf-8")
        names = sorted(set(re.findall(r'(?:src|href)="([a-z0-9-]+\.(?:js|css))(?:\?v=\d+)?"', page)))
        self.assertIn("collection.js", names)
        build = (local_server.SEARCH / "build_site.py").read_text(encoding="utf-8")
        for name in names:
            with self.subTest(name=name):
                self.assertEqual(local_server.static_path("/" + name), local_server.SEARCH / name)
                self.assertTrue((local_server.SEARCH / name).is_file())
                self.assertIn('"' + name + '"', build)

    def test_every_built_file_exists_and_is_served(self):
        # Everything build_site.py copies to Pages (the manifest, the icons,
        # the 404 page and the share picture too) is a real file, and this
        # PC's server hands out the same one.
        import ast
        build = (local_server.SEARCH / "build_site.py").read_text(encoding="utf-8")
        tree = ast.parse(build)
        names = next(ast.literal_eval(node.value) for node in tree.body
                     if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "APP_FILES")
        self.assertIn("manifest.webmanifest", names)
        self.assertIn("404.html", names)
        for name in names:
            with self.subTest(name=name):
                self.assertTrue((local_server.SEARCH / name).is_file())
                self.assertEqual(local_server.static_path("/" + name), local_server.SEARCH / name)

    def test_the_page_links_only_to_files_that_are_built(self):
        # The manifest, the touch icon and the manifest's own icons.
        import json
        import re
        page = (local_server.SEARCH / "index.html").read_text(encoding="utf-8")
        build = (local_server.SEARCH / "build_site.py").read_text(encoding="utf-8")
        linked = re.findall(r'<link rel="(?:manifest|apple-touch-icon|icon)" href="([^"?]+)', page)
        self.assertIn("manifest.webmanifest", linked)
        manifest = json.loads((local_server.SEARCH / "manifest.webmanifest").read_text(encoding="utf-8"))
        for name in linked + [icon["src"] for icon in manifest["icons"]] + ["assets/share.png"]:
            with self.subTest(name=name):
                self.assertIn('"' + name + '"', build)
        self.assertIn("/assets/share.png", page)

    def test_invalid_catalog_path_never_fetches(self):
        with patch("local_server.urllib.request.urlopen") as fetch:
            for name in ("../index.json", "https://example.com/index.json", "1-a.json/other", "_etags.json"):
                with self.assertRaises(FileNotFoundError):
                    local_server.catalog_bytes(name)
            fetch.assert_not_called()

    def test_fresh_cache_avoids_download(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory)
            body = b'{"species":[]}'
            (cache / "index.json").write_bytes(body)
            with patch.object(local_server, "CATALOG_CACHE", cache), patch.object(local_server, "SEARCH", cache / "search"), patch("local_server.urllib.request.urlopen") as fetch:
                self.assertEqual(local_server.catalog_bytes("index.json"), body)
                fetch.assert_not_called()

    def test_stale_cache_survives_network_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = Path(directory)
            body = b'{"cards":[]}'
            saved = cache / "134-vaporeon.json"
            saved.write_bytes(body)
            os.utime(saved, (1, 1))
            with patch.object(local_server, "CATALOG_CACHE", cache), patch.object(local_server, "SEARCH", cache / "search"), patch("local_server.urllib.request.urlopen", side_effect=urllib.error.URLError("offline")):
                self.assertEqual(local_server.catalog_bytes(saved.name), body)

    def test_built_catalog_takes_priority(self):
        with tempfile.TemporaryDirectory() as directory:
            search = Path(directory)
            data = search / "dist" / "data"
            data.mkdir(parents=True)
            body = b'{"species":[]}'
            (data / "index.json").write_bytes(body)
            with patch.object(local_server, "SEARCH", search), patch("local_server.urllib.request.urlopen") as fetch:
                self.assertEqual(local_server.catalog_bytes("index.json"), body)
                fetch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
