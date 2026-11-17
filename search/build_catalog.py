#!/usr/bin/env python3
"""The site's card list, built from open sources.

Writes data/<key>.json, data/index.json and details/<key>.json (illustrator
and series) from TCGdex (the GitHub zip and, for sets newer than it, the live
API) and TCGplayer via TCGCSV (categories 3 and 85).
docs/CARD-LIST-OPTIONS.md §6 and §7 has the plan, docs/OWN-CATALOG-SWITCH.md
the switch from the PokéCottage list.

Nothing here publishes: it writes into --out and its reports. The weekly
catalog Action (.github/workflows/catalog.yml) copies data/ and details/ into
the site.

    python -I search/build_catalog.py --out cache/own-catalog/dry-run
    python -I search/build_catalog.py --offline --out ...      # caches only, no requests
    python -I search/build_catalog.py --only 134-vaporeon ...  # a few Pokémon
    python -I search/build_catalog.py --out search/dist --save-ids --strict   # the weekly build

Each run:
1. revalidates the TCGdex zip (ETag) and syncs TCGCSV (last-updated.txt, at
   most daily, only changed groups, If-Modified-Since), into cache/own-catalog/;
2. builds printings: English from TCGdex with TCGplayer filling the gaps,
   Japanese from TCGplayer with TCGdex filling the gaps;
3. applies search/catalog-overrides.json (hand fixes, each with a reason);
4. keeps today's ids through search/catalog-ids.json (the crosswalk), else
   pairs a printing with the previous catalog's, else makes a new id;
5. writes the files, the guards (shrink, per-Pokémon loss, match rate) and
   reports: build-report.json, compare-report.json (kept, lost and new
   against the previous catalog) and lost-printings.csv.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for _p in (str(HERE), str(ROOT)):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import catalog_model as cm  # noqa: E402
import catalog_sources as src  # noqa: E402

CDN = "https://tcgplayer-cdn.tcgplayer.com/product/"
TCGDEX_ASSETS = "https://assets.tcgdex.net/"
IDS_PATH = HERE / "catalog-ids.json"
OVERRIDES_PATH = HERE / "catalog-overrides.json"
PREVIOUS_DEFAULT = ROOT / "cache" / "pages-repo" / "data"
HISTORY_DEFAULT = ROOT / "cache" / "tcgcsv-history"
REGION = {"ENG": "International", "JP": "Japan", "CN": "China"}
CATEGORY = {"ENG": 3, "JP": 85}
NOT_POKEMON = re.compile(r"trainer|energy|supporter|item|stadium|tool", re.I)
MIXED_GROUP = re.compile(r"prize pack|miscellaneous|league & championship|deck exclusives|jumbo|"
                         r"trick or trade|professor program|alternate art promos|blister", re.I)
DECK_GROUP = re.compile(r"\bdeck\b|gift set|battle collection|starter set|deck kit|\bkit\b|build box|"
                        r"premium deck|collection box", re.I)
CARD_FIELDS = ("id", "name", "lang", "variant", "rarity", "set", "released", "image", "imageLarge",
               "productId", "tcgUrl", "region", "setName", "cardNumber")
log = src.log


# ---------------------------------------------------------------- species

class Species:
    """Pokémon by National Dex number, and a finder for names in product
    titles ("Team Aqua's Kyogre", "Pikachu & Zekrom GX" -> 25, 644)."""

    def __init__(self, entries: list[dict]):
        self.by_number: dict[int, dict] = {}
        self.tokens: dict[tuple, int] = {}
        for e in entries:
            n = int(e.get("number") or 0)
            if not n:
                continue
            self.by_number[n] = {"key": e["key"], "name": e.get("name") or e["key"], "slug": e.get("slug") or "",
                                 "number": n}
            self._add(e.get("name"), n)
            self._add(str(e.get("slug") or "").replace("-", " "), n)
        for n, text in ((29, "nidoran f"), (29, "nidoran female"), (32, "nidoran m"), (32, "nidoran male")):
            if n in self.by_number:
                self.tokens[tuple(text.split())] = n
        self.tokens.pop(("nidoran",), None)
        self.added: list[dict] = []

    def _add(self, name, n: int) -> None:
        toks = tuple(cm.fold(name).split())
        if toks and toks not in self.tokens:
            self.tokens[toks] = n

    def find(self, name: str) -> list[int]:
        toks = cm.fold(name).split()
        longest = max((len(t) for t in self.tokens), default=1)
        out: list[int] = []
        i = 0
        while i < len(toks):
            for size in range(min(longest, len(toks) - i), 0, -1):
                n = self.tokens.get(tuple(toks[i:i + size]))
                if n:
                    if n not in out:
                        out.append(n)
                    i += size
                    break
            else:
                i += 1
        return out

    def ensure(self, n: int, name: str) -> bool:
        """A Pokémon newer than the previous catalog gets a key of its own."""
        if n in self.by_number:
            return True
        base = re.sub(r"\s+(ex|EX|GX|V|VMAX|VSTAR|BREAK)$", "", str(name or "")).strip()
        slug = cm.fold(base).replace(" ", "-")
        if not slug:
            return False
        entry = {"key": f"{n}-{slug}", "name": base, "slug": slug, "number": n}
        self.by_number[n] = entry
        self._add(base, n)
        self.added.append(entry)
        return True


def load_previous(folder: Path | None) -> tuple[dict, dict[str, dict]]:
    """The previous catalog: its index and every Pokémon file, keyed."""
    if not folder or not (folder / "index.json").is_file():
        return {}, {}
    index = src.read_json(folder / "index.json", {}) or {}
    files = {}
    for entry in index.get("species") or []:
        data = src.read_json(folder / f"{entry['key']}.json")
        if isinstance(data, dict):
            files[entry["key"]] = data
    return index, files


# ---------------------------------------------------------------- TCGdex live API

def merge_live(tdx: dict, live: dict) -> list[dict]:
    """Adds the live API's newer sets (catalog_sources.fetch_tcgdex_live) to
    the zip's: a set the zip lacks becomes a set of its own, and cards of a
    set the zip has only in part join it. Live cards carry a name, a number
    and whether a picture exists; no Dex number, rarity or variants, so the
    Pokémon comes from the name and the printings from TCGplayer's subtypes.
    The zip's own cards are never replaced. Returns what was added."""
    added = []
    for d in live.get("sets") or []:
        lang = d.get("_lang") or "en"
        asia = lang != "en"
        path = d.get("_zipPath") or f"tcgdex-api/{lang}/{d.get('id')}"
        if path not in tdx["sets"]:
            serie = d.get("serie") or {}
            tdx["sets"][path] = {
                "id": d.get("id"), "name": {lang: d.get("name") or ""},
                "cardCount": {"official": int((d.get("cardCount") or {}).get("official") or 0)},
                "releaseDate": d.get("releaseDate") or "", "thirdParty": {},
                "serie": {"id": serie.get("id") or "", "name": {lang: serie.get("name") or ""}},
                "asia": asia, "folder": "tcgdex-api",
            }
        have = {c.get("localId") for c in tdx["cards"] if c["set"] == path}
        n = 0
        for brief in d.get("cards") or []:
            local = str(brief.get("localId") or "")
            if not local or local in have or not brief.get("name"):
                continue
            tdx["cards"].append({"name": {lang: brief["name"]}, "localId": local, "set": path, "asia": asia,
                                 "image": str(brief.get("image") or ""), "live": True})
            have.add(local)
            n += 1
        added.append({"set": d.get("id"), "name": d.get("name"), "released": d.get("releaseDate"),
                      "cardsAdded": n, "toZipSet": bool(d.get("_zipPath"))})
    return added


# ---------------------------------------------------------------- products

def index_products(tcg: dict, history: dict[str, set]) -> tuple[dict, dict, dict]:
    """Card products by id, by (group, number), and the groups by id. A card
    product has a card number, or (old Japanese sets have none) a card type
    and a rarity."""
    groups: dict[int, dict] = {}
    for cat, glist in tcg["groups"].items():
        for g in glist:
            # every use reads the cleaned day: no date rather than TCGCSV's build time
            groups[int(g["groupId"])] = {**g, "cat": int(cat), "publishedOn": group_date(g.get("publishedOn"))}
    products: dict[str, dict] = {}
    by_number: dict[tuple, list] = defaultdict(list)
    for (cat, gid), plist in tcg["products"].items():
        group_name = str((groups.get(int(gid)) or {}).get("name") or "")
        for p in plist:
            number = src.extended(p, "Number")
            ctype = src.extended(p, "Card Type") or src.extended(p, "CardType")
            rarity = src.extended(p, "Rarity")
            if not number and not (ctype and rarity):
                continue
            pid = str(p.get("productId") or "")
            parsed = cm.parse_product_name(p.get("name"))
            facts = dict(parsed["facts"])
            from_group = cm.group_facts(group_name, parsed["tags"])
            if facts.get("stamps") or facts.get("label"):  # the name says more than the group
                from_group = {k: v for k, v in from_group.items() if k == "size"}
            for k, v in from_group.items():
                facts.setdefault(k, v)
            subs = dict(tcg["subtypes"].get(pid) or {})
            for sub in history.get(pid, ()):
                subs[sub] = True
            rec = {"pid": pid, "cat": int(cat), "gid": int(gid), "name": str(p.get("name") or ""),
                   "base": parsed["base"], "facts": facts, "tags": parsed["tags"], "number": number,
                   "nkey": cm.num_key(number), "total": cm.num_total(number), "rarity": rarity, "ctype": ctype,
                   "subs": {s: v for s, v in subs.items() if s in cm.SUBTYPE_FACTS}}
            products[pid] = rec
            by_number[(int(gid), rec["nkey"])].append(pid)
    return products, by_number, groups


