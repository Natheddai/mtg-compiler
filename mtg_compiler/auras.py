"""Auras, and the statics and riders that arrived with them (DSL 0.43).

P171  Enchant [basic] <card type> [you control]   -> keyword `enchant` with its selector (`v06.enchant`); since 0.49 any
      description whose words that position of the manifest has ("artifact or creature", "creature an opponent controls")
P231  Enchanted <type> gets +N/+M | has <keywords or a quoted ability> | can't attack, block or be blocked, joined by "and"
      (`bonus_body.py`). `wrong_host` refuses a card whose "enchanted <type>" is not what its "Enchant" line says (303.4a).
P172  Enchanted creature gets +N/+M for each <type>[ and/or <type>] you control[ and has <keyword>].
P173  When this Aura enters, exile target <creature or planeswalker> an opponent controls until this Aura leaves ...
P174  Other tapped creatures you control have <keyword>.   (`v06.filteredAffected.states`)
P175  <{T}: Add one mana of any color in your commander's identity>. When that mana is spent to cast a creature spell that
      shares a creature type with your commander, scry N.   (`v06.riderEffects`)
"""

from __future__ import annotations

import json
import re

from . import bonus_body, object_phrases
from .version import dsl_at_least
from .search import Refused

HOST_SINCE = "0.49"
_ENCHANT = re.compile(r"Enchant (?P<basic>basic )?(?P<type>creature|land|artifact|enchantment|permanent)"
                      r"(?P<yours> you control)?\.?")
_PER = re.compile(r"Enchanted creature gets \+(?P<p>\d+)/\+(?P<t>\d+) for each (?P<a>artifact|enchantment)"
                  r"(?: and/or (?P<b>artifact|enchantment))? you control(?: and has (?P<kw>first strike))?\.")
_BANISH = re.compile(r"When this Aura enters, exile target creature(?P<pw> or planeswalker)? an opponent controls until "
                     r"this Aura leaves the battlefield\.")
_TAPPED = re.compile(r"Other tapped creatures you control have (?P<kw>hexproof|indestructible)\.")
_RIDER = re.compile(r"(?P<mana>\{T\}: Add one mana of any color in your commander's color identity\.) When that mana is "
                    r"spent to cast a creature spell that shares a creature type with your commander, scry (?P<n>\d+)\.")
_HOST = {"of": "permanent", "relation": "host"}
_ENCHANT_ANY = re.compile(r"Enchant (?P<np>[A-Za-z][A-Za-z, -]*?)\.?")
_BONUS = re.compile(r"Enchanted (?:creature|permanent|artifact|enchantment|land|planeswalker|[A-Z][a-z]+) "
                    r"(?P<body>(?:gets|has|can't) .+)\.")
_LANDS = {"plains", "island", "swamp", "mountain", "forest"}


def _described(s: str, man: dict, dsl: str) -> dict | None:
    """An "Enchant ..." line with a longer description -> the ability, or None."""
    m = _ENCHANT_ANY.fullmatch(s)
    spec = _v(man, "enchant", dsl)
    if m is None or spec is None or not dsl_at_least(dsl, HOST_SINCE):
        return None
    sel = object_phrases.describe(m["np"], {"of": spec["of"]}, man)
    fields = man["v06"]["selector"]["fields"]
    if sel is None or any("enchant" not in fields[f]["positions"] for f in sel) or len(sel) == 1 and m["np"] != "permanent":
        return None
    return {"ability": {"kind": "keyword", "keyword": spec["keyword"], spec["field"]: sel}}


