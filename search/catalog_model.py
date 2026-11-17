"""Facts about a printing, and the labels and ids the site already uses.

A printing is a card in one finish or variant. Both sources describe it with
facts (TCGdex: finish, stamps, foil, print run, size; TCGplayer: a subtype
and a name suffix such as "(Poke Ball Pattern)"). The label the site shows
("Reverse Holo", "1st Edition", "Poké Ball Holo") is made from those facts,
in the words today's catalog uses, so the binder's findCard() and
search/price-pick.js keep working unchanged (docs/CARD-LIST-OPTIONS.md §6.2).
"""
from __future__ import annotations

import re
import unicodedata

# ---------------------------------------------------------------- text helpers


def fold(text) -> str:
    """Plain lower-case letters and digits: "Farfetch'd" -> "farfetch d",
    "Nidoran♀" -> "nidoran f", "Flabébé" -> "flabebe"."""
    value = str(text or "").replace("♀", " f ").replace("♂", " m ")
    value = value.replace("☆", " star ").replace("★", " star ")
    value = re.sub(r"[δ]", " delta ", value)
    value = unicodedata.normalize("NFKD", value)
    value = "".join(ch for ch in value if not unicodedata.combining(ch)).lower()
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def num_key(value) -> str:
    """A card number compared across sources: the part before "/", upper
    case, digits without leading zeros. "023/048" -> "23", "SVP 152" ->
    "SVP152", "TG01/TG30" -> "TG1", "152/SV-P" -> "152", "SV049" -> "SV49"."""
    text = str(value or "").strip().upper()
    if not text:
        return ""
    left = text.split("/")[0].replace(" ", "").replace("#", "")
    match = re.fullmatch(r"([A-Z]*)-?0*(\d+)([A-Z]*)", left)
    if match:
        return match.group(1) + match.group(2) + match.group(3)
    return re.sub(r"[^A-Z0-9]", "", left)


def num_total(value) -> int:
    """The printed set size after "/": "023/048" -> 48; 0 when there is none."""
    match = re.search(r"/\s*0*(\d+)\s*$", str(value or ""))
    return int(match.group(1)) if match else 0


def pretty_set_name(name: str) -> str:
    """TCGplayer spells Pokémon without the accent; today's catalog doesn't."""
    return re.sub(r"\bPokemon\b", "Pokémon", str(name or "")).strip()


def group_display_name(name: str) -> str:
    """"SV2a: Pokemon Card 151" -> "Pokémon Card 151"; English group names
    such as "SV03.5: 151" keep only what follows the code."""
    text = str(name or "").strip()
    match = re.match(r"^[A-Za-z0-9.\-]{1,12}:\s+(.+)$", text)
    if match:
        text = match.group(1)
    return pretty_set_name(text)


def group_code(name: str) -> str:
    """The set code TCGplayer puts before a colon, lower case: "SV2a"."""
    match = re.match(r"^([A-Za-z0-9.\-]{1,12}):\s", str(name or "").strip())
    return match.group(1).lower() if match else ""


def camel(label: str) -> str:
    words = re.findall(r"[A-Za-z0-9]+", fold(label))
    if not words:
        return "variant"
    out = words[0] + "".join(w[:1].upper() + w[1:] for w in words[1:])
    return out if not out[0].isdigit() else "v" + out


# ---------------------------------------------------------------- facts

FINISHES = ("normal", "holo", "reverse")

# Foils that make a printing of their own, with the label used today.
FOIL_LABEL = {
    "cosmos": "Cosmos Holo", "cracked-ice": "Cracked Ice Holo", "pokeball": "Poké Ball Holo",
    "masterball": "Master Ball Holo", "greatball": "Great Ball Holo", "ultraball": "Ultra Ball Holo",
    "duskball": "Dusk Ball Holo", "loveball": "Love Ball Holo", "friendball": "Friend Ball Holo",
    "quickball": "Quick Ball Holo", "team-rocket": "Team Rocket Holo", "energy": "Energy Symbol Holo",
    "tinsel": "Tinsel Holo", "starlight": "Starlight Holo", "sheen": "Sheen Holo", "galaxy": "Galaxy Holo",
}