def set_date(meta: dict, lang: str) -> str:
    value = meta.get("releaseDate")
    if isinstance(value, dict):
        value = value.get(lang) or next(iter(value.values()), "")
    return str(value or "")[:10]


# TCGplayer dates a group at midnight ("2009-02-10T00:00:00"). A group it
# never dated (old promos, vending machine cards) comes from TCGCSV with the
# moment TCGCSV built its file ("2026-11-16T20:00:05.7404829Z") instead. That
# isn't a release date, and it moves forward every week.
GROUP_DATE = re.compile(r"\d{4}-\d\d-\d\d(T\d\d:\d\d:\d\d)?")


def group_date(value) -> str:
    """A TCGplayer group's release day ("2009-02-10"), or "" when it has none."""
    text = str(value or "")
    return text[:10] if GROUP_DATE.fullmatch(text) else ""


def days_apart(a: str, b: str) -> int:
    try:
        return abs((date.fromisoformat(a[:10]) - date.fromisoformat(b[:10])).days)
    except ValueError:
        return 99999


def loose_name(text: str) -> str:
    words = [w for w in cm.fold(text).split() if w not in {"and", "the", "pokemon", "tcg", "set", "expansion"}]
    return " ".join(words)


def map_sets(tdx: dict, products: dict, groups: dict) -> dict[str, dict]:
    """Each TCGdex set's TCGplayer groups: its own group id, groups its
    variants' product ids point at, else a group of the same name (English)
    or the same code (Japanese) released near the same day."""
    votes: dict[str, Counter] = defaultdict(Counter)
    for card in tdx["cards"]:
        ids = [str((card.get("thirdParty") or {}).get("tcgplayer") or "")]
        for v in card.get("variants") or [] if isinstance(card.get("variants"), list) else []:
            ids.append(str((v.get("thirdParty") or {}).get("tcgplayer") or ""))
        for pid in ids:
            if pid in products:
                votes[card["set"]][products[pid]["gid"]] += 1
    by_cat: dict[int, list] = defaultdict(list)
    for g in groups.values():
        by_cat[g["cat"]].append(g)
    out = {}
    for path, meta in tdx["sets"].items():
        lang = "ja" if meta.get("asia") else "en"
        cat = 85 if lang == "ja" else 3
        gids: list[int] = []
        how = []
        own = (meta.get("thirdParty") or {}).get("tcgplayer")
        if own and int(own) in groups and groups[int(own)]["cat"] == cat:
            gids.append(int(own))
            how.append("own id")
        total = sum(votes[path].values())
        for gid, n in votes[path].most_common():
            if gid not in gids and groups.get(gid, {}).get("cat") == cat and (n >= 3 or n >= 0.2 * total):
                gids.append(gid)
                how.append("product ids")
        released = set_date(meta, lang)
        if not gids:
            name = (meta.get("name") or {}).get("en") if lang == "en" else ""
            code = str(meta.get("id") or "").lower()
            for g in by_cat[cat]:
                near = not released or days_apart(released, str(g.get("publishedOn") or "")) <= (400 if lang == "ja" else 200)
                if lang == "en" and name and loose_name(cm.group_display_name(g["name"])) == loose_name(name) and near:
                    gids.append(int(g["groupId"]))
                    how.append("name")
                elif lang == "ja" and code and cm.group_code(g["name"]) == code and near:
                    gids.append(int(g["groupId"]))
                    how.append("code")
        out[path] = {"gids": gids, "how": sorted(set(how)), "lang": lang, "released": released}
    # Old Japanese groups carry no set code ("Pokemon Jungle"): a group
    # released the same day as exactly one unplaced set, and no other, is it.
    taken = {g for p in out.values() for g in p["gids"]}
    for lang, cat in (("ja", 85), ("en", 3)):
        open_sets = defaultdict(list)
        for path, placed in out.items():
            if placed["lang"] == lang and not placed["gids"] and placed["released"]:
                open_sets[placed["released"]].append(path)
        open_groups = defaultdict(list)
        for g in by_cat[cat]:
            if int(g["groupId"]) not in taken:
                open_groups[str(g.get("publishedOn") or "")[:10]].append(int(g["groupId"]))
        for day, paths in open_sets.items():
            if len(paths) == 1 and len(open_groups.get(day) or []) == 1:
                out[paths[0]]["gids"] = open_groups[day]
                out[paths[0]]["how"] = ["release date"]
    return out


# ---------------------------------------------------------------- printings

def names_agree(a: str, b: str) -> bool:
    fa, fb = cm.fold(a), cm.fold(b)
    if not fa or not fb:
        return True
    if fa == fb or fa.startswith(fb + " ") or fb.startswith(fa + " "):
        return True
    return bool(set(fa.split()) & set(fb.split()) - {"ex", "gx", "v", "dark", "light", "m"})


def variant_facts(card: dict, lang: str) -> tuple[list[dict], bool]:
    """A TCGdex card's variants as facts, and whether it had a variant list."""
    variants = card.get("variants")
    out = []
    if isinstance(variants, list):
        for v in variants:
            if not isinstance(v, dict):
                continue
            langs = v.get("languages")
            if langs and lang not in langs:
                continue
            f = cm.facts_from_tcgdex(v)
            f["_pid"] = str((v.get("thirdParty") or {}).get("tcgplayer") or "")
            out.append(f)
        return out, bool(out)
    if isinstance(variants, dict):
        if variants.get("normal"):
            out.append({"finish": "normal"})
        if variants.get("holo"):
            out.append({"finish": "holo"})
        if variants.get("reverse"):
            out.append({"finish": "reverse"})
        if variants.get("firstEdition"):
            out.append({"finish": "holo" if variants.get("holo") and not variants.get("normal") else "normal",
                        "edition": "1st"})
        for f in out:
            f["_pid"] = ""
        return out, bool(out)
    return [], False


def ctx_for(facts_list: list[dict], set_id: str, lang: str, released: str = "") -> dict:
    return {"set_id": set_id, "lang": lang, "year": str(released or "")[:4],
            "has_plain_holo": any(f.get("finish") == "holo" and cm.plain(f) and not f.get("edition")
                                  and not f.get("run") for f in facts_list),
            "has_first_normal": any(f.get("edition") == "1st" and f.get("finish") == "normal" for f in facts_list)}


def jp_name(card: dict, species: Species) -> str:
    """An English name for a Japanese TCGdex card no TCGplayer product names:
    its Pokémon's English name and the mechanic at the end of the Japanese
    one (ex, GX, V, VMAX, ...)."""
    names = [species.by_number[n]["name"] for n in card.get("dexId") or [] if n in species.by_number]
    ja = str((card.get("name") or {}).get("ja") or "")
    tail = re.search(r"(VMAX|VSTAR|V-UNION|V|GX|EX|ex|BREAK|LV\.X|☆|δ|◇|Prism Star)\s*$", ja)
    text = " & ".join(names) or ja
    if ja.startswith("M") and tail and tail.group(1) == "EX":
        text = "M " + text
    if tail:
        text += " " + tail.group(1)
    return text.strip()


