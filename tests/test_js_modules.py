"""Runs the node:test files of the browser modules in headless Chrome.

This PC has no Node.js, but Playwright and Chrome are already set up
(requirements.txt). A small stand-in for `node:test`, `node:assert/strict` and
`require()` runs each test file as written, so `node --test tests` would run
the same files where Node is installed.
"""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TESTS = Path(__file__).resolve().parent

# Test files written for this runner. Each may require modules under search/
# and JSON under tests/fixtures/.
JS_TESTS = ["price-pick.test.js", "collection-core.test.js", "collection-sync.test.js", "price-history.test.js",
            "image-fallback.test.js", "price-fallback.test.js", "collection-supabase.test.js",
            "account.test.js", "scan-core.test.js"]

SHIM = r"""
async (sources) => {
  function fail(message) { const e = new Error(message); e.name = "AssertionError"; throw e; }
  function show(v) { try { return JSON.stringify(v); } catch (e) { return String(v); } }
  function same(a, b) {
    if (Object.is(a, b)) return true;
    if (typeof a !== "object" || typeof b !== "object" || !a || !b) return false;
    if (Array.isArray(a) !== Array.isArray(b)) return false;
    if (Object.getPrototypeOf(a) !== Object.getPrototypeOf(b)) return false;
    const ka = Object.keys(a), kb = Object.keys(b);
    if (ka.length !== kb.length) return false;
    return ka.every(k => Object.prototype.hasOwnProperty.call(b, k) && same(a[k], b[k]));
  }
  const assert = {
    ok(v, m) { if (!v) fail(m || "expected a truthy value, got " + show(v)); },
    equal(a, b, m) { if (!Object.is(a, b)) fail(m || show(a) + " !== " + show(b)); },
    strictEqual(a, b, m) { assert.equal(a, b, m); },
    notEqual(a, b, m) { if (Object.is(a, b)) fail(m || "both are " + show(a)); },
    notStrictEqual(a, b, m) { assert.notEqual(a, b, m); },
    deepEqual(a, b, m) { if (!same(a, b)) fail(m || show(a) + " does not deep-equal " + show(b)); },
    deepStrictEqual(a, b, m) { assert.deepEqual(a, b, m); },
    notDeepStrictEqual(a, b, m) { if (same(a, b)) fail(m || "both are " + show(a)); },
    match(s, re, m) { if (!re.test(s)) fail(m || show(s) + " does not match " + re); },
    doesNotMatch(s, re, m) { if (re.test(s)) fail(m || show(s) + " matches " + re); },
    throws(fn, expected, m) {
      try { fn(); } catch (e) {
        if (expected instanceof RegExp && !expected.test(String(e && e.message))) fail(m || "wrong error: " + e.message);
        return;
      }
      fail(m || "expected an error");
    },
    async rejects(p, m) {
      try { await (typeof p === "function" ? p() : p); } catch (e) { return; }
      fail(m || "expected a rejection");
    }
  };
  const tests = [];
  function test(name, fn) { tests.push({ name, fn }); }
  test.test = test;
  const cache = {};
  function load(path) {
    if (cache[path]) return cache[path].exports;
    if (!(path in sources)) throw new Error("not available to the test runner: " + path);
    const module = { exports: {} };
    cache[path] = module;
    if (path.endsWith(".json")) { module.exports = JSON.parse(sources[path]); return module.exports; }
    new Function("module", "exports", "require", sources[path])(module, module.exports, req);
    return module.exports;
  }
  function req(name) {
    if (name === "node:test") return test;
    if (name === "node:assert/strict" || name === "node:assert") return assert;
    return load(name.replace(/^\.\.\/search\//, "search/").replace(/^\.\/fixtures\//, "tests/fixtures/"));
  }
  load("__test__");
  const results = [];
  for (const t of tests) {
    try { await t.fn(); results.push({ name: t.name, ok: true }); }
    catch (e) { results.push({ name: t.name, ok: false, error: String(e && e.stack || e) }); }
  }
  return results;
}
"""


def sources_for(test_file: Path) -> dict:
    sources = {"__test__": test_file.read_text(encoding="utf-8")}
    for path in sorted((ROOT / "search").glob("*.js")):
        sources["search/" + path.name] = path.read_text(encoding="utf-8")
    for path in sorted((TESTS / "fixtures").glob("*.json")):
        sources["tests/fixtures/" + path.name] = path.read_text(encoding="utf-8")
    return sources


def secure_page(page):
    """An empty https page, answered here, never fetched: about:blank isn't a
    secure context, so it has no crypto.subtle (search/account.js's PKCE)."""
    page.route(TEST_ORIGIN + "/**", lambda route: route.fulfill(
        status=200, content_type="text/html", body="<!doctype html><title>JS tests</title>"))
    page.goto(TEST_ORIGIN + "/")


TEST_ORIGIN = "https://js-tests.invalid"


def launch(playwright):
    try:
        return playwright.chromium.launch(channel="chrome", headless=True)
    except Exception:
        return playwright.chromium.launch(headless=True)


class BrowserModuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise unittest.SkipTest("Playwright is not installed")
        cls.pw = sync_playwright().start()
        try:
            cls.browser = launch(cls.pw)
        except Exception as exc:  # no Chrome or Chromium here
            cls.pw.stop()
            raise unittest.SkipTest(f"no browser for the JS tests: {exc}")

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()

    def run_file(self, name: str):
        page = self.browser.new_page()
        try:
            secure_page(page)
            results = page.evaluate(SHIM, sources_for(TESTS / name))
        finally:
            page.close()
        self.assertTrue(results, f"{name} defined no tests")
        failed = [r for r in results if not r["ok"]]
        if failed:
            self.fail(f"{len(failed)} of {len(results)} failed in {name}:\n\n" +
                      "\n\n".join(f"FAILED: {r['name']}\n{r['error']}" for r in failed))
        return results

    def test_files(self):
        for name in JS_TESTS:
            with self.subTest(file=name):
                self.run_file(name)


if __name__ == "__main__":
    unittest.main()
