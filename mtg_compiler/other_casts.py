"""Other ways to cast a spell (DSL 0.44; manifest `v06.castFree`, `v06.castWays` and three `v06.abilityShapes`).

P176  Overload {cost} (702.96) and Flashback {cost} / Flashback—Tap an untapped <what> you control (702.34):
      `overload` / `flashback` on the spell.
P177  You may cast a <kind of> spell [with mana value ...] from your hand without paying its mana cost: effect `castFree`,
      alone, after the rest of a spell, after a trigger phrase (with "draw N cards, then") or as an activated ability.
P178  You may pay {X} rather than pay the mana cost for <kind> spells you cast ...: static `castForManaValue`.
P179  The two whole spells the manifest lists as shapes: exile a creature you don't control for a basic land, and prevent
      all damage from the colour of your choice.
"""

from __future__ import annotations

import copy
import json
import re

from . import batch2
from .search import Refused
from .version import dsl_at_least

SINCE = "0.44"

_OVERLOAD = re.compile(r"Overload (?P<cost>\S+?)\.?")
_FLASH_MANA = re.compile(r"Flashback (?P<cost>(?:\{[^}]*\})+)\.?")
_FLASH_TAP = re.compile(r"Flashback ?— ?Tap an untapped (?:(?P<color>white|blue|black|red|green) )?"
                        r"(?P<what>creature|artifact|enchantment|land|[A-Z][a-z]+) you control\.")
_WAY_LINE = re.compile(r"(?:Overload|Flashback)\b")
_COLORS = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}
_TYPES = {"creature": "Creature", "artifact": "Artifact", "enchantment": "Enchantment", "instant": "Instant",
          "sorcery": "Sorcery", "planeswalker": "Planeswalker", "land": "Land"}
_NUMBERS = {"a": 1, "two": 2, "three": 3}

_MV = (r"with mana value (?:(?P<most>\d+) or less|less than or equal to (?P<upto>\d+|that damage)"
       r"|equal to (?P<exact>\d+))")
_CAST = (r"[Yy]ou may cast an? (?P<kind>(?:[A-Za-z][a-z-]* (?:or [A-Za-z][a-z-]* )?)?)spell "
         r"(?:(?:" + _MV + r") from your hand|from your hand(?: " + _MV.replace("?P<most>", "?P<most2>")
         .replace("?P<upto>", "?P<upto2>").replace("?P<exact>", "?P<exact2>") + r")?) without paying its mana cost\.")
_ALONE = re.compile(_CAST)
_ACTIVATED = re.compile(r"(?P<costs>\{[^:\".]*): " + _CAST)
_TRIGGERED = re.compile(r"(?P<head>(?:When|Whenever|At) [^\"]+?), (?:draw (?P<n>a|two|three) cards?, then )?" + _CAST)
_SAMURAI = re.compile(r"You may pay \{X\} rather than pay the mana cost for (?P<kind>[A-Za-z][a-z-]*) spells you cast, "
                      r"where X is that spell's mana value\.")
_SHAPES = {
    "exileTargetForLand": "Exile target creature you don't control. For each creature exiled this way, its controller "
                          "searches their library for a basic land card. Those players put those cards onto the "
                          "battlefield tapped, then shuffle.",
    "preventDamageFromColor": "Prevent all damage that sources of the color of your choice would deal this turn.",
}


def _refused(reason: str) -> Refused:
    return Refused("cast_way", reason)


def _spec(man: dict, dsl: str, key: str) -> dict | None:
    spec = man.get("v06", {}).get(key)
    return spec if spec and dsl_at_least(dsl, str(spec.get("since", "99"))) else None


def _selector(word: str, man: dict) -> dict | None:
    """"Samurai", "creature", "instant or sorcery" -> the fields of a spell selector, or None."""
    words = word.split(" or ")
    types = [_TYPES[w.lower()] for w in words if w.lower() in _TYPES]
    if len(types) == len(words):
        return {"types" if len(types) == 1 else "anyTypes": types}
    if len(words) == 1 and words[0] in man["v06"]["subtypes"]:
        return {"subtypes": words}
    return None