# TCGdex stamps -> the label used today. Player stamps (World Championships
# decks) and anything unknown get a label made from the stamp's own name.
STAMP_LABEL = {
    "set-logo": "Expansion Stamp", "pre-release": "PRERELEASE Stamp", "staff": "Staff",
    "player-rewards-program": "Play! Pokémon", "30th-anniversary": "30th Anniversary",
    "25th-celebration": "25th Anniversary", "pokemon-center": "Pokémon Center",
    "pokemon-center-ny": "Pokémon Center NY", "countdown-calendar": "Countdown Calendar",
    "gamestop": "GameStop", "eb-games": "EB Games", "winner": "Winner Stamp",
    "regional-championships": "Regional Championships", "national-championships": "National Championships",
    "state-championships": "State Championships", "city-championships": "City Championships",
    "international-championships": "International Championships", "1st-movie": "Movie Stamp",
    "1st-movie-inverted": "Movie Stamp (Inverted)", "snowflake": "Snowflake Stamp",
    "trick-or-trade": "Trick or Trade", "mcdonalds": "McDonald's", "professor-program": "Professor Program",
    "illustration-contest-2022": "Illustration Contest", "illustration-contest-2024": "Illustration Contest 2024",
    "build-a-bear": "Build-A-Bear Workshop", "toys-r-us": 'Toys "R" Us', "w-promo": "W Stamp",
    "pikachu-tail": "Pikachu Tail Stamp", "poke-ball-league": "Pokémon League (Poké Ball)",
    "great-ball-league": "Pokémon League (Great Ball)", "ultra-ball-league": "Pokémon League (Ultra Ball)",
    "master-ball-league": "Pokémon League (Master Ball)", "gym-challenge": "Gym Challenge",
    "origins": "Origins", "comic-con": "Comic-Con", "games-expo": "Games Expo", "gen-con": "Gen Con",
    "judge": "Judge", "champion": "Champion", "finalist": "Finalist", "semi-finalist": "Semi-Finalist",
    "quarter-finalist": "Quarter-Finalist", "top-eight": "Top Eight", "top-sixteen": "Top Sixteen",
    "top-thirty-two": "Top Thirty-Two", "pokemon-day": "Pokémon Day", "10th-anniversary": "10th Anniversary",
    "ace-trainer": "Ace Trainer", "game-on": "Game On!", "pokemon-together": "Pokémon Together",
    "pikachu": "Pikachu Stamp", "bulbasaur": "Bulbasaur Stamp", "squirtle": "Squirtle Stamp",
    "charmander": "Charmander Stamp", "pokeball": "Poké Ball Stamp", "wotc": "WotC Stamp",
}
EVENT_STAMPS = {"pre-release", "regional-championships", "national-championships", "state-championships",
                "city-championships", "international-championships", "set-logo", "comic-con", "origins",
                "games-expo", "gen-con", "winner"}
PLAYER_STAMP = re.compile(r"^[a-z]+(?:-[a-z]+){1,3}$")
NOT_PLAYERS = set(STAMP_LABEL) | {"1st-edition", "d-edition-error", "1st-edition-scratch-error",
                                  "1st-edition-error", "poketour-99", "asia-promo", "jr-stamp-rally",
                                  "grey-star", "pop-tournament", "rain-city", "tournament-collection",
                                  "fossil-museum", "thank-you", "distributor-meeting", "stadium-challenge",
                                  "wizard-world-philadelphia", "wizard-world-chicago", "nintendo-world",
                                  "pokemon-rocks-america", "kraze-club", "horizons", "platinum",
                                  "chicago-2009", "scrye", "inquest-gamer", "30th-pokeday", "asia-2023-24",
                                  "origins-2008", "international-championship-europe",
                                  "international-championship-latin-america",
                                  "international-championship-north-america", "4th-place", "3rd-place",
                                  "2nd-place", "1st-place"}

