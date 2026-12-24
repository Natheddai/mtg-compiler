"""Auras, and the statics and riders that arrived with them (DSL 0.43).

P171  Enchant [basic] <card type> [you control]   -> keyword `enchant` with its selector (`v06.enchant`)
P172  Enchanted creature gets +N/+M for each <type>[ and/or <type>] you control[ and has <keyword>].
P173  When this Aura enters, exile target <creature or planeswalker> an opponent controls until this Aura leaves ...
P174  Other tapped creatures you control have <keyword>.   (`v06.filteredAffected.states`)
P175  <{T}: Add one mana of any color in your commander's identity>. When that mana is spent to cast a creature spell that
      shares a creature type with your commander, scry N.   (`v06.riderEffects`)
"""

from __future__ import annotations

import re

from .version import dsl_at_least
from .search import Refused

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
    return dsl_at_least(dsl, "0.43") and bool(_ENCHANT.fullmatch(s)) and _v(man, "enchant", dsl) is not None


def join(marked: list[tuple[str, bool]], dsl: str) -> list[tuple[str, bool]]:
    """P175's two sentences as one text."""
    if not dsl_at_least(dsl, "0.43"):
        return marked
    for i in range(len(marked) - 1):
        text = f"{' '.join(marked[i][0].split())} {' '.join(marked[i + 1][0].split())}"
        if _RIDER.fullmatch(text):
            return marked[:i] + [(text, False)] + marked[i + 2:]
    return marked