def _cast_free(m: re.Match, man: dict, dsl: str) -> dict | Refused:
    if _spec(man, dsl, "castFree") is None:
        return _refused("the pinned manifest has no castFree at this stamp")
    effect: dict = {"node": "castFree", "from": "hand", "optional": True, "target": "you"}
    groups = m.groupdict()
    most = groups["most"] or groups["most2"] or groups["upto"] or groups["upto2"]
    exact = groups["exact"] or groups["exact2"]
    if most or exact:
        value = most or exact
        effect["manaValue"] = {"kind": "eventAmount"} if value == "that damage" else int(value)
        effect["compare"] = "=" if exact else "<="
    kind = groups["kind"].strip()
    if kind:
        fields = _selector(kind, man)
        if fields is None:
            return _refused(f"no spell filter for {kind!r}")
        effect["filter"] = {"of": "spell", **fields}
    return effect


def _shape(name: str, man: dict, dsl: str) -> dict | Refused:
    for shape in man.get("v06", {}).get("abilityShapes", {}).get("shapes", []):
        if shape["name"] == name and dsl_at_least(dsl, shape["since"]):
            return {"spell": {"targets": shape["targets"], "effects": copy.deepcopy(shape["effects"])}}
    return _refused(f"the pinned manifest has no shape {name} at this stamp")


def read(s: str, man: dict, dsl: str, costs_of) -> dict | Refused | None:
    """One text of P177-P179 as a fragment ({"ability": ...} or {"spell": ...}), a refusal, or None."""
    if not dsl_at_least(dsl, SINCE):
        return None
    for name, text in _SHAPES.items():
        if s == text:
            return _shape(name, man, dsl)
    m = _SAMURAI.fullmatch(s)
    if m:
        players = man.get("v06", {}).get("ruleStaticPlayers", {}).get("players", {}).get("castForManaValue")
        fields = _selector(m.group("kind"), man)
        if players is None or fields is None:
            return _refused("no castForManaValue for this kind of spell")
        return {"ability": {"kind": "static", "static": "castForManaValue", "players": "you",
                            "spells": {"of": "spell", **fields}, "duration": "whileSourceRemains"}}
    m = _ALONE.fullmatch(s)
    if m:
        effect = _cast_free(m, man, dsl)
        return effect if isinstance(effect, Refused) else {"spell": {"targets": "none", "effects": [effect]}}
    m = _ACTIVATED.fullmatch(s) or _TRIGGERED.fullmatch(s)
    if m is None:
        return None
    effect = _cast_free(m, man, dsl)
    if isinstance(effect, Refused):
        return effect
    effect["target"] = {"controller": "you", "of": "player"}
    if m.re is _ACTIVATED:
        costs = costs_of(m.group("costs"), man, dsl)
        if costs is None or isinstance(costs, Refused):
            return costs
        return {"ability": {"kind": "activated", "costs": costs, "effects": [effect]}}
    ability = batch2.build_trigger(f"{m.group('head')}, draw a card.", man, dsl)
    if ability is None or isinstance(ability, Refused):
        return ability
    if effect.get("manaValue") == {"kind": "eventAmount"} \
            and ability["trigger"]["on"] not in man["v06"]["eventReferences"]["amountEvents"]:
        return _refused("\"that damage\" needs a trigger with an amount")
    n = m.group("n")
    draw = [{**ability["effects"][0], "count": _NUMBERS[n]}] if n else []
    return {"ability": {**ability, "effects": draw + [effect]}}


def join(marked: list[tuple[str, bool]], dsl: str) -> list[tuple[str, bool]]:
    """The three sentences of the exile-for-land spell as one text."""
    if not dsl_at_least(dsl, SINCE):
        return marked
    out: list[tuple[str, bool]] = []
    i = 0
    while i < len(marked):
        text = " ".join(" ".join(s.split()) for s, _ in marked[i:i + 3])
        if text == _SHAPES["exileTargetForLand"]:
            out.append((text, False))
            i += 3
        else:
            out.append(marked[i])
            i += 1
    return out


