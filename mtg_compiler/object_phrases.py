"""A phrase that names objects or players ("target nonblack creature you control", "each opponent") -> selector.

Used by `joined_parts.py`. Every word must be read: one word nobody knows makes the whole phrase None (C4). What the
engine allows in a place is `ManifestOracle`'s question, not this module's."""

from __future__ import annotations

import re

from . import plurals

COLORS = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}
TYPES = {"creature": "Creature", "artifact": "Artifact", "enchantment": "Enchantment", "land": "Land",
         "planeswalker": "Planeswalker"}
STATES = ("tapped", "untapped", "attacking", "blocking")
FILTER_KEYWORDS = {k: k.replace(" ", "_") for k in (
    "flying", "first strike", "double strike", "trample", "haste", "vigilance", "lifelink", "deathtouch",
    "indestructible", "hexproof", "menace", "reach", "shroud", "defender", "flash")}
YOU = {"controller": "you", "of": "player"}
_PLAYERS = {
    "you": YOU,
    "target player": {"mode": "target", "of": "player"},
    "target opponent": {"controller": "opponent", "mode": "target", "of": "player"},
    "each player": {"mode": "each", "of": "player"},
    "each opponent": {"controller": "opponent", "mode": "each", "of": "player"},
}
_STAT = re.compile(r" with (power|toughness|mana value) (\d+) or (less|greater)$")
_WITH = re.compile(r" (with|without) ([a-z ]+)$")
_OWNER = ((" you control", "you"), (" an opponent controls", "opponent"), (" you don't control", "opponent"),
          (" your opponents control", "opponent"))


def player(text: str) -> dict | None:
    """"you", "target opponent", "each player" ... -> selector. "Your opponents" are every opponent (102.3)."""
    found = _PLAYERS.get(text.strip().lower())
    return dict(found) if found else None


def damage_recipient(text: str, man: dict) -> dict | None:
    """Who is dealt damage: any target (115.4), a player, "player or planeswalker" (another word than any target), objects."""
    low = text.strip().lower()
    if low == "any target":
        return {"mode": "target", "of": "any"}
    m = re.fullmatch(r"target (player|opponent) or planeswalker", low)
    if m:
        both = man["v06"].get("playerOrPlaneswalker", {}).get("selector")
        if not both:
            return None
        out = {"mode": "target", "of": both["of"], "anyOf": [dict(x) for x in both["anyOf"]]}
        if m[1] == "opponent":
            for x in out["anyOf"]:
                if x.get("of") == "player":
                    x["controller"] = "opponent"
        return out
    return player(low) or objects(text, man)


def _singular(word: str, subtypes: dict[str, str]) -> str:
    low = word.lower()
    if low.endswith("s") and low[:-1] in (*TYPES, "permanent", "token", "card"):
        return low[:-1]
    return plurals.singular_of(word, subtypes) or word


def objects(text: str, man: dict) -> dict | None:
    """"target creature with power 2 or less", "another target Elf you control", "each other creature", "creatures your
    opponents control" -> a selector with mode "target" or "each"; None for a phrase with any word not read."""
    t = " ".join(text.split())
    sel: dict = {"of": "permanent"}
    m = re.match(r"(another )?target (?=\S)", t, re.I)
    group = None
    if m:
        sel["mode"] = "target"
        if m[1]:
            sel["other"] = True
        t = t[m.end():]
    else:
        m = re.match(r"(each|all) (other )?", t, re.I) or re.match(r"()(other )?", t, re.I)
        group = (m[1] or "bare").lower()
        sel["mode"] = "each"
        if m[2]:
            sel["other"] = True
        t = t[m.end():]
    return describe(t, sel, man, group)


def _owner(t: str, sel: dict) -> str:
    """"... you control" at the end, taken off and written into `sel`."""
    for tail, who in _OWNER:
        if t.endswith(tail):
            sel["controller"] = who
            return t[: -len(tail)]
    return t