class Builder:
    def __init__(self, tdx: dict, tcg: dict, history: dict, species: Species, langs=("ENG", "JP")):
        self.tdx = tdx
        self.species = species
        self.langs = langs
        self.products, self.by_number, self.groups = index_products(tcg, history)
        self.setmap = map_sets(tdx, self.products, self.groups)
        self.used: set[str] = set()
        self.units: list[dict] = []
        self.report = {"skippedCards": Counter(), "unplacedSets": [], "unplacedGroups": [], "notes": [],
                       "dexFromName": Counter()}
        self.serie_names = {}
        for meta in tdx["sets"].values():
            if not meta.get("asia"):
                sid = (meta.get("serie") or {}).get("id")
                if sid:
                    self.serie_names[sid.lower()] = (meta["serie"].get("name") or {}).get("en") or ""

    # -- one TCGdex card
    def tcgdex_unit(self, card: dict, lang: str) -> dict | None:
        code = "ja" if lang == "JP" else "en"
        meta = self.tdx["sets"].get(card["set"]) or {}
        name = str((card.get("name") or {}).get(code) or "")
        set_name = str((meta.get("name") or {}).get(code) or "")
        if not name or not set_name:
            return None
        if str((meta.get("serie") or {}).get("id") or "").lower() == "tcgp" or "Pocket" in str(meta.get("folder")):
            self.report["skippedCards"][f"{lang} TCG Pocket (digital)"] += 1
            return None
        category = card.get("category")  # live-API cards come without one
        if category and category != "Pokemon":
            self.report["skippedCards"][f"{lang} not a Pokémon"] += 1
            return None
        placed = self.setmap.get(card["set"]) or {}
        gids = placed.get("gids") or []
        local = str(card.get("localId") or "")
        nkey = cm.num_key(local)
        dex = [n for n in card.get("dexId") or [] if isinstance(n, int) and n > 0]
        if not dex:
            # TCGdex adds Dex numbers to a new set some time after its cards
            # (Delta Reign had none on 2026-11-17): the Pokémon in the name,
            # or for Japanese names the Pokémon of TCGplayer's card at that number
            if lang == "ENG":
                dex = self.species.find(name)
            else:
                found = {tuple(self.species.find(self.products[pid]["base"]))
                         for gid in gids for pid in self.by_number.get((gid, nkey), [])}
                found.discard(())
                dex = list(next(iter(found))) if len(found) == 1 else []
            if dex:
                self.report["dexFromName"][lang] += 1
        dex = [n for n in dex if self.species.ensure(n, name if lang == "ENG" else "")]
        if not dex:
            self.report["skippedCards"][f"{lang} no Dex number" if category else f"{lang} not a Pokémon"] += 1
            return None
        facts_list, detailed = variant_facts(card, code)
        whole_set = self.set_wide_stamps().get(card["set"]) or set()
        for f in facts_list:  # a stamp every card of the set has ("30th Anniversary") is the set, not a version
            if whole_set & set(f.get("stamps") or ()):
                f["stamps"] = [x for x in f["stamps"] if x not in whole_set]
        card_pid = str((card.get("thirdParty") or {}).get("tcgplayer") or "")
        official = int((meta.get("cardCount") or {}).get("official") or 0)

        def fits(p: dict) -> bool:
            if p["total"] and official and p["total"] != official and nkey.isdigit() and int(nkey) <= official:
                return False  # "25/100" is not card 25 of a 108-card set
            if lang == "ENG":
                return names_agree(name, p["base"])
            found = self.species.find(p["base"])  # Japanese names: same Pokémon
            return not found or bool(set(found) & set(dex))

        cands = [p for p in (self.products[pid] for gid in gids for pid in self.by_number.get((gid, nkey), [])) if fits(p)]
        if not cands and gids:  # old Japanese products have no number: the set's only one of this Pokémon
            loose = [self.products[pid] for gid in gids for pid in self.by_number.get((gid, ""), [])]
            loose = [p for p in loose if set(self.species.find(p["base"])) == set(dex)]
            if len({cm.fold(p["base"]) for p in loose}) == 1 and self.unique_in_set(card, dex):
                cands = loose
        if not category and cands and all(NOT_POKEMON.search(p["ctype"] or "") for p in cands):
            self.report["skippedCards"][f"{lang} not a Pokémon"] += 1  # a trainer named after a Pokémon
            return None
        plain_cands = [p for p in cands if not p["facts"]]
        main = card_pid if card_pid in self.products else ""
        if not main and len(plain_cands) == 1:
            main = plain_cands[0]["pid"]
        for f in facts_list:
            pid = f.pop("_pid", "")
            if pid not in self.products:
                pid = ""
            f["pid"] = pid
            for k, v in (self.products[pid]["facts"] if pid else {}).items():
                if k != "finish" and not f.get(k):  # TCGdex points a variant at "(Poke Ball Pattern)" etc.
                    f[k] = list(v) if isinstance(v, list) else v
        for f in facts_list:  # a print run or an error shares the plain card's product
            if f["pid"]:
                continue
            if not (f.get("stamps") or f.get("size") or f.get("special") or f.get("foil") in cm.FOIL_LABEL):
                sib = next((g["pid"] for g in facts_list if g["pid"] and g.get("finish") == f.get("finish")
                            and not g.get("stamps") and not g.get("size")), "")
                if not sib and f.get("finish") == "reverse":  # Japanese mirror holos are products of their own
                    mirror = [p["pid"] for p in cands if p["facts"] == {"finish": "reverse"}]
                    sib = mirror[0] if len(mirror) == 1 else ""
                f["pid"] = sib or main
            else:
                want = cm.label_for({k: v for k, v in f.items() if k != "pid"})
                hits = [p["pid"] for p in cands if p["facts"] and cm.label_for({**f, **p["facts"]}) == want]
                if len(set(hits)) == 1:
                    f["pid"] = hits[0]
        if not facts_list:
            prod = self.products.get(main)
            if prod and prod["subs"]:
                facts_list = [{**cm.SUBTYPE_FACTS[s], "pid": main} for s in sorted(prod["subs"])]
            else:
                facts_list = [{"finish": cm.default_finish(card.get("rarity"), name), "pid": main}]
        set_id = str(meta.get("id") or "")
        released = set_date(meta, code) or (str((self.groups.get(gids[0]) or {}).get("publishedOn") or "") if gids else "")
        ctx = ctx_for(facts_list, set_id, lang, released)
        printings: dict[str, dict] = {}
        for f in facts_list:
            label = cm.label_for(f, ctx)
            if label in printings:
                printings[label]["pid"] = printings[label]["pid"] or f.get("pid", "")
                continue
            printings[label] = {"label": label, "facts": f, "pid": f.get("pid", ""), "from": "tcgdex"}
        # TCGplayer subtypes and suffixed products TCGdex doesn't list
        covered: dict[str, set] = defaultdict(set)
        for p in printings.values():
            if p["pid"]:
                covered[p["pid"]].add(cm.subtype_for(p["facts"], self.products[p["pid"]]["subs"]))
        for pid in list(covered) + ([main] if main and main not in covered else []):
            prod = self.products[pid]
            base = next((p["facts"] for p in printings.values() if p["pid"] == pid), {})
            keep = {k: base[k] for k in ("run", "stamps", "size", "foil", "special") if base.get(k)}
            for sub, priced in sorted(prod["subs"].items()):
                if sub in covered[pid] or (detailed and not priced):
                    continue
                f = {**cm.SUBTYPE_FACTS[sub], **keep, **prod["facts"]}
                label = cm.label_for(f, ctx)
                if label not in printings:
                    printings[label] = {"label": label, "facts": f, "pid": pid, "from": "tcgplayer subtype"}
        linked = {p["pid"] for p in printings.values() if p["pid"]}
        for prod in cands:
            if prod["pid"] in linked or not prod["facts"]:
                continue
            for sub in sorted(prod["subs"]) or [""]:
                f = {**(cm.SUBTYPE_FACTS.get(sub) or {"finish": cm.default_finish(prod["rarity"], prod["base"])}),
                     **prod["facts"]}
                label = cm.label_for(f, ctx)
                if label not in printings:
                    printings[label] = {"label": label, "facts": f, "pid": prod["pid"], "from": "tcgplayer product"}
        rarity = ""
        prod = self.products.get(main) or next((self.products[p["pid"]] for p in printings.values() if p["pid"]), None)
        if prod and prod["rarity"]:
            rarity = prod["rarity"]
        else:
            rarity = cm.rarity_name(card.get("rarity"))
        group = self.groups.get(prod["gid"]) if prod else (self.groups.get(gids[0]) if gids else None)
        if lang == "JP":
            display_set = cm.group_display_name(group["name"]) if group else set_name
            display_name = prod["base"] if prod and len(dex) == 1 else jp_name(card, self.species)
            if prod and len(dex) > 1:
                display_name = prod["base"]
        else:
            display_set = set_name
            display_name = name
        number = prod["number"] if prod and prod["nkey"] == nkey else self.number_text(local, meta)
        serie = meta.get("serie") or {}
        unit = {
            "lang": lang, "dex": dex, "name": display_name, "setName": display_set, "number": number,
            "nkey": nkey, "total": cm.num_total(number) or official,
            "released": set_date(meta, code) or (str(group.get("publishedOn") or "")[:10] if group else ""),
            "rarity": rarity, "artist": str(card.get("illustrator") or ""),
            "series": self.series_name(serie, lang), "set_id": set_id, "src": f"d:{set_id}/{local}",
            "setkeys": {f"d:{set_id}"} | ({f"g:{g}" for g in gids}),
            "tcgdex": {"lang": code, "serie": str(serie.get("id") or ""), "set": set_id, "local": local,
                       "image": card.get("image")},  # live-API cards say whether a picture exists
            "main": main, "group": group["name"] if group else "", "printings": list(printings.values()),
        }
        self.used |= {p["pid"] for p in unit["printings"] if p["pid"]}
        return unit

    def set_wide_stamps(self) -> dict[str, set]:
        """Stamps that at least 80% of a set's cards carry on every variant:
        McDonald's sets, 30th Celebration and the like."""
        if not hasattr(self, "_set_stamps"):
            per_set: dict[str, Counter] = defaultdict(Counter)
            cards = Counter()
            for c in self.tdx["cards"]:
                facts, _ = variant_facts(c, "ja" if c.get("asia") else "en")
                cards[c["set"]] += 1
                if facts:
                    for stamp in set.intersection(*(set(f.get("stamps") or ()) for f in facts)):
                        per_set[c["set"]][stamp] += 1
            self._set_stamps = {path: {st for st, n in counts.items() if n >= 0.8 * cards[path]}
                                for path, counts in per_set.items() if cards[path] >= 4}
            self._set_stamps = {k: v for k, v in self._set_stamps.items() if v}
        return self._set_stamps

    def unique_in_set(self, card: dict, dex: list[int]) -> bool:
        """Whether the card is its set's only card of these Pokémon."""
        if not hasattr(self, "_per_set"):
            self._per_set = Counter()
            for c in self.tdx["cards"]:
                self._per_set[(c["set"], tuple(sorted(c.get("dexId") or [])))] += 1
        return self._per_set[(card["set"], tuple(sorted(dex)))] == 1

    def number_text(self, local: str, meta: dict) -> str:
        official = (meta.get("cardCount") or {}).get("official")
        if local.isdigit() and official and not re.search(r"promo|-p$", str(meta.get("id") or ""), re.I):
            return f"{local}/{int(official):0{len(local)}d}" if len(local) > 1 else f"{local}/{official}"
        return local

    def series_name(self, serie: dict, lang: str) -> str:
        names = serie.get("name") or {}
        if lang == "ENG":
            return str(names.get("en") or "")
        sid = str(serie.get("id") or "").lower()
        jp_series = {"pmcg": "Original", "neo": "Neo", "vs": "VS", "web": "Web", "e": "e-Series", "adv": "ADV",
                     "pcg": "PCG", "dp": "Diamond & Pearl", "dpt": "Diamond & Pearl", "l": "LEGEND",
                     "bw": "Black & White", "xy": "XY", "sm": "Sun & Moon", "s": "Sword & Shield",
                     "sv": "Scarlet & Violet", "m": "Mega Evolution"}
        return jp_series.get(sid) or self.serie_names.get(sid) or ""

    # -- stamped and other versions TCGplayer files in mixed groups
    def attach_strays(self, lang: str) -> None:
        """A product in "Prize Pack Series Cards", "Miscellaneous Cards &
        Products" or "League & Championship Cards" is a version of a card of
        its own set ("Vaporeon - 22/98 (Cosmos Holo)" is Ancient Origins
        22/98). Where exactly one TCGdex card has its name, number and set
        size, it becomes a printing of that card, as today's catalog files it."""
        cat = CATEGORY[lang]
        index: dict[tuple, list] = defaultdict(list)
        def promo(nkey: str) -> bool:  # "SWSH039", "SM60", "XY120": numbers that are unique on their own
            return bool(re.fullmatch(r"[A-Z]{2,5}\d{1,4}", nkey or ""))

        for unit in self.units:
            if unit["lang"] != lang:
                continue
            if unit.get("total"):
                index[(cm.fold(unit["name"]), unit["nkey"], unit["total"])].append(unit)
            if promo(unit["nkey"]):  # "SM86" names the card without a set size
                index[(cm.fold(unit["name"]), unit["nkey"], 0)].append(unit)
        attached = 0
        for pid, prod in self.products.items():
            if prod["cat"] != cat or pid in self.used or not (prod["total"] or promo(prod["nkey"])):
                continue
            if not MIXED_GROUP.search(str(self.groups[prod["gid"]].get("name") or "")):
                continue  # a Battle Academy or deck product is a card of its own set
            hits = index.get((cm.fold(prod["base"]), prod["nkey"], 0 if promo(prod["nkey"]) else prod["total"])) or []
            if len(hits) != 1:
                continue
            unit = hits[0]
            labels = {p["label"] for p in unit["printings"]}
            ctx = ctx_for([p["facts"] for p in unit["printings"]], unit["set_id"], lang, unit["released"])
            for sub in sorted(prod["subs"]) or [""]:
                f = {**(cm.SUBTYPE_FACTS.get(sub) or {"finish": cm.default_finish(prod["rarity"], prod["base"])}),
                     **prod["facts"]}
                label = cm.label_for(f, ctx)
                if label not in labels:
                    unit["printings"].append({"label": label, "facts": f, "pid": pid, "from": "tcgplayer other group"})
                    labels.add(label)
            self.used.add(pid)
            attached += 1
        self.report["notes"].append(f"{lang}: {attached} products from other groups filed under their card")

    # -- TCGplayer products no TCGdex card took
    def tcgplayer_units(self, lang: str) -> list[dict]:
        cat = CATEGORY[lang]
        clusters: dict[tuple, list] = defaultdict(list)
        for pid, prod in self.products.items():
            if prod["cat"] != cat or pid in self.used:
                continue
            clusters[(prod["gid"], prod["nkey"], cm.fold(prod["base"]))].append(prod)
        units = []
        for (gid, nkey, _), prods in clusters.items():
            prods.sort(key=lambda p: (bool(p["facts"]), int(p["pid"])))
            first = prods[0]
            if NOT_POKEMON.search(first["ctype"] or ""):
                self.report["skippedCards"][f"{lang} TCGplayer not a Pokémon"] += len(prods)
                continue
            dex = self.species.find(first["base"])
            if not dex:
                self.report["skippedCards"][f"{lang} TCGplayer no Pokémon in the name"] += len(prods)
                continue
            group = self.groups[gid]
            deck = lang == "JP" and DECK_GROUP.search(group["name"] or "")
            facts_all = []
            for prod in prods:
                for sub in sorted(prod["subs"]) or [""]:
                    base = cm.SUBTYPE_FACTS.get(sub) or {"finish": cm.default_finish(prod["rarity"], prod["base"])}
                    facts_all.append({**base, **prod["facts"], "pid": prod["pid"]})
            ctx = ctx_for(facts_all, "", lang, str(group.get("publishedOn") or ""))
            printings: dict[str, dict] = {}
            for f in facts_all:
                label = cm.label_for(f, ctx)
                if deck and cm.plain(f) and f.get("finish") != "reverse" and not f.get("edition"):
                    label = cm.group_display_name(group["name"])
                    if label in printings and printings[label]["facts"].get("finish") != f.get("finish"):
                        label += " (Holo)" if f.get("finish") == "holo" else ""
                if label not in printings:
                    printings[label] = {"label": label, "facts": f, "pid": f["pid"], "from": "tcgplayer"}
            units.append({
                "lang": lang, "dex": dex, "name": first["base"], "setName": cm.group_display_name(group["name"]),
                "number": first["number"], "nkey": nkey, "released": str(group.get("publishedOn") or "")[:10],
                "rarity": first["rarity"], "artist": "", "series": "", "set_id": "", "src": f"p:{first['pid']}",
                "setkeys": {f"g:{gid}"}, "tcgdex": None, "group": group["name"], "printings": list(printings.values()),
            })
        return units

    def build(self) -> list[dict]:
        for lang in self.langs:
            code = "ja" if lang == "JP" else "en"
            for card in self.tdx["cards"]:
                if bool(card.get("asia")) != (lang == "JP"):
                    continue
                unit = self.tcgdex_unit(card, lang)
                if unit:
                    self.units.append(unit)
            if lang == "ENG":
                self.attach_strays(lang)
            self.units.extend(self.tcgplayer_units(lang))
            for path, placed in self.setmap.items():
                meta = self.tdx["sets"][path]
                if str((meta.get("serie") or {}).get("id") or "").lower() == "tcgp" or "Pocket" in str(meta.get("folder")):
                    continue  # TCG Pocket is digital: left out on purpose
                if placed["lang"] == code and not placed["gids"] and (meta.get("name") or {}).get(code):
                    self.report["unplacedSets"].append({"lang": lang, "set": meta.get("id"), "name": meta["name"][code],
                                                        "released": placed["released"]})
        placed_gids = {g for p in self.setmap.values() for g in p["gids"]}
        cards_in = Counter(p["gid"] for p in self.products.values())
        for gid, g in sorted(self.groups.items()):
            if gid not in placed_gids and cards_in.get(gid):
                self.report["unplacedGroups"].append({"cat": g["cat"], "group": gid, "name": g["name"],
                                                      "published": str(g.get("publishedOn") or "")[:10],
                                                      "cardProducts": cards_in[gid]})
        return self.units


