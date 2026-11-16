import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

import local_server
import prices
import render


class WindowsCompatibilityTests(unittest.TestCase):
    def test_istanbul_date_is_portable(self):
        self.assertEqual(prices.format_date("2026-11-04T22:30:00Z"), "5 Nov 2026")

    def test_sample_images_resolve_from_json_directory(self):
        for name in ("sample", "sample_single"):
            payload = render.load_json(local_server.ROOT / name / "input.json")
            for card in payload["cards"]:
                self.assertTrue(Path(card["image"]).is_absolute())
                self.assertTrue(Path(card["image"]).is_file())

    def test_remote_image_is_not_rewritten(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "input.json"
            url = "https://example.com/card.jpg"
            path.write_text(json.dumps({"cards": [{"image": url}]}), encoding="utf-8")
            self.assertEqual(render.load_json(path)["cards"][0]["image"], url)


class LocalServerTests(unittest.TestCase):
    def test_private_files_and_traversal_are_not_served(self):
        for path in ("/.venv/pyvenv.cfg", "/prices.py", "/sample/../README.md", "/sample/../sample_single/input.json"):
            self.assertIsNone(local_server.static_path(path))
        self.assertEqual(local_server.static_path("/app.js"), local_server.SEARCH / "app.js")
        for path in ("theme.css", "binder.js", "i18n.js", "assets/pokemon-hero.webp", "assets/pokeball.svg", "assets/pullfolio-logo.webp", "assets/pullfolio-logo.svg", "assets/pullfolio-mark.svg", "assets/pullfolio-icon.svg", "assets/binder-charcoal.webp", "assets/binder-page.webp"):
            self.assertEqual(local_server.static_path("/" + path), local_server.SEARCH / path)
        self.assertIsNone(local_server.static_path("/assets/../../README.md"))
        self.assertEqual(local_server.static_path("/sample/grid.html"), local_server.ROOT / "sample/grid.html")

    def test_every_page_file_is_served_built_and_published(self):
        # A script or stylesheet the page loads but a list leaves out works on
        # this PC and breaks on Pages (or the other way round).
        import re
        page = (local_server.SEARCH / "index.html").read_text(encoding="utf-8")
        names = sorted(set(re.findall(r'(?:src|href)="([a-z0-9-]+\.(?:js|css))(?:\?v=\d+)?"', page)))
        self.assertIn("collection.js", names)
        build = (local_server.SEARCH / "build_index.py").read_text(encoding="utf-8")
        publish = (local_server.SEARCH / "publish.sh").read_text(encoding="utf-8")
        copy_line = next(line for line in publish.splitlines() if line.startswith('cp "$DIST/index.html"'))
        add_line = next(line for line in publish.splitlines() if line.startswith("git add index.html"))
        for name in names:
            with self.subTest(name=name):
                self.assertEqual(local_server.static_path("/" + name), local_server.SEARCH / name)
                self.assertTrue((local_server.SEARCH / name).is_file())
                self.assertIn('"' + name + '"', build)
                if name != "theme.css":  # copied and added on lines of its own
                    self.assertIn('"$DIST/' + name + '"', copy_line)
                    self.assertIn(" " + name + " ", add_line)

    def test_publish_refuses_without_a_full_catalog(self):
        # On a PC with no built catalog, search/publish.sh used to replace the
        # live data/ with an empty folder. It must stop before cloning.
        import shutil
        import subprocess
        bash = shutil.which("bash")
        if not bash or "system32" in bash.lower():  # WSL's launcher can't read these paths
            self.skipTest("no Git Bash here")
        script = (local_server.SEARCH / "publish.sh").as_posix()
        with tempfile.TemporaryDirectory() as directory:
            dist = Path(directory)
            (dist / "index.html").write_text("<!doctype html>", encoding="utf-8")
            env = dict(os.environ, GH_PAGES_TOKEN="not-a-token")
            for files in (0, 3):
                with self.subTest(files=files):
                    if files:
                        (dist / "data").mkdir(exist_ok=True)
                        for i in range(files):
                            (dist / "data" / f"{i}-x.json").write_text("{}", encoding="utf-8")
                        (dist / "data" / "index.json").write_text("{}", encoding="utf-8")
                    run = subprocess.run([bash, script, dist.as_posix()], env=env, capture_output=True, text=True, timeout=60)
                    self.assertEqual(run.returncode, 1, run.stdout + run.stderr)
                    self.assertIn("Refusing to publish", run.stderr)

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