def describe(t: str, sel: dict, man: dict, group: str | None = None) -> dict | None:
    """The words after the determiner, read into `sel`. `group`: None (one object), "each" (singular) or "all"/"bare"
    (plural)."""
    plural = group in ("all", "bare")
    t = _owner(t, sel)
    m = _STAT.search(t)
    if m:
        sel["stats"] = [{"stat": "manaValue" if m[1] == "mana value" else m[1],
                         "op": "<=" if m[3] == "less" else ">=", "value": int(m[2])}]
        t = t[: m.start()]
    m = _WITH.search(t)
    if m:
        if m[2] not in FILTER_KEYWORDS:
            return None
        sel["anyKeywords" if m[1] == "with" else "notKeywords"] = [FILTER_KEYWORDS[m[2]]]
        t = t[: m.start()]
    if "controller" not in sel:
        t = _owner(t, sel)                                      # "target creature you control with power 2 or less"
    both = re.fullmatch(r"attacking or blocking (creatures?)", t)
    if both and (both[1] == "creatures") == plural:
        return {**sel, "types": ["Creature"], "anyOf": [{"state": ["attacking"]}, {"state": ["blocking"]}]}
    if re.search(r"\b(?:with|that|which|named|of|if)\b", t):
        return None
    subtypes = plurals.build_table(man["v06"]["subtypes"])
    known = {s.lower(): s for s in man["v06"]["subtypes"]}
    # A list "A, B, or C <head>": the joiner is "or" for one object or a group, "and" only for a group ("each A and B").
    items = [x for x in re.split(r", (?:or|and) |, | or | and ", t) if x]
    if not items or (re.search(r"\band\b", t) and group is None):
        return None
    read = []
    for item in items:
        got: dict = {}
        words = item.split()
        if not words or (plural and _singular(words[-1], subtypes) == words[-1] and len(items) == 1):
            return None                                           # "all creature": not the plural the phrase needs
        if group in (None, "each") and words[-1].lower() not in (*TYPES, "permanent", "card", "token") \
                and words[-1].lower() not in known and not (item is not items[-1] and words[-1].lower()[3:] in (*TYPES, *COLORS)):
            return None
        for i, word in enumerate(words):
            low = _singular(word, subtypes) if plural and i == len(words) - 1 else word
            low = low.lower()
            if low in TYPES:
                got.setdefault("types", []).append(TYPES[low])
            elif low in ("permanent", "card"):
                got["head"] = low
            elif low == "token":
                got["token"] = True
            elif low == "nontoken":
                got["token"] = False
            elif low.startswith("non") and low[3:] in TYPES:
                got.setdefault("notTypes", []).append(TYPES[low[3:]])
            elif low.startswith("non") and low[3:] in COLORS:                # 0.50: a colorless one is nonblack (105.2c)
                got.setdefault("notColors", []).append(COLORS[low[3:]])
            elif low in COLORS:
                got.setdefault("colors", []).append(COLORS[low])
            elif low in STATES:
                got.setdefault("state", []).append(low)
            elif low in ("legendary", "basic"):
                got.setdefault("supertypes", []).append(low.title())
            elif low in known and word[:1].isupper():
                got.setdefault("subtypes", []).append(known[low])
            else:
                return None
        read.append(got)
    *front, last = read
    if front and not re.search(r"\b(?:or|and)\b", t) and all(set(r) <= {"notTypes", "notColors"} for r in front) \
            and set(last) & {"notTypes", "notColors"} and "types" in last:
        # "nonartifact, nonblack creature": one thing that is none of these
        nots = {f: [x for r in read for x in r.get(f, [])] for f in ("notTypes", "notColors")}
        return {**sel, **last, **{f: v for f, v in nots.items() if v}}
    return _merge(sel, read) if len(read) == 1 else _of_the_last(_merge(sel, read), read)