# ---------------------------------------------------------------- printings -> site cards

def tcgdex_picture(unit: dict) -> str:
    """The card's folder on TCGdex's asset server, "" when there is none.
    Live-API cards say whether TCGdex has a picture; for zip cards it is
    built from the series, set and number."""
    t = unit.get("tcgdex")
    if not t:
        return ""
    if t.get("image") is not None:
        return t["image"].rstrip("/") + "/" if t["image"] else ""
    if t["serie"] and t["set"] and t["local"]:
        return f"{TCGDEX_ASSETS}{t['lang']}/{t['serie']}/{t['set']}/{t['local']}/"
    return ""


def picture(unit: dict, pid: str, main: str = "") -> tuple[str, str]:
    """(list picture, large picture) of one printing, as pullfolio.app does
    it (decided 2026-11-17, CARD-LIST-OPTIONS.md §6.4):

    - English: TCGdex's picture of the card (low.webp, high.webp), else
      TCGplayer's. A printing that is a TCGplayer product of its own, not the
      card's main product (a stamp, a Poké Ball pattern, a jumbo), keeps
      TCGplayer's picture, which shows it.
    - Japanese: TCGplayer's (_in_400x400, _in_1000x1000), else TCGdex's.

    Reverse holos, 1st Editions and print runs on the card's own product
    show the plain card, with their label and the foil effect."""
    tcgdex = tcgdex_picture(unit)
    own_product = bool(pid and main and pid != main)
    if unit["lang"] == "ENG" and tcgdex and not own_product:
        return tcgdex + "low.webp", tcgdex + "high.webp"
    if pid:
        return CDN + pid + "_in_400x400.jpg", CDN + pid + "_in_1000x1000.jpg"
    if tcgdex:
        return tcgdex + "low.webp", tcgdex + "high.webp"
    return "", ""