ERROR_LABEL = {
    "missing-expansion-symbol": "No Symbol", "no-rarity": "No Rarity Symbol", "no-holo-error": "No Holo Error",
    "d-ink-dot-error": "Ink Dot Error", "energy-symbol-error": "Energy Symbol Error", "text-error": "Text Error",
    "shifted-energy-cost": "Shifted Energy Cost", "rarity-error": "Rarity Error", "aoki-error": "Aoki Error",
    "evolution-box-error": "Evolution Box Error", "missing-hp": "Missing HP", "phanphy-error": "Phanpy Error",
    "missing-retreat-cost": "Missing Retreat Cost", "nintedo-error": "Nintedo Error", "japanese-back": "Japanese Back",
    "no-e-reader": "No e-Reader", "blue-border": "Blue Border", "gold-border": "Gold Border",
    "peelable-ditto": "Peelable Ditto", "glossy": "Glossy",
}
PRINT_RUNS = {"shadowless", "unlimited", "1999-2000-copyright", "1999-copyright", "shadowless-red-cheek",
              "1995-1998-copyright", "2019-copyright", "2020-copyright"}


def title(slug: str) -> str:
    return " ".join(w[:1].upper() + w[1:] for w in str(slug or "").replace("-", " ").split())


def stamp_label(stamp: str) -> str:
    stamp = normalize_stamp(stamp)
    if stamp in STAMP_LABEL:
        return STAMP_LABEL[stamp]
    if PLAYER_STAMP.match(stamp) and stamp not in NOT_PLAYERS and not re.search(r"\d", stamp):
        return f"World Championships Deck ({title(stamp)})"
    return title(stamp)


def normalize_stamp(stamp: str) -> str:
    return re.sub(r"\s+", "-", str(stamp or "").strip().lower())


def facts_from_tcgdex(variant: dict) -> dict:
    """One TCGdex variant as our facts."""
    finish = str(variant.get("type") or "normal")
    stamps = [normalize_stamp(s) for s in (variant.get("stamp") or []) if s]
    edition = "1st" if "1st-edition" in stamps else ""
    stamps = [s for s in stamps if s != "1st-edition"]
    sub = str(variant.get("subtype") or "")
    facts = {"finish": finish if finish in FINISHES else "holo", "edition": edition, "stamps": stamps,
             "foil": str(variant.get("foil") or ""), "size": "jumbo" if variant.get("size") == "jumbo" else "",
             "run": sub if sub in PRINT_RUNS else "", "error": sub if sub and sub not in PRINT_RUNS else ""}
    if finish in ("metal", "lenticular"):
        facts["special"] = finish
    if sub == "cosmos":
        facts["foil"], facts["error"] = "cosmos", ""
    return facts


def plain(facts: dict) -> bool:
    """Only a finish (and maybe an edition): the printing TCGplayer files
    as a subtype of the card's product."""
    return not (facts.get("stamps") or facts.get("size") or facts.get("error") or facts.get("special")
                or facts.get("foil") in FOIL_LABEL or facts.get("label"))