def append_free_cast(spell: dict | None, sentences: list[str], residue: list[str], man: dict, dsl: str,
                     shape_key) -> tuple[dict | None, list[str]]:
    """A spell read from the sentences before it, then the free cast as the last sentence -> one effect list in printed
    order (608.2c), only when the manifest's `effectLists` holds every effect's shape (C4)."""
    if not dsl_at_least(dsl, SINCE) or spell is None or len(residue) != 1 or residue[0] != sentences[-1]:
        return spell, residue
    m = _ALONE.fullmatch(" ".join(residue[0].split()))
    el = man.get("v06", {}).get("effectLists")
    if m is None or not el or spell.keys() - {"targets", "effects"}:
        return spell, residue
    effect = _cast_free(m, man, dsl)
    if isinstance(effect, Refused):
        return spell, residue
    effects = list(spell.get("effects", [])) + [effect]
    shapes = el["shapes"]["spell"]
    if not 1 < len(effects) <= el["maxEffects"] or any(shape_key(e) not in shapes for e in effects) \
            or any(set(e) & {"if", "ifYouDid"} for e in effects):
        return spell, residue
    return {**spell, "effects": effects}, []


def split_ways(marked: list[tuple[str, bool]], dsl: str) -> tuple[list[tuple[str, bool]], list[str]]:
    """The overload and flashback lines, taken out before the rest of the card is read."""
    if not dsl_at_least(dsl, SINCE):
        return marked, []
    lines = [s for s, bound in marked if not bound and _WAY_LINE.match(s)]
    return [(s, b) for s, b in marked if b or s not in lines], lines


def _way(line: str, man: dict, ways: dict) -> tuple[str, object] | Refused:
    """One line -> (spell field, value), or a refusal by name."""
    mana = re.compile(ways["manaPattern"])
    m = _OVERLOAD.fullmatch(line)
    if m:
        return ("overload", m.group("cost")) if mana.fullmatch(m.group("cost")) else \
            _refused("an overload cost with a hybrid, Phyrexian or X symbol")
    m = _FLASH_MANA.fullmatch(line)
    if m:
        return ("flashback", {"mana": m.group("cost")}) if mana.fullmatch(m.group("cost")) else \
            _refused("a flashback cost with a hybrid, Phyrexian or X symbol")
    m = _FLASH_TAP.fullmatch(line)
    if m:
        what, color = m.group("what"), m.group("color")
        fields = _selector(what, man)
        if fields is None:
            return _refused(f"no tap filter for {what!r}")
        tap = {"of": "permanent", "controller": "you", **fields}
        if color:
            tap["colors"] = [_COLORS[color]]
        return "flashback", {"tap": tap}
    return _refused("a flashback or overload cost other than mana or tapping one permanent")


def apply_ways(lines: list[str], spell: dict | None, modes: dict | None, residue: list[str], man: dict,
               dsl: str) -> tuple[dict | None, list[str], list[dict]]:
    """Put the overload or flashback line on the spell that was read, or leave the line unread with a named reason."""
    if not lines:
        return spell, residue, []
    ways = _spec(man, dsl, "castWays")
    why: Refused | None = None
    built = None
    if ways is None:
        why = _refused("the pinned manifest has no castWays at this stamp")
    elif len(lines) > ways["perCard"]:
        why = _refused("overload and flashback on one card")
    elif modes is not None or spell is None or residue or any(f in spell for f in ways["notBeside"]):
        why = _refused("not beside modes or gift, and only on a spell that is read whole")
    else:
        built = _way(lines[0], man, ways)
        if isinstance(built, Refused):
            why = built
    if why is None:
        field, value = built
        if field == "flashback":
            return {**spell, field: value}, residue, []
        rule, changed = ways["overloaded"], 0
        effects = copy.deepcopy(spell.get("effects", []))
        for effect in effects:
            target = effect.get("target")
            if isinstance(target, str):                  # the word as its selector: the engine changes the mode
                word = man["v06"]["selector"]["shorthands"]["target"].get(target)
                target = json.loads(word) if word else target
            if isinstance(target, dict) and target.get("mode") == rule["was"] and rule["without"] not in target:
                effect["target"] = target
                changed += 1
        if changed:
            return {**spell, "effects": effects, field: value}, residue, []
        why = _refused("an overload with no effect to change")
    missing = [{"construct": why.construct, "oraclePhrase": line.strip(), "proposedNodeShape": {"note": why.reason}}
               for line in lines]
    return spell, residue + lines, missing