def printing_rows(units: list[dict]) -> dict[int, list[dict]]:
    """Each Pokémon's printings, before ids: site fields plus what ids and
    reports need (underscored)."""
    out: dict[int, list[dict]] = defaultdict(list)
    for unit in units:
        pids = Counter(p["pid"] for p in unit["printings"] if p["pid"])
        main = unit.get("main") or (pids.most_common(1)[0][0] if pids else "")
        for p in unit["printings"]:
            image, large = picture(unit, p["pid"], main)
            for n in unit["dex"]:
                out[n].append({
                    "name": unit["name"], "lang": unit["lang"], "variant": p["label"],
                    "rarity": cm.rarity_text(p["label"], unit["rarity"]),
                    "set": " · ".join(x for x in (unit["setName"], unit["number"]) if x),
                    "released": unit["released"], "image": image, "imageLarge": large, "productId": p["pid"],
                    "tcgUrl": f"https://www.tcgplayer.com/product/{p['pid']}" if p["pid"] else "",
                    "region": REGION[unit["lang"]], "setName": unit["setName"], "cardNumber": unit["number"],
                    "_nk": f"{unit['lang']}|{unit['src']}|{p['label']}" if not unit["src"].startswith("p:")
                           else f"{unit['lang']}|p:{p['pid'] or unit['src'][2:]}|{p['label']}",
                    "_nkey": unit["nkey"], "_setkeys": sorted(unit["setkeys"]), "_from": p["from"],
                    "_finish": p["facts"].get("finish", ""), "_edition": p["facts"].get("edition", ""),
                    "_artist": unit["artist"], "_series": unit["series"],
                    "_setcode": unit["set_id"], "_group": unit["group"],
                })
    return out


# ---------------------------------------------------------------- ids

def old_code(card_id: str) -> str:
    """"134-base2-12-firstEdition" -> "base2"."""
    match = re.fullmatch(r"\d+-(.+)-[^-]+-[^-]+", str(card_id or ""))
    return match.group(1) if match else ""


# Pairing a new printing with today's, strictest first. There is no rule on
# the product or the set and number alone: two printings that share a
# product but differ in finish, edition or stamp are different cards, and
# pairing them would point a saved staff-stamped card at the plain one.
RULES = ("crosswalk", "product+label", "set+number+label", "product+kind", "set+number+kind",
         "product+shape", "set+number+shape", "product+edition", "set+number+edition", "product alone")
# The last two leave out holo-or-not (never reverse, edition or stamp): today's
# ids often end in "-normal" for holo cards, and many old TCGplayer products
# have no subtype, so one side's finish is a guess. "product alone" pairs a
# product only when each side lists it once in all ("Movie Stamp" today,
# "Standard" new, for the same TCGplayer card): a product with a plain and a
# stamped printing on either side never pairs this way.


def learn_codes(new_by_key: dict, old_by_key: dict) -> dict[str, Counter]:
    """Which of today's set codes ("base2", "jpn_b02") each new set key
    ("d:base2", "g:604") stands for, from printings with the same product and label."""
    votes: dict[str, Counter] = defaultdict(Counter)
    for key, rows in new_by_key.items():
        old = old_by_key.get(key) or []
        index = defaultdict(list)
        for c in old:
            if c.get("productId"):
                index[(str(c["productId"]), c["variant"])].append(c)
        for r in rows:
            hits = index.get((r["productId"], r["variant"])) if r["productId"] else None
            if hits and len(hits) == 1:
                for sk in r["_setkeys"]:
                    votes[sk][old_code(hits[0]["id"])] += 1
    learn_codes_by_name(new_by_key, old_by_key, votes)
    return votes


SET_WORDS_IGNORED = {"pokemon", "the", "and", "of", "card", "cards", "tcg", "set", "half", "deck", "promo", "promos"}


def set_words(name: str) -> set[str]:
    words = set(cm.fold(re.sub(r"&", " and ", name or "")).replace(":", " ").split())
    return {w for w in words if w not in SET_WORDS_IGNORED} or words


def learn_codes_by_name(new_by_key: dict, old_by_key: dict, votes: dict[str, Counter]) -> None:
    """Set codes for sets whose cards today have no product id (trainer
    kits, "Pokémon Art Academy Competition", e-Reader sample cards): an old
    code that shares cards (same name and number) with the new set and
    whose set name has most of the new set's words ("HS trainer Kit
    (Raichu)" ~ "HS Trainer Kit: Raichu Half Deck"). Only the best code, and
    only when it clearly wins."""
    claimed = {code for c in votes.values() for code in c}
    shared: dict[str, Counter] = defaultdict(Counter)
    set_names: dict[str, str] = {}
    old_names: dict[str, str] = {}
    for key, rows in new_by_key.items():
        old_index = defaultdict(set)
        for c in old_by_key.get(key) or []:
            code = old_code(c["id"])
            if code and code not in claimed:
                old_index[(c["lang"], cm.fold(c["name"]), cm.num_key(c.get("cardNumber")))].add(code)
                old_names.setdefault(code, c.get("setName") or "")
        for r in rows:
            for sk in r["_setkeys"]:
                if sk in votes:
                    continue
                set_names.setdefault(sk, r["setName"])
                for code in old_index.get((r["lang"], cm.fold(r["name"]), r["_nkey"]), ()):
                    shared[sk][code] += 1
    for sk, codes in shared.items():
        mine = set_words(set_names.get(sk, ""))
        scored = []
        for code, n in codes.items():
            theirs = set_words(old_names.get(code, ""))
            overlap = len(mine & theirs) / max(1, min(len(mine), len(theirs)))
            scored.append((overlap, n, code))
        scored.sort(reverse=True)
        if scored and scored[0][0] >= 0.6 and (len(scored) == 1 or scored[1][:2] < scored[0][:2]):
            votes[sk][scored[0][2]] += max(2, scored[0][1])


def codes_for(row: dict, votes: dict[str, Counter]) -> set[str]:
    out = set()
    for sk in row["_setkeys"]:
        c = votes.get(sk)
        if not c:
            continue
        total = sum(c.values())
        # one vote is enough when it is the only one: a product and label that match once
        out |= {code for code, n in c.items() if n >= 0.25 * total and (n >= 2 or len(c) == 1)}
    if row["lang"] == "ENG" and row["_setcode"]:
        out.add(row["_setcode"].lower())
        out.add(re.sub(r"[^a-z0-9]", "", row["_setcode"].lower()))  # "sm3.5" -> "sm35"
    return out


def pair(rows: list[dict], old: list[dict], votes: dict, crosswalk: dict) -> tuple[dict, dict]:
    """New printings of one Pokémon paired with today's: {row index: (old
    card, rule)}. Each rule pairs only where exactly one card on each side
    fits, so nothing is guessed."""
    paired: dict[int, tuple] = {}
    taken: set[str] = set()
    old_by_id = {c["id"]: c for c in old}
    for i, r in enumerate(rows):
        cid = crosswalk.get(r["_nk"])
        if cid and cid not in taken:
            paired[i] = (old_by_id.get(cid) or {"id": cid}, "crosswalk")
            taken.add(cid)
    # A label's wording can change while the printing stays the same (a
    # corrected year turned "Expansion Stamp" into "PRERELEASE Stamp"). A
    # card or product with one printing in the crosswalk and one now keeps
    # its id.
    def source(nk: str) -> str:
        return "|".join(nk.split("|", 2)[:2])
    walk_by_source: dict[str, list] = defaultdict(list)
    for nk, cid in crosswalk.items():
        walk_by_source[source(nk)].append(cid)
    rows_by_source: dict[str, list] = defaultdict(list)
    for i, r in enumerate(rows):
        rows_by_source[source(r["_nk"])].append(i)
    for key, idxs in rows_by_source.items():
        cids = walk_by_source.get(key) or []
        if len(idxs) == 1 and len(cids) == 1 and idxs[0] not in paired and cids[0] not in taken:
            paired[idxs[0]] = (old_by_id.get(cids[0]) or {"id": cids[0]}, "crosswalk")
            taken.add(cids[0])
    for r in rows:
        r["_codes"] = codes_for(r, votes)

    def facts_of(c: dict, new: bool):
        """(product, label, set codes, number key, shape, distinct words)."""
        if new:
            return (c["productId"], c["variant"], c["_codes"], c["_nkey"],
                    cm.shape(c["variant"], finish=c["_finish"] or "normal", edition=c["_edition"]),
                    cm.distinct_words(c["variant"]))
        suffix = str(c["id"]).rsplit("-", 1)[-1]
        return (str(c.get("productId") or ""), c["variant"], {old_code(c["id"])}, cm.num_key(c.get("cardNumber")),
                cm.shape(c["variant"], suffix=suffix), cm.distinct_words(c["variant"], suffix))

    def key_fn(rule: str, c: dict, new: bool):
        pid, label, codes, nkey, form, words = facts_of(c, new)
        lang = c["lang"]
        if rule == "product+shape":
            return [(lang, pid, form)] if pid else []
        if rule == "product+edition":
            return [(lang, pid, cm.loose_shape(form), words)] if pid else []
        if rule == "set+number+edition":
            return [(lang, code, nkey, cm.loose_shape(form), words) for code in codes] if nkey else []
        if rule == "set+number+shape":
            return [(lang, code, nkey, form) for code in codes] if nkey else []
        if rule == "product+label":
            return [(lang, pid, label)] if pid else []
        if rule == "set+number+label":
            return [(lang, code, nkey, label) for code in codes] if nkey else []
        if rule == "product+kind":
            return [(lang, pid, cm.family(label))] if pid else []
        if rule == "set+number+kind":
            return [(lang, code, nkey, cm.family(label)) for code in codes] if nkey else []
        return []

    old_per_pid = Counter(str(c.get("productId") or "") for c in old if c.get("lang") != "CN")
    old_per_card = Counter((c["lang"], old_code(c["id"]), cm.num_key(c.get("cardNumber"))) for c in old)
    new_per_pid = Counter(r["productId"] for r in rows)

    for rule in RULES[1:]:
        if rule == "product alone":
            # each side lists the product once, the old card is its set's only
            # printing of that number, and edition and distinct words agree
            alone_old = {(c["lang"], str(c["productId"])): c for c in old if c.get("productId") and c["id"] not in taken
                         and c.get("lang") != "CN" and old_per_pid[str(c["productId"])] == 1
                         and old_per_card[(c["lang"], old_code(c["id"]), cm.num_key(c.get("cardNumber")))] == 1}
            for i, r in enumerate(rows):
                c = alone_old.get((r["lang"], r["productId"]))
                if not c or i in paired or new_per_pid[r["productId"]] != 1 or c["id"] in taken:
                    continue
                _, _, _, _, form_new, words_new = facts_of(r, True)
                _, _, _, _, form_old, words_old = facts_of(c, False)
                if form_new[0] == form_old[0] and words_new == words_old:
                    paired[i] = (c, rule)
                    taken.add(c["id"])
            continue
        old_index = defaultdict(list)
        for c in old:
            if c["id"] not in taken and c.get("lang") != "CN":
                for k in key_fn(rule, c, False):
                    old_index[k].append(c)
        new_index = defaultdict(list)
        for i, r in enumerate(rows):
            if i not in paired:
                for k in key_fn(rule, r, True):
                    new_index[k].append(i)
        for k, idxs in new_index.items():
            olds = old_index.get(k) or []
            if len(set(idxs)) == 1 and len(olds) == 1 and olds[0]["id"] not in taken and idxs[0] not in paired:
                paired[idxs[0]] = (olds[0], rule)
                taken.add(olds[0]["id"])
    return paired, {c["id"]: c for c in old if c["id"] not in taken}


