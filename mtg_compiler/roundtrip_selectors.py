"""Round-trip text, one part: number words, and a selector as English with the words it stands for."""

from __future__ import annotations

import re

from . import plurals


class Unrenderable(Exception):
    pass


# ------------------------------------------------------------------ number words

_NUMBER_WORDS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}


def _numbers(text: str) -> set[str]:
    words = re.findall(r"[a-z]+|\d+", text.lower())
    return {_NUMBER_WORDS.get(w, w) for w in words if w.isdigit() or w in _NUMBER_WORDS} - {"0"}


# ------------------------------------------------------------------ selectors

SELECTOR_FIELDS = ("self", "ref", "relation", "definition", "of", "mode", "quantity", "other", "supertypes",
                   "state", "notTypes", "notSubtypes", "subtypes", "types", "controller", "stats", "zone", "token",
                   "anyTypes", "anySubtypes", "name", "colors", "anyColors", "attacking",
                   "keywords", "notSupertypes", "commander",              # 0.25 (engine 0.3.36)
                   "attachedBy", "anyOf",                                 # 0.26 (engine 0.3.37)
                   "anyKeywords", "notKeywords", "attackedThisTurn",      # 0.27 (engine 0.3.38)
                   "historic",                                            # 0.40 (engine 0.3.57)
                   "sharesTypeWith",                                      # 0.43 (engine 0.3.65)
                   "sharesWithHost",                                      # 0.45 (engine 0.3.69)
                   "kind", "withTargets",                                 # 0.48 (engine 0.3.79)
                   "notColors",                                           # 0.50 (engine 0.3.91)
                   "colorless")                                           # 0.46 (engine 0.3.76)

_COLOR_WORD = {"W": "white", "U": "blue", "B": "black", "R": "red", "G": "green"}

_STAT_WORD = {"power": "power", "toughness": "toughness", "manaValue": "mana value"}

_OP_WORD = {"<=": "or less", ">=": "or greater", "=": ""}

_QTY = {"one": "one", "all": "all", "upTo": "up to", "exactly": "exactly"}


def _types_words(xs):
    return " or ".join(x.lower() for x in xs)


def _plural_noun(s: dict, of: str) -> str:
    """Plural noun phrase for "one or more ..." triggers. A subtype plural comes from the table in `plurals` (subtype
    alone, no `types`); a subtype the table cannot spell, or an irregular type, is unrenderable, never guessed."""
    if s.get("notSubtypes"):
        raise Unrenderable("plural with notSubtypes")
    if s.get("subtypes") and not s.get("types"):
        out = []
        for st in s["subtypes"]:
            p = plurals.plural_of(st)
            if p is None:
                raise Unrenderable(f"plural of subtype {st!r}")
            out.append(p)
        return " or ".join(out)
    nouns = [x.lower() for x in s["types"]] if s.get("types") else [{"permanent": "permanent"}.get(of, "")]
    if not nouns[0] or any(n.endswith("y") for n in nouns):
        raise Unrenderable("plural of this noun")
    return " or ".join(n + "s" for n in nouns)


def _chosen_word(x) -> str:
    """0.27: a `{"chosen": kind}` list entry reads back the choice made as the permanent entered."""
    if isinstance(x, dict):
        return {"creatureType": "<of the chosen creature type>", "color": "<of the chosen color>"}.get(
            x.get("chosen"), f"<chosen {x.get('chosen')}>")
    return x