def label_for(facts: dict, ctx: dict | None = None) -> str:
    """Today's label for these facts. ctx: {"set_id": TCGdex set id,
    "lang": "ENG"|"JP", "has_plain_holo": bool, "has_first_normal": bool}."""
    ctx = ctx or {}
    if facts.get("label"):
        return facts["label"]
    finish = facts.get("finish") or "normal"
    foil = facts.get("foil") if facts.get("foil") in FOIL_LABEL else ""
    stamps = list(facts.get("stamps") or [])
    run = facts.get("run") or ""
    error = facts.get("error") or ""
    jumbo = facts.get("size") == "jumbo"
    special = facts.get("special") or ""

    if special == "metal":
        return "Metal Card"
    if special == "lenticular":
        return "Jumbo (Lenticular)" if jumbo else "Lenticular"
    if error:
        return ERROR_LABEL.get(error, title(error))
    if run:
        base1 = ctx.get("set_id") == "base1"
        first = facts.get("edition") == "1st"
        if run in ("shadowless", "shadowless-red-cheek"):
            red = " (Red Cheeks)" if run == "shadowless-red-cheek" else ""
            return ("1st Edition (Shadowless)" if first else "2nd Print (Shadowless)") + red
        if run == "unlimited":
            if base1:
                return "3rd Print (Unlimited)"
            run = ""
        elif run in ("1999-2000-copyright", "1999-copyright"):
            return "4th Print (1999-2000)" if base1 else "Unlimited (1999–2000)"
        else:
            return title(run.replace("-copyright", "")) + " Copyright"

    if stamps:
        if ctx.get("year", "") >= "2010":
            # since HeartGold & SoulSilver the pre-release stamp is the set's
            # logo; today's catalog calls it "Expansion Stamp" from then on
            stamps = ["set-logo" if s == "pre-release" else s for s in stamps]
        if "staff" in stamps and len(stamps) > 1:
            others = [s for s in stamps if s != "staff"]
            text = stamp_label(others[0]) + " (Staff)"
        else:
            text = " + ".join(stamp_label(s) for s in stamps)
        if jumbo:
            return f"Jumbo ({text})"
        if foil:
            return f"{text} ({FOIL_LABEL[foil]})"
        if facts.get("edition") == "1st":
            return f"{text} (1st Edition)"
        return text
    if jumbo:
        return "Jumbo"
    if foil:
        if finish == "reverse" and foil == "cosmos":
            return "Reverse Holo (Cosmos)"
        return FOIL_LABEL[foil]
    if facts.get("edition") == "1st":
        if finish == "reverse":
            return "1st Edition (Reverse Holo)"
        if finish == "holo" and ctx.get("has_first_normal"):
            return "1st Edition (Holo)"
        return "1st Edition"
    if finish == "reverse":
        return "Reverse Holo"
    if finish == "holo":
        return "Holo"
    return "Non-Holo" if ctx.get("has_plain_holo") else "Standard"


# Id suffixes today's catalog uses for its labels (the last part of
# "134-base2-12-firstEdition"). Anything else is made from the label.
SUFFIX = {
    "Standard": "normal", "Non-Holo": "normal", "Normal": "normal", "Holo": "holo",
    "Reverse Holo": "reverseHolo", "1st Edition": "firstEdition", "1st Edition (Holo)": "firstEditionHolo",
    "1st Edition (Reverse Holo)": "firstEditionReverseHolo", "Expansion Stamp": "setStamp",
    "Expansion Stamp (Staff)": "setStampStaff", "Jumbo (Expansion Stamp)": "setStampJumbo",
    "Cosmos Holo": "cosmosHolo", "Poké Ball Holo": "pokeBallHolo", "Master Ball Holo": "masterBallHolo",
    "Dusk Ball Holo": "duskBallHolo", "Love Ball Holo": "loveBallHolo", "Friend Ball Holo": "friendBallHolo",
    "Quick Ball Holo": "quickBallHolo", "Team Rocket Holo": "teamRocketHolo", "Cracked Ice Holo": "crackedIceHolo",
    "Tinsel Holo": "tinselHolo", "Sheen Holo": "sheenHolo", "Play! Pokémon": "playPokemonPrizePack",
    "Play! Pokémon (Cosmos Holo)": "playPokemonPrizePackCosmosHolo", "Jumbo": "jumbo",
    "Pokémon TCG Gym": "pokemonCardGym", "Glossy": "glossy", "Pokémon Center": "pokemonCenterStamp",
    "Movie Stamp": "movieStamp", "Pokémon League": "pokemonLeague", "30th Anniversary": "thirtiethAnniversary",
    "No Rarity Symbol": "noRaritySymbol", "1st Edition (Shadowless)": "firstEditionShadowless",
    "4th Print (1999-2000)": "baseSetFourthPrint", "Unlimited (1999–2000)": "baseSetFourthPrint",
    "3rd Print (Unlimited)": "normal", "2nd Print (Shadowless)": "shadowless",
    "PRERELEASE Stamp": "prereleaseStamp", "PRERELEASE Stamp (Staff)": "prereleaseStampStaff",
    "Countdown Calendar": "countdownCalendar", "Regional Championships": "regionalChampionship",
    "Regional Championships (Staff)": "regionalChampionshipStaff", "National Championships": "nationalChampionship",
    "State Championships": "stateChampionship", "City Championships": "cityChampionship",
    "GameStop": "gamestop", "EB Games": "ebGames", "Winner Stamp": "winner", "Jumbo (Winner Stamp)": "winnerJumbo",
    "25th Anniversary": "twentyFiveAnniversaryStamp", "Jumbo (25th Anniversary)": "twentyFiveAnniversaryJumbo",
    "Reverse Holo (Cosmos)": "cosmosReverseHolo", "Metal Card": "metalCard", "Jumbo (Lenticular)": "jumboLenticular",
    "Professor Program": "professorProgram", "Build-A-Bear Workshop": "buildABearWorkshop", 'Toys "R" Us': "toysRus",
}