def _of_the_last(sel: dict | None, read: list[dict]) -> dict | None:
    """"Artifact, enchantment, or creature with flying": a "with ..." that only creatures have (a keyword, power,
    toughness) after a list that ends in "creature" belongs to that last kind alone. "Creature or planeswalker with mana
    value 3 or less" stays one description: both have a mana value. A power or toughness there is refused: the engine
    takes none inside a member (`anyOf`)."""
    if sel is None:
        return None
    own = {f: sel[f] for f in ("anyKeywords", "notKeywords") if f in sel}
    size = any(s["stat"] in ("power", "toughness") for s in sel.get("stats", []))
    if not (own or size) or not own and read == [{"types": ["Creature"]}, {"subtypes": ["Vehicle"]}]:
        return sel                                              # "creature or Vehicle with power 4 or greater": both have one
    if all("subtypes" in r for r in read):
        return sel                                                                # "Elf or Soldier creature with flying"
    if size or read[-1] != {"types": ["Creature"]} or any(len(r) != 1 for r in read):
        return None
    rest = {f: v for f, v in sel.items() if f not in (*own, "anyTypes", "anyOf")}
    return {**rest, "anyOf": [{"of": "permanent", **r} for r in read[:-1]] + [{"of": "permanent", **read[-1], **own}]}


def _merge(sel: dict, read: list[dict]) -> dict | None:
    heads = {r.pop("head", None) for r in read}
    if len(read) == 1:
        got = read[0]
        if len(got.get("colors", [])) > 1 or len(got.get("subtypes", [])) > 1:
            return None
        # "noncreature, nonland card" reaches here as one item only when written without a comma
        return {**sel, **got}
    if all(set(r) == {"notTypes"} or not r for r in read) and heads - {None}:
        return {**sel, "notTypes": [x for r in read for x in r.get("notTypes", [])]}       # "noncreature, nonland card"
    *front, last = read
    if all(set(r) == {"types"} and len(r["types"]) == 1 for r in read):
        return {**sel, "anyTypes": [r["types"][0] for r in read]}
    if all(set(r) == {"types", "notTypes"} and len(r["types"]) == 1 for r in read):
        return {**sel, "anyOf": read}                                       # "noncreature artifact or noncreature enchantment"
    if all(set(r) == {"subtypes"} and len(r["subtypes"]) == 1 for r in front) and len(last.get("subtypes", [])) == 1 \
            and set(last) <= {"subtypes", "types"}:
        # "Elf or Soldier creature": the head noun belongs to every item
        out = {**sel, "anySubtypes": [r["subtypes"][0] for r in read]}
        if "types" in last:
            out["types"] = last["types"]
        return out
    if front[0].get("state") in (["attacking"], ["blocking"]) and all("subtypes" in r for r in read):
        # "attacking Wolf or Werewolf": both attack
        rest = _merge({**sel, "state": front[0]["state"]}, [{k: v for k, v in front[0].items() if k != "state"}, *read[1:]])
        return rest if rest and "anySubtypes" in rest else None
    if all(set(r) == {"types"} and len(r["types"]) == 1 for r in front) and set(last) == {"types", "state"} \
            and len(last["types"]) == 1:
        return {**sel, "anyOf": read}           # "artifact or tapped creature": the state is the last kind's alone
    if all(set(r) in ({"types"}, {"subtypes"}) and len(next(iter(r.values()))) == 1 for r in read) \
            and not (last.get("types") in (["Creature"], ["Land"]) and any("subtypes" in r for r in front)):
        return {**sel, "anyOf": read}                                                       # "creature or Vehicle"
    return None


def graveyard_card(text: str, man: dict) -> dict | None:
    """"target artifact or creature card" (from your graveyard) -> selector."""
    m = re.fullmatch(r"[Tt]arget (.*\bcard|card)", text.strip())
    if not m or re.search(r"\b(?:permanent|token|tapped|untapped|attacking|blocking|control)\b", m[1]):
        return None
    sel = {"of": "card", "mode": "target", "zone": "graveyard", "controller": "you"}
    words = m[1][:-4].strip()
    if not words:
        return sel
    # The head noun "card" is taken off a list of types or subtypes, and kept for a list of "non..." words.
    return describe(words + (" card" if words.startswith("non") else ""), sel, man)