def _bonus(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    got = bonus_body.read(m["body"], _HOST, man, dsl, cant=True, quoted=True)
    return {"abilities": got} if isinstance(got, list) else got


def read_bonus(s: str, man: dict, dsl: str) -> dict | Refused | None:
    """P231, asked only of a sentence no other reader read."""
    m = _BONUS.fullmatch(s) if dsl_at_least(dsl, HOST_SINCE) else None
    return m and _bonus(m, man, dsl)


def _is_always(sel: dict, word: str) -> bool:
    """Whatever `sel` describes is a `word` ("creature", "land", "Forest")."""
    low = word.lower()
    return low == "permanent" or low in [x.lower() for x in sel.get("types", []) + sel.get("subtypes", [])] \
        or low == "land" and bool(_LANDS & {x.lower() for x in sel.get("subtypes", [])}) \
        or bool(sel.get("anyOf")) and all(_is_always(x, word) for x in sel["anyOf"])


def wrong_host(card: dict) -> Refused | None:
    """The named refusal for a card that speaks of "enchanted <type>" and may be attached to something else, or to nothing."""
    words = set(re.findall(r"(?<!an )(?<!other )\benchanted ([A-Za-z]+)\b(?! you control| creature)",
                           re.sub(r"\([^()]*\)", "", card.get("text", "")), re.IGNORECASE))
    words = {w for w in words if w.lower() in ("creature", "permanent", "artifact", "enchantment", "land", "planeswalker") or w[0].isupper()}
    if not words or '"relation": "host"' not in json.dumps(card):
        return None
    hosts = [a["selector"] for a in card.get("abilities", []) if a.get("keyword") == "enchant" and "selector" in a]
    if len(hosts) == 1 and all(_is_always(hosts[0], w) for w in words):
        return None
    return Refused("enchanted_noun", f"the card speaks of enchanted {', '.join(sorted(words))}, which is not what it may enchant")


def _v(man: dict, key: str, dsl: str) -> dict | None:
    spec = man.get("v06", {}).get(key)
    return spec if spec and dsl_at_least(dsl, str(spec.get("since", "99"))) else None


def _enchant(m: re.Match, man: dict, dsl: str) -> dict | Refused:
    spec = _v(man, "enchant", dsl)
    if spec is None:
        return Refused("keyword_enchant", "the pinned manifest has no enchant at this stamp")
    selector: dict = {"of": spec["of"]}
    if m.group("type") != "permanent":
        selector["types"] = [m.group("type").capitalize()]
    if m.group("basic"):
        selector["supertypes"] = ["Basic"]
    if m.group("yours"):
        selector["controller"] = "you"
    return {"ability": {"kind": "keyword", "keyword": spec["keyword"], spec["field"]: selector}}


def _per(m: re.Match, man: dict, dsl: str) -> dict | Refused:
    if _v(man, "enchant", dsl) is None:
        return Refused("keyword_enchant", "the pinned manifest has no enchant at this stamp")
    of: dict = {"of": "permanent", "controller": "you"}
    names = [w.capitalize() for w in (m.group("a"), m.group("b")) if w]
    of["anyTypes" if len(names) > 1 else "types"] = names

    def amount(n: str):
        # a zero stays the integer 0; N above one is `times`
        return 0 if int(n) == 0 else {"kind": "count", "of": of, **({"times": int(n)} if int(n) > 1 else {})}

    abilities = [{"kind": "static", "static": "modifyPT", "affected": dict(_HOST), "duration": "indefinite",
                  "power": amount(m.group("p")), "toughness": amount(m.group("t"))}]
    if m.group("kw"):
        abilities.append({"kind": "static", "static": "grantKeyword", "keyword": m.group("kw").replace(" ", "_"),
                          "affected": dict(_HOST), "duration": "indefinite"})
    return {"abilities": abilities}


def _banish(m: re.Match, man: dict, dsl: str) -> dict:
    target: dict = {"of": "permanent", "controller": "opponent", "mode": "target"}
    target.update({"anyTypes": ["Creature", "Planeswalker"]} if m.group("pw") else {"types": ["Creature"]})
    return {"ability": {"kind": "triggered", "trigger": {"on": "entersBattlefield", "source": {"self": True}},
                        "effects": [{"node": "moveZone", "destination": "exile", "until": "sourceLeaves",
                                     "target": target}]}}


def _tapped(m: re.Match, man: dict, dsl: str) -> dict | Refused:
    spec = man.get("v06", {}).get("filteredAffected", {})
    since = spec.get("fieldsSince", {}).get("state")
    if since is None or not dsl_at_least(dsl, str(since)) or "tapped" not in spec.get("states", []):
        return Refused("filtered_affected", "the pinned manifest's filtered group cannot say tapped at this stamp")
    return {"ability": {"kind": "static", "static": "grantKeyword", "keyword": m.group("kw"), "duration": "indefinite",
                        "affected": {"of": "permanent", "mode": "each", "controller": "you", "other": True,
                                     "types": ["Creature"], "state": ["tapped"]}}}


def _rider(m: re.Match, man: dict, dsl: str, parse_one) -> dict | Refused | None:
    if _v(man, "riderEffects", dsl) is None:
        return Refused("mana_rider", "the pinned manifest has no rider with effects at this stamp")
    _pid, frag = parse_one(m.group("mana"))
    ability = (frag or {}).get("ability")
    if not ability or len(ability.get("effects", [])) != 1 or ability["effects"][0]["node"] != "addManaIdentity":
        return None
    rider = {"spentOn": {"of": "spell", "types": ["Creature"], "sharesTypeWith": "commander"},
             "effects": [{"node": "scry", "count": int(m.group("n")), "target": {"controller": "you", "of": "player"}}]}
    return {"ability": {**ability, "effects": [{**ability["effects"][0], "rider": rider}]}}


def read(s: str, man: dict, dsl: str, parse_one) -> dict | Refused | None:
    """One text of P171-P175 as a fragment, a refusal, or None."""
    if not dsl_at_least(dsl, "0.43"):
        return None
    if m := _ENCHANT.fullmatch(s):
        return _enchant(m, man, dsl)
    if built := _described(s, man, dsl):
        return built
    if m := _PER.fullmatch(s):
        return _per(m, man, dsl)
    if m := _BANISH.fullmatch(s):
        return _banish(m, man, dsl)
    if m := _TAPPED.fullmatch(s):
        return _tapped(m, man, dsl)
    if m := _RIDER.fullmatch(s):
        return _rider(m, man, dsl, parse_one)
    return None


def reads(sentence: str, man: dict, dsl: str) -> bool:
    """An "Enchant ..." line read here is not a missing keyword."""
    s = " ".join(sentence.split())
    if not dsl_at_least(dsl, "0.43") or _v(man, "enchant", dsl) is None:
        return False
    return bool(_ENCHANT.fullmatch(s) or _described(s, man, dsl)) or isinstance(read_bonus(s, man, dsl), dict)


def join(marked: list[tuple[str, bool]], dsl: str) -> list[tuple[str, bool]]:
    """P175's two sentences as one text."""
    if not dsl_at_least(dsl, "0.43"):
        return marked
    for i in range(len(marked) - 1):
        text = f"{' '.join(marked[i][0].split())} {' '.join(marked[i + 1][0].split())}"
        if _RIDER.fullmatch(text):
            return marked[:i] + [(text, False)] + marked[i + 2:]
    return marked