def suffix_for(label: str, finish: str = "") -> str:
    if label in SUFFIX:
        return SUFFIX[label]
    return camel(label)


def family(label: str) -> str:
    """A kind of printing, to pair one with today's when the wording of the
    label differs: "Unlimited (1999–2000)" and "4th Print (1999-2000)" are
    both "run:1999"; "World Championships Deck 2007: Flyvees by Jun Hasebe"
    and "World Championships Deck (Jun Hasebe)" are both "wcd:jun hase"."""
    text = fold(label)
    wcd = re.search(r"world championships? deck(?: \d{4})?(?:.*?\bby\b)?\s*([a-z .'-]+)$", text)
    if wcd:
        words = wcd.group(1).split()
        return "wcd:" + " ".join([words[0]] + [w[:4] for w in words[1:2]])
    if "jumbo" in text:
        return "jumbo"
    if "shadowless" in text:
        return "run:shadowless" + (":1st" if "1st" in text else "")
    if "1999" in text:
        return "run:1999"
    if "3rd print" in text:
        return "run:3rd"
    if "reverse" in text or "mirror" in text:
        return "1st-reverse" if "1st" in text else ("reverse:cosmos" if "cosmos" in text else "reverse")
    if "1st" in text or "first edition" in text:
        return "1st"
    match = re.search(r"(poke|master|dusk|love|friend|quick|great|ultra) ball holo|team rocket holo|energy symbol", text)
    if match:
        return "pattern:" + match.group(0)
    stamp = re.search(r"expansion stamp|prerelease|play pokemon|league challenge \d|league cup|pokemon league|"
                      r"regional|national|state|city|calendar|trick or trade|pokemon center|gamestop|eb games|"
                      r"25th|30th|20th|winner|movie|professor|mcdonald|staff", text)
    if stamp:
        kind = stamp.group(0).replace("holiday", "calendar")
        return "stamp:" + kind + (":staff" if "staff" in text and kind != "staff" else "")
    foil = re.search(r"cosmos|cracked ice|tinsel|sheen|starlight|galaxy|glossy|sequin", text)
    if foil:
        return "foil:" + foil.group(0)
    if text in ("standard", "normal", "non holo"):
        return "normal"
    if text == "holo":
        return "holo"
    return "other:" + text