def render_selector(s: dict, plural: bool = False) -> str:
    for f in s:
        if f not in SELECTOR_FIELDS:
            raise Unrenderable(f"selector field {f!r}")
    if s.get("self"):
        return "~"
    if "ref" in s:
        return {"createdByPreviousEffect": "the created token",
                "movedByPreviousEffect": "the moved card",
                "triggerObject": "that creature", "chosenTarget": "that creature",
                "triggerPlayer": "that player"}.get(s["ref"], f"<ref {s['ref']}>")   # 0.26: triggerPlayer
    if "anyOf" in s:                                                 # 0.26: "creature or Vehicle"
        return " or ".join(render_selector(x, plural) for x in s["anyOf"])
    if "attachedBy" in s:                                            # 0.26: "equipped or enchanted creature"
        rest = {k: v for k, v in s.items() if k != "attachedBy"}
        return f"{render_selector(rest, plural)} attached by {render_selector(s['attachedBy'])}"
    if s.get("relation") == "host":
        noun = _types_words(s["types"]) if s.get("types") else "permanent"
        return f"enchanted or equipped {noun}"
    if "definition" in s:
        return f"a {s['definition']} (definition)"
    of = s.get("of", "any")
    mode = s.get("mode")
    if of in ("ability", "spellOrAbility"):                            # 0.48: an object on the stack
        words = ["target"] if mode == "target" else []
        if of == "ability":
            words += ([s["kind"]] if "kind" in s else []) + ["ability"] + (["you control"] if s.get("controller") == "you" else [])
        else:
            words.append("spell or ability" + (" with one or more targets" if s.get("withTargets") else ""))
        return " ".join(words)
    if of == "player":
        ctl = s.get("controller")
        who = {"you": "you", "opponent": "opponent"}.get(ctl, "player")
        if mode == "each":
            return "each opponent" if who == "opponent" else ("each player" if who == "player" else "you")
        if mode == "target":
            return f"target {who}"
        return who if who == "you" else f"a chosen {who}" if mode == "chosen" else f"an {who}" if who == "opponent" else f"a {who}"
    if of == "any" and mode == "target":
        return "any target"
    words = []
    if mode:
        words.append({"target": "target", "each": "each", "chosen": "chosen", "random": "a random"}[mode])
    q = s.get("quantity")
    if q:
        words.append(_QTY.get(q.get("kind"), q.get("kind")) + (f" {q['n']}" if "n" in q else ""))
    if s.get("other"):
        words.append("another" if mode != "each" and not q and not plural else "other")
    if "token" in s:
        words.append("token" if s["token"] else "nontoken")
    words += [x.lower() for x in s.get("supertypes", [])]
    if s.get("historic"):                                            # 0.40: "historic permanents"
        words.append("historic")
    if s.get("sharesTypeWith"):                                      # 0.43
        words.append(f"sharing a type with your {s['sharesTypeWith']}")
    words += [f"non{x.lower()}" for x in s.get("notSupertypes", [])]  # 0.25: "nonbasic"
    words += [x for x in s.get("state", [])]
    if s.get("attacking"):                                           # 0.17, effectCount position
        words.append("attacking")
    if s.get("colorless"):                                           # 0.46: "colorless spell"
        words.append("colorless")
    words += [f"non{x.lower()}" for x in s.get("notTypes", [])]
    words += [f"non-{x}" for x in s.get("notSubtypes", [])]
    words += [f"non{_COLOR_WORD[x]}" for x in s.get("notColors", [])]  # 0.50: "nonblack"
    if s.get("colors") or s.get("anyColors"):                        # 0.16, costAffected position: "white spells"
        if s.get("colors") and s.get("anyColors"):
            raise Unrenderable("colors with anyColors")
        words.append(" and ".join(_COLOR_WORD[c] for c in s["colors"]) if s.get("colors")
                     else " or ".join(_COLOR_WORD[c] for c in s["anyColors"]))
    if not (plural and s.get("subtypes") and not s.get("types")):    # a lone subtype plural is the noun itself
        words += [_chosen_word(x) for x in s.get("subtypes", [])]
    if s.get("anySubtypes"):                                         # 0.15, search position: "a Mountain or Plains card"
        if plural or s.get("subtypes"):
            raise Unrenderable("anySubtypes with subtypes, or as a plural")
        words.append(" or ".join(s["anySubtypes"]))
    if s.get("anyTypes") and (s.get("types") or plural):
        raise Unrenderable("anyTypes with types, or as a plural")
    kinds = s.get("types") or s.get("anyTypes")        # anyTypes (0.14): at least one of them
    noun = _types_words(kinds) if kinds else {"permanent": "permanent", "card": "card",
                                               "spell": "spell", "any": "object"}[of]
    if plural:
        noun = _plural_noun(s, of)
    if s.get("types") and of in ("spell", "card"):
        noun += f" {of}"
    words.append(noun)
    ctl = s.get("controller")
    if ctl == "you":
        words.append("you control")
    elif ctl == "opponent":
        words.append("an opponent controls")
    for st in s.get("stats", []):
        words.append(f"with {_STAT_WORD[st['stat']]} {st['value']} {_OP_WORD[st['op']]}".rstrip())
    if "zone" in s:
        words.append(f"in a {s['zone']}")
    if "name" in s:                                                  # 0.15, search position: "a card named X"
        words.append(f"named {s['name']}")
    if s.get("commander"):                                           # 0.25: "a commander"
        words.append("that is a commander")
    if s.get("keywords"):                                            # 0.25, triggerPartner: "with deathtouch"
        words.append("with " + " and ".join(str(k).replace("_", " ") for k in s["keywords"]))
    if s.get("anyKeywords"):                                         # 0.27: "with flying or vigilance"
        words.append("with " + " or ".join(str(k).replace("_", " ") for k in s["anyKeywords"]))
    if s.get("notKeywords"):                                         # 0.27: "without first strike or haste"
        words.append("without " + " or ".join(str(k).replace("_", " ") for k in s["notKeywords"]))
    if s.get("attackedThisTurn"):                                    # 0.27: "that attacked this turn"
        words.append("that attacked this turn")
    if s.get("sharesWithHost"):                                      # 0.45
        words.append({"color": "that shares a color", "creatureType": "that shares a creature type"}[s["sharesWithHost"]]
                     + " with equipped creature")
    return " ".join(words)


def selector_keys(s: dict) -> set[str]:
    keys: set[str] = set()
    if not isinstance(s, dict):
        return keys
    of = s.get("of")
    if s.get("other"):
        keys.add("another")
    ctl = s.get("controller")
    if of == "player":
        if ctl == "opponent":
            keys.add("opponent")
    elif ctl == "you":
        keys.add("ctl:you")
    elif ctl == "opponent":
        keys.add("ctl:opp")
    if s.get("mode") == "target":
        keys.add("target")
        if of == "any":
            keys.add("anytarget")
    for t in s.get("types", []) + s.get("anyTypes", []):
        keys.add(f"type:{t.lower()}")
    for t in s.get("subtypes", []) + s.get("anySubtypes", []):
        keys.add(f"sub:{t}")
    for t in s.get("notTypes", []) + s.get("notSubtypes", []):
        keys.add(f"non:{t.lower()}")
    for t in s.get("supertypes", []):
        keys.add(f"super:{t.lower()}")
    for st in s.get("state", []):
        if st in ("tapped", "untapped"):
            keys.add(st)
    if s.get("attacking"):
        keys.add("attacking")
    if (s.get("quantity") or {}).get("kind") == "upTo":
        keys.add("upto")
    for st in s.get("stats", []):
        keys.add(f"stat:{st['stat']}{st['op']}{st['value']}")
    if s.get("relation") == "host":
        keys.add("host")
    if s.get("token") is False:
        keys.add("non:token")                # "nontoken"; `token: true` has no oracle key
    if s.get("zone") in ("graveyard", "hand", "library", "exile"):
        keys.add(f"zone:{s['zone']}")
    return keys
