"""What saved binder cards would do if the site switched to our own list.

Every card in today's catalog becomes a saved copy (as My binder saves
it: its id and snapshot), and search/collection-core.js's reconcile() runs it
against the new list in headless Chrome, as the site would. Writes
binder-check.json to the build's output folder: per language, how many copies
find their card by id, by a fallback rule (moved to a new id), or not at all.

    .venv/Scripts/python.exe -X utf8 search/check_catalog_binder.py --new cache/own-catalog/dry-run

No network; reads files only.
"""
import argparse
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

RUN = """async ([core, batch]) => {
  const module = { exports: {} };
  new Function("module", "exports", core)(module, module.exports);
  const C = module.exports;
  const out = [];
  for (const [key, today, fresh] of batch) {
    const counts = C.pidCounts(today);
    const copies = today.map((c, i) => ({ uid: String(i), card: c.id, species: key, snap: C.snapOf(c, counts) }));
    const byUid = {};
    C.reconcile(copies, { key: key, cards: fresh }).forEach(p => { byUid[p.uid] = p; });
    copies.forEach((copy, i) => {
      const p = byUid[copy.uid];
      const kind = !p ? "id" : p.kind === "refresh" ? "id" : p.kind;
      out.push([key, today[i].id, today[i].lang, kind, p && p.rule || "", p && p.fields && p.fields.card || ""]);
    });
  }
  return out;
}"""


def main(argv=None) -> dict:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--new", required=True, help="build output folder (with data/)")
    parser.add_argument("--previous", default=str(ROOT / "cache" / "pages-repo" / "data"))
    args = parser.parse_args(argv)
    new_dir = Path(args.new) / "data"
    old_dir = Path(args.previous)
    index = json.loads((old_dir / "index.json").read_text(encoding="utf-8"))
    batches, batch = [], []
    for entry in index["species"]:
        key = entry["key"]
        today = json.loads((old_dir / f"{key}.json").read_text(encoding="utf-8")).get("cards") or []
        path = new_dir / f"{key}.json"
        fresh = json.loads(path.read_text(encoding="utf-8")).get("cards") or [] if path.is_file() else []
        batch.append([key, today, fresh])
        if len(batch) == 50:
            batches.append(batch)
            batch = []
    if batch:
        batches.append(batch)

    sys.path.insert(0, str(ROOT / "tests"))
    from playwright.sync_api import sync_playwright
    from test_js_modules import launch
    core = (HERE / "collection-core.js").read_text(encoding="utf-8")
    rows = []
    with sync_playwright() as pw:
        browser = launch(pw)
        page = browser.new_page()
        for b in batches:
            rows.extend(page.evaluate(RUN, [core, b]))
        browser.close()

    totals: dict[str, Counter] = defaultdict(Counter)
    moved_examples = defaultdict(list)
    for key, cid, lang, kind, rule, to in rows:
        label = kind if kind != "moved" else f"moved by {rule}"
        totals[lang][label] += 1
        if kind == "moved" and len(moved_examples[rule]) < 40:
            moved_examples[rule].append({"species": key, "from": cid, "to": to})
    report = {
        "copies": len(rows),
        "byLanguage": {lang: dict(c) for lang, c in sorted(totals.items())},
        "movedExamples": dict(moved_examples),
        "note": "id: the copy finds its card by id. moved: a fallback rule (set and number, name, product) "
                "found a card with another id and the copy would move to it. unmatched: kept, shown as not "
                "in the catalog.",
    }
    (Path(args.new) / "binder-check.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({"copies": report["copies"], "byLanguage": report["byLanguage"]}, ensure_ascii=False, indent=1))
    return report


if __name__ == "__main__":
    main()