def shape(label: str, suffix: str = "", finish: str = "", edition: str = "") -> tuple[str, str, str]:
    """(edition, finish, mark) of a printing; mark is a stamp, pattern or
    jumbo kind, else "". New printings know their finish and edition; for
    today's, the label and the id's last part tell ("...-firstEdition",
    "...-holo"), which is what deck labels such as "Water Quarter Deck" need."""
    kind = family(label)
    mark = kind if kind.split(":")[0] in ("stamp", "pattern", "jumbo", "wcd") else ""
    if kind.startswith("pattern:energy"):
        mark = ""  # the energy-symbol reverse is the set's ordinary reverse holo (EX era, Mega Evolution)
    if finish:
        return (edition or "", finish, mark)
    text = fold(label) + " " + fold(re.sub(r"([a-z])([A-Z])", r"\1 \2", suffix or ""))
    edition = "1st" if re.search(r"\b1st\b|first edition", text) else ""
    if re.search(r"reverse|mirror|ball holo|pattern", text):
        return (edition, "reverse", mark)
    if re.search(r"holo|cosmos|cracked|foil", text) and "non holo" not in text:
        return (edition, "holo", mark)
    return (edition, "normal", mark)


# ---------------------------------------------------------------- TCGplayer names

SUFFIX_RULES = [
    # (pattern on the bracket text, facts)
    (r"^cosmos holo$", {"foil": "cosmos", "finish": "holo"}),
    (r"^cracked ice( holo)?$", {"foil": "cracked-ice", "finish": "holo"}),
    (r"^poke ?ball( pattern)?$", {"foil": "pokeball", "finish": "reverse"}),
    (r"^master ?ball( pattern)?$", {"foil": "masterball", "finish": "reverse"}),
    (r"^dusk ?ball( pattern)?$", {"foil": "duskball", "finish": "reverse"}),
    (r"^love ?ball( pattern)?$", {"foil": "loveball", "finish": "reverse"}),
    (r"^friend ?ball( pattern)?$", {"foil": "friendball", "finish": "reverse"}),
    (r"^quick ?ball( pattern)?$", {"foil": "quickball", "finish": "reverse"}),
    (r"^great ?ball( pattern)?$", {"foil": "greatball", "finish": "reverse"}),
    (r"^ultra ?ball( pattern)?$", {"foil": "ultraball", "finish": "reverse"}),
    (r"^team rocket( pattern)?$", {"foil": "team-rocket", "finish": "reverse"}),
    (r"^energy symbol( pattern)?$", {"foil": "energy", "finish": "reverse"}),
    (r"^tinsel holo$", {"foil": "tinsel", "finish": "holo"}),
    (r"^sheen holo$", {"foil": "sheen", "finish": "holo"}),
    (r"^starlight holo$", {"foil": "starlight", "finish": "holo"}),
    (r"^mirror (holo|foil|holofoil)$", {"finish": "reverse"}),
    (r"^reverse holo(foil)?$", {"finish": "reverse"}),
    (r"^non holo$", {"finish": "normal", "label": "Non-Holo"}),
    (r"^prerelease$", {"stamps": ["pre-release"]}),
    (r"^prerelease staff$|^staff prerelease$", {"stamps": ["pre-release", "staff"]}),
    (r"^staff$", {"stamps": ["staff"]}),
    (r"^(pokemon )?league( promo)?$", {"label": "Pokémon League"}),
    (r"^league cup$", {"label": "League Cup"}),
    (r"^league challenge$", {"label": "League Challenge"}),
    (r"^regional championships?$", {"stamps": ["regional-championships"]}),
    (r"^national championships?$", {"stamps": ["national-championships"]}),
    (r"^state championships?$", {"stamps": ["state-championships"]}),
    (r"^city championships?$", {"stamps": ["city-championships"]}),
    (r"^holiday calendar$|^countdown calendar$", {"stamps": ["countdown-calendar"]}),
    (r"^pokemon center( exclusive)?$", {"stamps": ["pokemon-center"]}),
    (r"^gym$", {"label": "Pokémon TCG Gym"}),
    (r"^jumbo$|^oversized$", {"size": "jumbo"}),
    (r"^(\d+) (\w+) stamped$", "deck"),  # Battle Academy: "(#2 Pikachu Stamped)" -> "Pikachu Deck #2"
    (r"^(\w+) stamped$", None),  # handled below: "<Name> Stamp"
    (r"^1st edition$", {"edition": "1st"}),
    (r"^shadowless$", {"run": "shadowless"}),
    (r"^gamestop$", {"stamps": ["gamestop"]}),
    (r"^eb games$", {"stamps": ["eb-games"]}),
    (r"^professor program$", {"stamps": ["professor-program"]}),
    (r"^winner$", {"stamps": ["winner"]}),
    (r"^e league$", {"label": "e-League"}),
    (r"^general mills( promo)?$", {"label": "General Mills"}),
    (r"^glossy$", {"label": "Glossy"}),
    (r"^no symbol$|^missing expansion symbol$", {"error": "missing-expansion-symbol"}),
]
_SUFFIX_RULES = [(re.compile(p), f) for p, f in SUFFIX_RULES]


