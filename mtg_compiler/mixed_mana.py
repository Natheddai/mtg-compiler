"""Mana in any combination of colors, and the storage counters that pay for it (DSL 0.45; manifest `v06.abilityShapes`).

P180  <costs>: Put a <kind> counter on <self>.                       -> shape `putNamedCounters`
P181  <costs>, Remove X <kind> counters from <self>: Add X mana in any combination of colors.
      [Spend this mana only to cast <T> spells or activate abilities of <T>s.]
P182  <trigger>, add X mana in any combination of colors, where X is the total power of attacking creatures.
      [Spend this mana only to cast spells.] [Until end of turn, you don't lose this mana as steps and phases end.]

Every effect list is the manifest's `abilityShapes` entry of that name with its "$..." values filled (C3).
"""

from __future__ import annotations

import copy
import re

from . import batch2, batch10, batch14, cost_modifiers
from .search import Refused
from .version import dsl_at_least

SINCE = "0.45"
_SELF = r"(?:~|this (?:artifact|creature|enchantment|equipment|land|permanent))"
_COLORS = ["W", "U", "B", "R", "G"]
_NUMBER = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
_MIX = "mana in any combination of colors"
_PUT = re.compile(r"(?P<costs>[^:\"]+): Put (?P<n>a|an|one|two|three|four|five) (?P<kind>[a-z]+) counters? on " + _SELF
                  + r"\.", re.I)
_REMOVE_MIX = re.compile(
    r"(?P<costs>[^:\"]+), Remove X (?P<kind>[a-z]+) counters from " + _SELF + r": Add X " + _MIX + r"\."
    r"(?: Spend this mana only to cast (?P<type>[A-Z][a-z]+) spells or activate abilities of (?P<types>[A-Z][a-z]+)\.)?")
_ATTACK_MIX = re.compile(
    r"(?P<head>Whenever [^,]+), add X " + _MIX + r", where X is the total power of attacking creatures\."
    r"(?P<spend> Spend this mana only to cast spells\.)?"
    r"(?P<keep> Until end of turn, you don't lose this mana as steps and phases end\.)?")


def _refused(reason: str) -> Refused:
    return Refused("mana_mix", reason)


def shape(name: str, man: dict, dsl: str, values: dict) -> list[dict] | Refused:
    """The effects of the manifest's ability shape `name`, each "$..." replaced by its value."""
    rows = man.get("v06", {}).get("abilityShapes", {}).get("shapes", [])
    row = next((r for r in rows if r["name"] == name and dsl_at_least(dsl, r["since"])), None)
    if row is None:
        return Refused("ability_shape", f"the pinned manifest has no shape {name} at this stamp")

    def fill(node):
        if isinstance(node, str) and node.startswith("$"):
            return copy.deepcopy(values[node])
        if isinstance(node, dict):
            return {k: fill(v) for k, v in node.items()}
        if isinstance(node, list):
            return [fill(v) for v in node]
        return node

    return fill(row["effects"])


def _activated(name: str, costs, man: dict, dsl: str, values: dict) -> dict | Refused | None:
    if costs is None or isinstance(costs, Refused):
        return costs
    effects = shape(name, man, dsl, values)
    if isinstance(effects, Refused):
        return effects
    return {"ability": {"kind": "activated", "costs": costs, "effects": effects}}


def _put(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    kind = batch10.counter_name(m.group("kind"), man, dsl, "static")
    if isinstance(kind, Refused):
        return kind
    return _activated("putNamedCounters", batch14.parse_costs(m.group("costs"), man, dsl), man, dsl,
                      {"$namedCounter": kind, "$n": _NUMBER[m.group("n").lower()]})


def _remove_mix(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    kind = batch10.counter_name(m.group("kind"), man, dsl, "cost")
    if isinstance(kind, Refused):
        return kind
    params = man.get("v06", {}).get("costs", {}).get("kinds", {}).get("removeCounters", {}).get("params", {})
    since = params.get("count", {}).get("orXSince")
    if since is None or not dsl_at_least(dsl, since):
        return _refused("the pinned manifest cannot remove X counters as a cost")
    costs = batch14.parse_costs(m.group("costs"), man, dsl)
    if costs is None or isinstance(costs, Refused):
        return costs
    costs.append({"cost": "removeCounters", "kind": kind, "count": {"kind": "x"}})
    values = {"$mixAmount": {"kind": "x"}, "$mixColors": _COLORS}
    name = "manaMix"
    word = m.group("type")
    if word:
        if m.group("types") != word + "s" or word not in cost_modifiers._vocab(man)[2]:
            return _refused(f"no spend-only restriction for {word} and {m.group('types')}")
        values["$spendOnly"] = {"cast": {"of": "spell", "subtypes": [word]},
                                "activate": {"of": "permanent", "subtypes": [word]}}
        name += "SpendOnly"
    return _activated(name, costs, man, dsl, values)


def _attack_mix(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    head = batch2.parse_head(m.group("head"), man, dsl)
    if head is None or isinstance(head, Refused):
        return head
    values = {"$mixColors": _COLORS, "$mixAmount": {"kind": "total", "stat": "power", "of": {
        "of": "permanent", "types": ["Creature"], "attacking": True}}}
    name = "manaMixTriggered"
    if m.group("spend"):
        values["$spendOnly"] = {"cast": {"of": "spell"}}
        name += "SpendOnly"
    if m.group("keep"):
        name += "Kept"
    effects = shape(name, man, dsl, values)
    if isinstance(effects, Refused):
        return effects
    return {"ability": {"kind": "triggered", "trigger": head[0], "effects": effects}}


_READERS = ((_PUT, _put), (_REMOVE_MIX, _remove_mix), (_ATTACK_MIX, _attack_mix))


def read(s: str, man: dict, dsl: str) -> dict | Refused | None:
    """One text of P180-P182 as {"ability": ...}, a refusal, or None."""
    if not dsl_at_least(dsl, SINCE):
        return None
    for rx, build in _READERS:
        m = rx.fullmatch(s)
        if m:
            return build(m, man, dsl)
    return None


def join(marked: list[tuple[str, bool]], dsl: str) -> list[tuple[str, bool]]:
    """The sentences about the mana just added, read with the sentence that adds it (longest run first)."""
    if not dsl_at_least(dsl, SINCE):
        return marked
    out: list[tuple[str, bool]] = []
    i = 0
    while i < len(marked):
        for n in (3, 2):
            text = " ".join(" ".join(s.split()) for s, _ in marked[i:i + n])
            if i + n <= len(marked) and _MIX in marked[i][0] and (_REMOVE_MIX.fullmatch(text)
                                                                    or _ATTACK_MIX.fullmatch(text)):
                out.append((text, marked[i][1]))
                i += n
                break
        else:
            out.append(marked[i])
            i += 1
    return out