def mint_id(row: dict, number: int, votes: dict, taken: set[str]) -> str:
    code = ""
    for sk in row["_setkeys"]:
        c = votes.get(sk)
        if c:
            code = c.most_common(1)[0][0]
            break
    if not code:
        if row["_setcode"]:
            raw = re.sub(r"[^a-z0-9]", "", row["_setcode"].lower())
            code = raw if row["lang"] == "ENG" else "jpn_" + raw
        else:
            gk = next((sk for sk in row["_setkeys"] if sk.startswith("g:")), "g:0")
            code = ("tcgp" if row["lang"] == "ENG" else "jpn_tcgp") + gk[2:]
    num = re.sub(r"[^A-Za-z0-9]", "", row["_nkey"]) or "0"
    base = f"{number}-{code}-{num}-{cm.suffix_for(row['variant'], row['_finish'])}"
    cid, n = base, 2
    while cid in taken:
        cid, n = f"{base}{n}", n + 1
    return cid


def assign_ids(rows_by_number: dict[int, list], species: Species, previous: dict[str, dict],
               crosswalk: dict, only: set[str] | None = None) -> tuple[dict, dict, dict]:
    """Ids for every printing. Returns (cards by key, pairs report, new
    crosswalk). Set codes are learned from every Pokémon; `only` limits the
    pairing to some (trial runs)."""
    new_by_key = {species.by_number[n]["key"]: rows for n, rows in rows_by_number.items() if n in species.by_number}
    old_by_key = {k: (v.get("cards") or []) for k, v in previous.items()}
    votes = learn_codes(new_by_key, old_by_key)
    if only:
        new_by_key = {k: v for k, v in new_by_key.items() if k in only}
    out: dict[str, list] = {}
    pairs: dict[str, dict] = {}
    new_walk: dict[str, dict] = {}
    for key, rows in sorted(new_by_key.items()):
        number = species.by_number[int(key.split("-", 1)[0])]["number"]
        old = old_by_key.get(key) or []
        paired, lost = pair(rows, old, votes, crosswalk.get(key) or {})
        taken = {c["id"] for c in old} | {c[0]["id"] for c in paired.values()}
        cards = []
        seen_ids: set[str] = set()
        for i, r in enumerate(rows):
            if i in paired and paired[i][0]["id"] not in seen_ids:
                cid, rule = paired[i][0]["id"], paired[i][1]
            else:
                cid, rule = mint_id(r, number, votes, taken | seen_ids), "new"
            seen_ids.add(cid)
            taken.add(cid)
            r["id"] = cid
            r["_rule"] = rule
            r["_old"] = paired[i][0] if i in paired else None
            cards.append(r)
        out[key] = cards
        pairs[key] = {"lost": list(lost.values())}
        new_walk[key] = {r["_nk"]: r["id"] for r in cards}
    return out, pairs, new_walk


# ---------------------------------------------------------------- overrides

def apply_overrides(cards_by_key: dict[str, list], overrides: dict, species: Species) -> list[str]:
    """Hand fixes from search/catalog-overrides.json. Each entry needs a
    "why"; entries without one are refused and listed."""
    notes = []
    for entry in overrides.get("remove") or []:
        if not entry.get("why"):
            notes.append(f"remove {entry.get('id')}: refused, no reason given")
            continue
        for key, cards in cards_by_key.items():
            cards_by_key[key] = [c for c in cards if c["id"] != entry.get("id")]
    for entry in overrides.get("change") or []:
        if not entry.get("why"):
            notes.append(f"change {entry.get('id')}: refused, no reason given")
            continue
        for cards in cards_by_key.values():
            for c in cards:
                if c["id"] == entry.get("id"):
                    c.update({k: v for k, v in (entry.get("fields") or {}).items() if k in CARD_FIELDS and k != "id"})
                    c["_from"] = "override"
    for n, entry in enumerate(overrides.get("add") or []):
        key = str(entry.get("species") or "")
        if not entry.get("why") or not entry.get("id") or key not in cards_by_key and not species_key_known(key, species):
            notes.append(f"add #{n}: refused, needs species, id and why")
            continue
        card = {k: str(entry.get(k) or "") for k in CARD_FIELDS}
        card["region"] = card["region"] or REGION.get(card["lang"], "")
        card["set"] = card["set"] or " · ".join(x for x in (card["setName"], card["cardNumber"]) if x)
        card.update({"_from": "override", "_rule": "override", "_old": None, "_artist": str(entry.get("artist") or ""),
                     "_series": str(entry.get("series") or "")})
        cards_by_key.setdefault(key, [])
        if any(c["id"] == card["id"] for c in cards_by_key[key]):
            notes.append(f"add #{n}: refused, id {card['id']} is taken")
            continue
        cards_by_key[key].append(card)
    return notes


def species_key_known(key: str, species: Species) -> bool:
    return any(s["key"] == key for s in species.by_number.values())


# ---------------------------------------------------------------- writing

def sort_key(c: dict):
    order = {"normal": 0, "holo": 1, "reverse": 2}
    return (c.get("released") or "9999", c.get("lang") != "JP", c.get("setName") or "",
            (cm.num_key(c.get("cardNumber")).zfill(8)), order.get(c.get("_finish"), 3), c.get("variant") or "", c["id"])


def write_outputs(out: Path, cards_by_key: dict[str, list], species: Species, carry: dict[str, list]) -> dict:
    data_dir, details_dir = out / "data", out / "details"
    data_dir.mkdir(parents=True, exist_ok=True)
    details_dir.mkdir(parents=True, exist_ok=True)
    index_species = []
    total = with_pid = 0
    for entry in sorted(species.by_number.values(), key=lambda s: s["number"]):
        key = entry["key"]
        rows = sorted(cards_by_key.get(key) or [], key=sort_key) + list(carry.get(key) or [])
        if not rows:
            continue
        cards = [{k: c.get(k, "") for k in CARD_FIELDS} for c in rows]
        unique = len({(c["lang"], c["setName"], c["cardNumber"], c["name"]) for c in cards})
        data = {"key": key, "name": entry["name"], "slug": entry["slug"] or key.split("-", 1)[1],
                "number": entry["number"], "counts": {"cards": unique, "variants": len(cards)}, "cards": cards}
        src.write_json(data_dir / f"{key}.json", data)
        details = {}
        for c in rows:
            d = {}
            if c.get("_artist"):
                d["a"] = c["_artist"]
            if c.get("_series"):
                d["s"] = c["_series"]
            if d:
                details[c["id"]] = d
        src.write_json(details_dir / f"{key}.json", {"cards": details})
        total += len(cards)
        with_pid += sum(1 for c in cards if c["productId"])
        index_species.append({"key": key, "name": entry["name"], "slug": data["slug"], "number": entry["number"],
                              "cards": unique, "variants": len(cards)})
    index = {"updated": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "species": index_species,
             "counts": {"species": len(index_species), "variants": total, "withProductId": with_pid}}
    src.write_json(data_dir / "index.json", index, pretty=True)
    return index


# ---------------------------------------------------------------- reports

KINDS = ("Normal or holo", "Reverse holo", "1st Edition and print runs", "Reverse holo patterns",
         "Deck and product exclusives", "Stamps and event promos", "Special foils", "Jumbo", "Error cards",
         "Other labels")