def parse_product_name(name: str) -> dict:
    """"Bulbasaur - 001/165 (Master Ball Pattern)" -> {"base": "Bulbasaur",
    "facts": {...}, "tags": ["Master Ball Pattern"], "place": ""}.
    Brackets that only tell cards apart ("(Full Art)", "(Secret)", "(15)")
    stay in `tags` and add no facts."""
    text = str(name or "").strip()
    place = ""
    match = re.search(r"\[(\d)(?:st|nd|rd|th) Place\]", text)
    if match:
        place = match.group(1)
        text = text.replace(match.group(0), "").strip()
    square = re.findall(r"\[([^\[\]]*)\]", text)  # "(Prerelease) [Staff]", "[Winner]", "[1st Edition]"
    text = re.sub(r"\s*\[[^\[\]]*\]", "", text).strip()
    tags = re.findall(r"\(([^()]*)\)", text) + square
    base = re.sub(r"\s*\([^()]*\)", "", text).strip()
    base = re.sub(r"\s+-\s+\S.*$", "", base).strip() or base
    facts: dict = {}
    for tag in tags:
        folded = fold(tag)
        for rule, add in _SUFFIX_RULES:
            m = rule.match(folded)
            if not m:
                continue
            if add == "deck":
                facts["label"] = f"{m.group(2).title()} Deck #{int(m.group(1))}"
            elif add is None:
                facts.setdefault("stamps", []).append(m.group(1) + "-stamped")
                facts["label"] = f"{m.group(1).title()} Stamp"
            else:
                for k, v in add.items():
                    if k == "stamps":
                        facts.setdefault("stamps", []).extend(v)
                    else:
                        facts[k] = v
            break
    if place and facts.get("label") == "League Challenge":
        ordinal = {"1": "1st", "2": "2nd", "3": "3rd"}.get(place, place + "th")
        facts["label"] = f"League Challenge ({ordinal} Place)"
    return {"base": base, "facts": facts, "tags": tags}


GROUP_RULES = [
    # TCGplayer groups whose cards are all one kind of stamped printing
    (r"prize pack", {"stamps": ["player-rewards-program"]}),
    (r"trick or trade", {"stamps": ["trick-or-trade"]}),
    (r"\bjumbo\b", {"size": "jumbo"}),
]


def group_facts(group_name: str, product_tags=()) -> dict:
    name = fold(group_name)
    for pattern, facts in GROUP_RULES:
        if re.search(pattern, name):
            return {k: list(v) if isinstance(v, list) else v for k, v in facts.items()}
    if re.search(r"world championship", name):
        players = [t for t in product_tags if re.fullmatch(r"[A-Z][A-Za-z.'\- ]+", t or "") and len(t.split()) >= 2]
        if players:
            return {"label": f"World Championships Deck ({players[-1]})"}
    return {}


SUBTYPE_FACTS = {
    "Normal": {"finish": "normal"},
    "Holofoil": {"finish": "holo"},
    "Reverse Holofoil": {"finish": "reverse"},
    "1st Edition": {"finish": "normal", "edition": "1st"},
    "1st Edition Holofoil": {"finish": "holo", "edition": "1st"},
    "Unlimited": {"finish": "normal"},
    "Unlimited Holofoil": {"finish": "holo"},
}


def subtype_for(facts: dict, subtypes) -> str:
    """The TCGplayer subtype of a printing among a product's subtypes, "" if
    none fits."""
    subs = set(subtypes or ())
    finish = facts.get("finish") or "normal"
    if facts.get("edition") == "1st":
        wanted = ["1st Edition Holofoil"] if finish == "holo" else ["1st Edition"]
        if finish == "reverse":
            wanted = ["1st Edition", "1st Edition Holofoil"]
    elif finish == "reverse":
        wanted = ["Reverse Holofoil"]
    elif finish == "holo":
        wanted = ["Holofoil", "Unlimited Holofoil"]
    else:
        wanted = ["Normal", "Unlimited"]
    for name in wanted:
        if name in subs:
            return name
    return ""


HOLO_RARITIES = re.compile(r"holo|ultra|secret|double|illustration|hyper|shiny|rainbow|radiant|amazing|"
                           r"full art|prism|legend|prime|lv\.?x|break|vmax|vstar|ace spec|character|triple|"
                           r"mega|crown|star", re.I)


HOLO_NAMES = re.compile(r"(\bex|\bgx|\bv|\bvmax|\bvstar|\bv-union|\blv\.? ?x|\bbreak|\bprime|\blegend|"
                        r"\bstar|☆|\btag team)\b|\bδ\b", re.I)


def default_finish(rarity: str, name: str = "") -> str:
    """The finish of a card no source lists variants for: from the rarity,
    else from the name ("Vaporeon ex", "Umbreon ☆" are holo cards)."""
    if HOLO_RARITIES.search(str(rarity or "")):
        return "holo"
    return "holo" if name and HOLO_NAMES.search(str(name)) else "normal"


DISTINCT_WORDS = re.compile(r"\b(staff|error|misprint|metal|jumbo|oversized|prerelease|toys|world collection|"
                            r"battle academy|deck \d+|build a bear|e3|poketour|winner|1st edition|first edition|"
                            r"shadowless|lenticular|gold|signed|autograph)\b", re.I)


def distinct_words(label: str, suffix: str = "") -> frozenset:
    """Words that make a printing a different physical card from the plain
    one. Pairing rules that leave out the finish never pair across them
    ("Metal Card" is not the Holo, "Toys R Us" is not the plain card)."""
    text = fold(label) + " " + fold(re.sub(r"([a-z])([A-Z])", r"\1 \2", suffix or ""))
    text = text.replace("pre release", "prerelease").replace("build-a-bear", "build a bear")
    found = {re.sub(r"deck \d+", "deck n", m.group(0).lower().replace("first edition", "1st edition"))
             for m in DISTINCT_WORDS.finditer(text)}
    return frozenset(found)


def loose_shape(form: tuple[str, str, str]) -> tuple[str, bool, str]:
    """(edition, reverse?, mark): a shape that leaves out holo or not, for
    printings whose finish one side only guessed. Today's ids often end in
    "-normal" for holo cards, and TCGplayer leaves many old products
    without a subtype."""
    edition, finish, mark = form
    return (edition, finish == "reverse", mark)


def rarity_name(tcgdex_rarity: str) -> str:
    """TCGdex's rarity in TCGplayer's words, as today's catalog shows it."""
    text = str(tcgdex_rarity or "").strip()
    fixes = {"None": "", "Rare Holo": "Holo Rare", "Double rare": "Double Rare",
             "Illustration rare": "Illustration Rare", "Special illustration rare": "Special Illustration Rare",
             "Hyper rare": "Hyper Rare", "Shiny rare": "Shiny Rare", "Holo Rare V": "Holo Rare V",
             "Rare Holo LV.X": "Holo Rare LV.X", "Shiny rare V": "Shiny Rare V", "Shiny rare VMAX": "Shiny Rare VMAX"}
    return fixes.get(text, text)


def rarity_text(label: str, official: str) -> str:
    official = str(official or "").strip()
    if official and official.lower() != label.lower():
        return f"{label} · {official}" if label else official
    return label