def kind_of(label: str) -> str:
    """The plan's grouping of labels (§2), by keywords."""
    t = cm.fold(label)
    if "jumbo" in t:
        return "Jumbo"
    if re.search(r"no symbol|no rarity|error|misprint|missing|wrong|ink\b|insufficient|blue line", t):
        return "Error cards"
    if re.search(r"1st edition|first edition|shadowless|print|unlimited|1999", t):
        return "1st Edition and print runs"
    if re.search(r"ball holo|team rocket holo|energy symbol", t):
        return "Reverse holo patterns"
    if re.fullmatch(r"reverse holo( cosmos)?", t):
        return "Reverse holo"
    if re.search(r"deck|starter|gym|kit\b|box|gift|battle collection|set ex|collection", t):
        return "Deck and product exclusives"
    if re.search(r"stamp|staff|prerelease|league|championship|play pokemon|center|calendar|winner|anniversary|"
                 r"movie|gamestop|eb games|trick or trade|professor|promo|celebration|corocoro|meiji|mcdonald", t):
        return "Stamps and event promos"
    if re.search(r"cosmos|cracked ice|starlight|sheen|tinsel|glossy|galaxy|sequin|hd holo|vertical line|holo\b.+", t) \
            and t not in ("holo", "reverse holo"):
        return "Special foils"
    if t in ("standard", "holo", "non holo", "normal", "reverse holo"):
        return "Normal or holo" if t != "reverse holo" else "Reverse holo"
    return "Other labels"


def compare(previous: dict[str, dict], cards_by_key: dict[str, list], pairs: dict, carry_cn: bool) -> dict:
    """Kept, lost and new against today's catalog, by language, kind and Pokémon."""
    by_lang = defaultdict(lambda: Counter())
    by_kind = defaultdict(lambda: defaultdict(Counter))
    by_pokemon = defaultdict(Counter)
    rules = defaultdict(Counter)
    pid = defaultdict(Counter)
    pid_diffs = []
    label_diffs = Counter()
    lost_rows = []
    for key, data in previous.items():
        for c in data.get("cards") or []:
            by_lang[c["lang"]]["today"] += 1
    for key, cards in cards_by_key.items():
        for c in cards:
            old = c.get("_old")
            if old and old.get("lang"):
                lang = old["lang"]
                by_lang[lang]["kept"] += 1
                by_kind[lang][kind_of(old["variant"])]["kept"] += 1
                by_pokemon[key]["kept"] += 1
                rules[lang][c["_rule"]] += 1
                op, np_ = str(old.get("productId") or ""), c["productId"]
                state = ("same" if op == np_ else "different") if op and np_ else \
                        ("both empty" if not op and not np_ else ("only today" if op else "only new"))
                pid[lang][state] += 1
                if state in ("different", "only today") and len(pid_diffs) < 20000:
                    pid_diffs.append({"key": key, "id": c["id"], "lang": lang, "label": c["variant"],
                                      "set": c["setName"], "number": c["cardNumber"], "today": op, "new": np_,
                                      "rule": c["_rule"]})
                if old["variant"] != c["variant"]:
                    label_diffs[(lang, old["variant"], c["variant"])] += 1
            elif c.get("_rule") == "new":
                lang = c["lang"]
                by_lang[lang]["new"] += 1
                by_kind[lang][kind_of(c["variant"])]["new"] += 1
                by_pokemon[key]["new"] += 1
    for key, info in pairs.items():
        for c in info["lost"]:
            if c.get("lang") == "CN" and carry_cn:
                continue
            by_lang[c["lang"]]["lost"] += 1
            by_kind[c["lang"]][kind_of(c["variant"])]["lost"] += 1
            by_pokemon[key]["lost"] += 1
            by_pokemon[key]["lostCN"] += c.get("lang") == "CN"
            lost_rows.append({"key": key, **{k: c.get(k, "") for k in ("id", "lang", "variant", "name", "setName",
                                                                       "cardNumber", "productId", "released")},
                              "kind": kind_of(c["variant"])})
    for key, data in previous.items():  # Pokémon the new build has no file for
        if key not in cards_by_key:
            for c in data.get("cards") or []:
                if c.get("lang") == "CN" and carry_cn:
                    continue
                by_lang[c["lang"]]["lost"] += 1
                by_kind[c["lang"]][kind_of(c["variant"])]["lost"] += 1
                by_pokemon[key]["lost"] += 1
                by_pokemon[key]["lostCN"] += c.get("lang") == "CN"
                lost_rows.append({"key": key, **{k: c.get(k, "") for k in ("id", "lang", "variant", "name", "setName",
                                                                           "cardNumber", "productId", "released")},
                                  "kind": kind_of(c["variant"])})
    for key, data in previous.items():
        by_pokemon[key]["today"] = len(data.get("cards") or [])
        by_pokemon[key]["todayCN"] = sum(1 for c in data.get("cards") or [] if c.get("lang") == "CN")
    langs = {}
    for lang, c in sorted(by_lang.items()):
        today = c["today"]
        langs[lang] = {"today": today, "kept": c["kept"], "lost": c["lost"], "new": c["new"],
                       "keptShare": round(c["kept"] / today, 4) if today else None}
    kinds = {lang: {k: dict(by_kind[lang][k]) for k in KINDS if by_kind[lang].get(k)} for lang in sorted(by_kind)}
    def eng_jp(v: dict) -> tuple[int, int]:  # Chinese is left out unless it is carried over
        if carry_cn:
            return v["lost"], v["today"]
        return v["lost"] - v.get("lostCN", 0), v["today"] - v.get("todayCN", 0)

    worst = sorted(((k, v) for k, v in by_pokemon.items() if eng_jp(v)[1]),
                   key=lambda kv: (-(eng_jp(kv[1])[0] / eng_jp(kv[1])[1]), -eng_jp(kv[1])[0]))
    return {
        "languages": langs, "kinds": kinds,
        "pairingRules": {k: dict(v) for k, v in rules.items()},
        "productIds": {k: dict(v) for k, v in pid.items()},
        "labelChanges": [{"lang": l, "today": a, "new": b, "printings": n} for (l, a, b), n in label_diffs.most_common(300)],
        "pokemonMostLost": [{"key": k, **v} for k, v in worst[:60]],
        "pokemon": {k: dict(v) for k, v in sorted(by_pokemon.items())},
        "_lost": lost_rows, "_pidDiffs": pid_diffs,
    }


def guards(previous_index: dict, new_index: dict, comparison: dict, allow_shrink: bool,
           previous_rate: float | None, new_rate: float | None, carry_cn: bool) -> list[dict]:
    """The checks a weekly run must pass before it may publish (plan §7)."""
    out = []
    old = (previous_index or {}).get("counts") or {}
    new = new_index.get("counts") or {}
    for k in ("species", "variants"):
        if old.get(k):
            ok = new.get(k, 0) >= old[k] * 0.95 or allow_shrink
            out.append({"guard": f"{k} may shrink by at most 5%", "today": old[k], "new": new.get(k, 0),
                        "ok": ok, "allowShrink": allow_shrink})
    bad = []
    for key, v in comparison["pokemon"].items():
        # Chinese has no open source; without --carry-chinese it is left out
        # here and reported on its own, so the guard shows the other losses.
        today = v.get("today", 0) - (0 if carry_cn else v.get("todayCN", 0))
        lost = v.get("lost", 0) - (0 if carry_cn else v.get("lostCN", 0))
        if today and lost > 0.2 * today:
            bad.append(key)
    out.append({"guard": "no Pokémon may lose more than 20% of its printings" +
                ("" if carry_cn else " (English and Japanese)"), "failing": len(bad),
                "examples": bad[:25], "ok": not bad or allow_shrink, "allowShrink": allow_shrink})
    if previous_rate is not None and new_rate is not None:
        out.append({"guard": "TCGplayer match rate may drop by at most 2 points (English and Japanese)",
                    "today": round(previous_rate * 100, 2), "new": round(new_rate * 100, 2),
                    "ok": new_rate >= previous_rate - 0.02})
    return out


def match_rate(cards: list[dict]) -> float | None:
    rows = [c for c in cards if c.get("lang") in ("ENG", "JP")]
    return sum(1 for c in rows if c.get("productId")) / len(rows) if rows else None


def write_reports(out: Path, report: dict, comparison: dict) -> None:
    lost = comparison.pop("_lost")
    diffs = comparison.pop("_pidDiffs")
    src.write_json(out / "compare-report.json", comparison, pretty=True)
    src.write_json(out / "build-report.json", report, pretty=True)
    with (out / "lost-printings.csv").open("w", encoding="utf-8", newline="") as fh:
        fields = ["key", "lang", "kind", "variant", "name", "setName", "cardNumber", "productId", "released", "id"]
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for row in sorted(lost, key=lambda r: (r["lang"], r["kind"], r["key"], r["setName"], r["cardNumber"])):
            w.writerow(row)
    with (out / "product-id-differences.csv").open("w", encoding="utf-8", newline="") as fh:
        fields = ["key", "lang", "label", "set", "number", "today", "new", "rule", "id"]
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for row in diffs:
            w.writerow(row)


# ---------------------------------------------------------------- main

def load_ids(path: Path) -> dict:
    data = src.read_json(path, {}) or {}
    return data.get("ids") or {}


def save_ids(path: Path, walk: dict) -> None:
    src.write_json(path, {"version": 1, "about": "Card id crosswalk for search/build_catalog.py: per Pokémon, a "
                          "printing's source key (language|card|label) -> the id it has on the site. Keeps saved "
                          "binder cards matched (docs/CARD-LIST-OPTIONS.md §6.2).", "ids": walk})


def run(args) -> dict:
    out = Path(args.out).resolve()
    if (ROOT / "cache" / "pages-repo") in out.parents or out == ROOT / "cache" / "pages-repo":
        raise SystemExit("refusing to write into cache/pages-repo")
    out.mkdir(parents=True, exist_ok=True)
    started = time.time()
    http = src.Http()
    fetch = {}
    tdx_folder = src.CACHE / "tcgdex"
    tcg_folder = src.CACHE / "tcgcsv"
    zip_path = Path(args.tcgdex_zip) if args.tcgdex_zip else tdx_folder / "cards-database.zip"
    if not args.offline:
        if not args.tcgdex_zip:
            fetch["tcgdex"] = {k: str(v) for k, v in src.fetch_tcgdex_zip(tdx_folder, http).items()}
        fetch["tcgcsv"] = src.sync_tcgcsv(tcg_folder, http, force=args.force_sync)
    log("Reading TCGdex…")
    tdx = src.parse_tcgdex_zip(zip_path, tdx_folder / "parsed.json.gz")
    # sets newer than the zip, or missing from it: one request per new set, cached
    live = src.fetch_tcgdex_live(src.CACHE / "tcgdex-api", None if args.offline else http, tdx, "en")
    live_added = merge_live(tdx, live)
    fetch["tcgdexLive"] = {"requests": live["requests"], "failed": live["failed"]}
    fetch["requests"] = http.count
    log("Reading TCGCSV…")
    tcg = src.load_tcgcsv(tcg_folder)
    history: dict[str, set] = {}
    for folder in args.history or ():
        src.history_subtypes(Path(folder), out=history)
    previous_index, previous = load_previous(Path(args.previous) if args.previous else None)
    species = Species(previous_index.get("species") or [])
    builder = Builder(tdx, tcg, history, species)
    log("Building printings…")
    units = builder.build()
    rows = printing_rows(units)
    crosswalk = load_ids(Path(args.ids))
    log("Giving ids…")
    only = set(args.only or ())
    cards_by_key, pairs, new_walk = assign_ids(rows, species, previous, crosswalk, only)
    if only:
        previous = {k: v for k, v in previous.items() if k in only}
    overrides = src.read_json(Path(args.overrides), {}) or {}
    override_notes = apply_overrides(cards_by_key, overrides, species)
    # Chinese printings came only from PokéCottage, and no open source has
    # them (TCGdex's Simplified Chinese sets list no cards), so none are kept.
    carry: dict[str, list] = {}
    index = write_outputs(out, cards_by_key, species, carry)
    src.write_json(out / "pairing.json.gz", {key: [
        [c["id"], c.get("_rule", ""), c["lang"], c["variant"], c["setName"], c["cardNumber"], c["productId"],
         c.get("_from", ""), (c.get("_old") or {}).get("variant", ""), c.get("_nk", "")] for c in cards]
        for key, cards in cards_by_key.items()})
    lic = tdx.get("license") or ""
    (out / "THIRD_PARTY_NOTICES.txt").write_text(
        "Card data: TCGdex cards-database, https://github.com/tcgdex/cards-database, and TCGdex's API, "
        "https://api.tcgdex.net\n\n" + lic +
        "\n\nPictures: TCGdex (English first) and TCGplayer (Japanese first; English when TCGdex has none).\n"
        "Prices and product ids: TCGplayer, via TCGCSV (https://tcgcsv.com).\n"
        "Cardmarket links: TCGdex's Cardmarket product mappings (the same licence as above).\n", encoding="utf-8")
    save_ids(out / "catalog-ids.json", new_walk)
    if args.save_ids:
        save_ids(Path(args.ids), new_walk)
    comparison = compare(previous, cards_by_key, pairs, False)
    all_new = [c for cards in cards_by_key.values() for c in cards]
    all_old = [c for d in previous.values() for c in d.get("cards") or []]
    checks = guards(previous_index if not args.only else {}, index, comparison, args.allow_shrink,
                    match_rate(all_old), match_rate(all_new), False)
    sources = Counter((c["lang"], c.get("_from", "")) for c in all_new)
    report = {
        "built": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "seconds": round(time.time() - started),
        "out": str(out), "fetch": fetch, "counts": index["counts"],
        "byLanguage": dict(Counter(c["lang"] for c in all_new)),
        "bySource": {f"{l} {s}": n for (l, s), n in sorted(sources.items())},
        "tcgdex": {"cards": len(tdx["cards"]), "parseErrors": len(tdx["errors"]), "sha256": tdx["sha256"]},
        "tcgplayer": {"cardProducts": len(builder.products), "usedProducts": len(builder.used),
                      "groups": len(builder.groups)},
        "setsPlacedBy": dict(Counter(h for p in builder.setmap.values() for h in (p["how"] or ["unplaced"]))),
        "unplacedSets": builder.report["unplacedSets"], "unplacedGroups": builder.report["unplacedGroups"],
        "skipped": dict(builder.report["skippedCards"]), "newPokemon": species.added,
        "overrides": {"applied": {k: len(overrides.get(k) or []) for k in ("add", "change", "remove")},
                      "notes": override_notes},
        "guards": checks, "chineseCarried": sum(len(v) for v in carry.values()),
        "newest": newest_sets(builder),
        "tcgdexLive": {"added": live_added, "olderNotAdded": live["older"]},
        "dexFromName": dict(builder.report["dexFromName"]),
        "pictures": picture_sources(all_new),
    }
    write_reports(out, report, comparison)
    report["comparison"] = {"languages": comparison["languages"]}
    return report


def picture_sources(cards: list[dict]) -> dict:
    """How many printings of each language take their picture from where."""
    out = Counter()
    for c in cards:
        url = c.get("image") or ""
        where = ("TCGdex" if url.startswith(TCGDEX_ASSETS) else "TCGplayer" if url.startswith(CDN)
                 else "none" if not url else "other")
        out[f"{c['lang']} {where}"] += 1
    return dict(sorted(out.items()))


def newest_sets(builder: Builder, per_language: int = 10) -> list[dict]:
    """The latest TCGplayer groups of each language with how many printings
    they gave and whether a TCGdex set matched them: new releases arriving
    on their own."""
    out = []
    counts = Counter()
    with_tcgdex = Counter()
    for unit in builder.units:
        for g in unit["setkeys"]:
            if g.startswith("g:"):
                counts[g] += len(unit["printings"])
                if unit.get("tcgdex"):
                    with_tcgdex[g] += len(unit["printings"])
    for cat, lang in ((3, "ENG"), (85, "JP")):
        # a day that five or more groups share is TCGplayer re-dating old groups, not a release
        days = Counter(str(g.get("publishedOn") or "")[:10] for g in builder.groups.values() if g["cat"] == cat)
        groups = [(gid, g) for gid, g in builder.groups.items() if g["cat"] == cat and counts.get(f"g:{gid}")
                  and days[str(g.get("publishedOn") or "")[:10]] < 5]
        groups.sort(key=lambda kv: (str(kv[1].get("publishedOn") or ""), kv[0]), reverse=True)
        for gid, g in groups[:per_language]:
            out.append({"lang": lang, "group": g["name"], "published": str(g.get("publishedOn") or "")[:10],
                        "printings": counts[f"g:{gid}"], "fromTcgdex": with_tcgdex.get(f"g:{gid}", 0)})
    return out


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", required=True, help="output folder (never cache/pages-repo)")
    parser.add_argument("--previous", default=str(PREVIOUS_DEFAULT),
                        help="today's catalog data/ folder: species keys, id pairing and the comparison")
    parser.add_argument("--ids", default=str(IDS_PATH), help="the id crosswalk to read")
    parser.add_argument("--save-ids", action="store_true", help="write the updated crosswalk back to --ids")
    parser.add_argument("--overrides", default=str(OVERRIDES_PATH))
    parser.add_argument("--history", nargs="*", default=[str(HISTORY_DEFAULT)],
                        help="folders of price history used as subtype evidence: the weekly extracts "
                             "(cache/tcgcsv-history) and/or the published history/ files")
    parser.add_argument("--tcgdex-zip", default="", help="use this zip (the Cardmarket step's) instead of downloading")
    parser.add_argument("--offline", action="store_true", help="no requests; use the caches as they are")
    parser.add_argument("--force-sync", action="store_true", help="ignore TCGCSV's daily limit and saved dates")
    parser.add_argument("--only", nargs="*", help="species keys to build")
    parser.add_argument("--allow-shrink", action="store_true",
                        help="one-time: allow the switch's shrink (overall and per Pokémon)")
    parser.add_argument("--strict", action="store_true", help="exit with an error when a guard fails")
    args = parser.parse_args(argv)
    report = run(args)
    log(json.dumps({k: report[k] for k in ("counts", "byLanguage", "guards", "comparison")}, ensure_ascii=False, indent=1))
    failing = [g["guard"] for g in report["guards"] if not g["ok"]]
    if args.strict and failing:
        raise SystemExit("guards failed, not publishing: " + "; ".join(failing))


if __name__ == "__main__":
    main()
