"""C10 (engine 0.3.59 and 0.3.60, DSL 0.42): kept and counted mana, "that many" counters, dice that double, listed
effect lists, exert, per-permanent attack costs and "unless that player pays".

P146  Whenever <head>, add {..}. Until end of turn, you don't lose this mana ...   -> shape `manaKept`
P147  Whenever <head>, you may discard your hand. Draw X ... deals X damage ...    -> shape `discardHandDrawDamage`
P148  Whenever <player> casts their first ... each turn, draw a card unless that
      player pays {X}, where X is this creature's power.                          -> `nth` 1 and shape `drawUnlessPaid`
P149  Whenever equipped creature attacks, put a +1/+1 counter on it.              -> `addCounters` on the trigger object
P150  Whenever equipped creature deals combat damage, roll a dN. If the result ...-> shape `rollThenDouble`
P151  Whenever you roll one or more dice, put a number of <kind> counters on ~
      equal to the result.                                                        -> shape `countersThatMany`
P152  Creatures can't attack you ... pays {X} ..., where X is the number of ...   -> static `attackCost` with `per`
P153  <costs>: Attacking creatures get +N/+M until end of turn.                   -> shape `pumpAttackers`
P154  <costs>: Choose a color. Add an amount of mana of that color equal to ...   -> shape `manaCounted`
P155  <costs>: Add {..}. If any of that mana is spent on a creature spell, ...    -> `addMana` with a haste `rider`
P156  <costs>: Add two mana of different colors.                                  -> `addMana` with `combinations`
P157  <costs>: Roll a dN. and its two "put counters" rows                         -> shape `rollForCounters`
P158  <costs>: Add one mana of any color. Roll a dN.                              -> `addMana`, then `rollDice`
P159  <costs with a counter removed>: <an ability already read>                   -> the `removeCounters` cost

Every listed effect list is copied from the manifest's `abilityShapes`; only its "$..." values are filled (C3).
"""

from __future__ import annotations

import copy
import itertools
import re

from . import batch2, batch10
from .search import Refused
from .version import dsl_at_least

SINCE = "0.42"
ID = "P146_c10"
_COLORS = "WUBRG"
_N = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
_YOU = {"controller": "you", "of": "player"}
_SELF = r"(?:~|this (?:artifact|creature|enchantment|equipment|land|permanent))"
_DASH = r"\s*[—–-]\s*"

_KEPT = re.compile(r"(?P<head>Whenever [^,]+), add (?P<mana>(?:\{[WUBRGC]\})+)\. Until end of turn, you don't lose this "
                   r"mana as steps and phases end\.")
_DISCARD = re.compile(r"(?P<head>Whenever [^,]+), you may discard your hand\. Draw X cards, where X is the number of cards "
                      r"discarded this way\. If you have an enduring story, ~ deals X damage to each opponent\.")
_UNLESS = re.compile(r"(?P<head>Whenever an opponent casts) their first (?P<np>[A-Za-z]+ )?spell each turn, draw a card "
                     r"unless that player pays \{X\}, where X is " + _SELF + r"'s (?P<stat>power|toughness)\.")
_HOST_ATTACKS = re.compile(r"Whenever equipped creature attacks, put (?P<n>a|one|two|three) \+1/\+1 counters? on it\.")
_HOST_ROLL = re.compile(r"Whenever equipped creature deals combat damage, roll a d(?P<sides>\d+)\. If the result is greater "
                        r"than the damage dealt or the result is (?P<least>\d+), double the number of \+1/\+1 counters on "
                        r"that creature\.")
_ROLLED = re.compile(r"Whenever you roll one or more dice, put a number of (?P<kind>[a-z]+) counters on " + _SELF
                     + r" equal to the result\.")
_PER = re.compile(r"Creatures can't attack you(?: or planeswalkers you control)? unless their controller pays \{X\} for "
                  r"each of those creatures, where X is the number of (?P<what>enchantments|artifacts|creatures|lands) "
                  r"you control\.")
_ACTIVATED = re.compile(r"(?P<costs>\{[^:\".]*): (?P<body>.+)")
_PUMP = re.compile(r"Attacking creatures get \+(?P<p>\d+)/\+(?P<t>\d+) until end of turn\.")
_COUNTED = re.compile(r"Choose a color\. Add an amount of mana of that color equal to the number of creatures you control "
                      r"of the chosen type\.")
_RIDER = re.compile(r"Add (?P<mana>(?:\{[WUBRGC]\})+)\. If any of that mana is spent on a creature spell, it gains haste "
                    r"until end of turn\.")
_TWO_COLORS = re.compile(r"Add two mana of different colors\.")
_ROW = r"(?P<min{0}>\d+)" + _DASH + r"(?P<max{0}>\d+) \| Put (?P<n{0}>a|one|two|three) (?P<kind{0}>[a-z]+) counters? on " \
       + _SELF + r"\."
_TABLE = re.compile(r"Roll a d(?P<sides>\d+)\. " + _ROW.format(1) + " " + _ROW.format(2))
_ANY_THEN_ROLL = re.compile(r"Add one mana of any color\. Roll a d(?P<sides>\d+)\.")
_REMOVE = re.compile(r"Remove (?P<n>a|an|one|two|three|four|five|\d+) (?P<kind>[a-z]+) counters? from " + _SELF)
_MANA = re.compile(r"(?:\{(?:\d+|[WUBRGC]|[WUBRG]/[WUBRG])\})+")


def _v(man: dict) -> dict:
    return man.get("v06", {})


def _missing(sentence: str, ref: Refused) -> tuple[None, dict]:
    return None, {"missing_only": {"construct": ref.construct, "oraclePhrase": sentence.strip(),
                                   "proposedNodeShape": {"note": ref.reason}}}


def shape(man: dict, dsl: str, name: str, ability: str, /, **values) -> list[dict] | Refused:
    """The manifest's listed effect list `name` with each "$..." string replaced by the value named after its field."""
    spec = _v(man).get("abilityShapes") or {}
    row = next((s for s in spec.get("shapes", []) if s["name"] == name and s["kind"] == ability
                and dsl_at_least(dsl, str(s.get("since", "99")))), None)
    if row is None:
        return Refused(name, f"the pinned manifest lists no {ability} shape {name} at this stamp")
    used: set[str] = set()

    def fill(node, field):
        if isinstance(node, str) and node.startswith("$"):
            used.add(field)
            return copy.deepcopy(values[field])
        if isinstance(node, dict):
            return {k: fill(v, k) for k, v in node.items()}
        if isinstance(node, list):
            return [fill(v, field) for v in node]
        return node

    effects = fill(copy.deepcopy(row["effects"]), "")
    assert used == set(values), (name, used, set(values))
    return effects


# ------------------------------------------------------------------------------------------------- costs
def parse_costs(text: str, man: dict, dsl: str) -> list[dict] | Refused | None:
    """Activation costs with the three this batch adds: exert, {Q} and a counter removed."""
    kinds = _v(man).get("costs", {}).get("kinds", {})
    out: list[dict] = []
    for part in text.split(", "):
        if part == "{T}":
            cost = {"cost": "tap"}
        elif part == "{Q}":
            cost = {"cost": "untap"}
        elif re.fullmatch(r"Exert " + _SELF, part, re.I):
            cost = {"cost": "exert"}
        elif m := _REMOVE.fullmatch(part):
            kind = batch10.counter_name(m.group("kind"), man, dsl, "cost")
            if isinstance(kind, Refused):
                return kind
            n = m.group("n")
            cost = {"cost": "removeCounters", "kind": kind, "count": int(n) if n.isdigit() else _N[n]}
        elif _MANA.fullmatch(part):
            cost = {"cost": "mana", "amount": part}
        else:
            return None
        spec = kinds.get(cost["cost"])
        if spec is None or not dsl_at_least(dsl, str(spec.get("since", "0.1"))):
            return Refused("activation_cost", f"the pinned manifest has no {cost['cost']} cost at this stamp")
        out.append(cost)
    return out


def _mana(symbols: str) -> list[str]:
    return re.findall(r"\{([WUBRGC])\}", symbols)


# ------------------------------------------------------------------------------------------------- triggers
def _built(head: str, man: dict, dsl: str) -> dict | Refused | None:
    """The trigger of `head` as the general reader builds it (its "or another" marker included), effects to replace."""
    return batch2.build_trigger(f"{head}, draw a card.", man, dsl)


def _with(ability, effects):
    if ability is None or isinstance(ability, Refused):
        return ability
    if isinstance(effects, Refused):
        return effects
    return {**ability, "effects": effects}


def _trigger(s: str, man: dict, dsl: str) -> dict | Refused | None:
    if m := _KEPT.fullmatch(s):
        return _with(_built(m.group("head"), man, dsl),
                     shape(man, dsl, "manaKept", "triggered", combinations=_mana(m.group("mana"))))
    if m := _DISCARD.fullmatch(s):
        return _with(_built(m.group("head"), man, dsl), shape(man, dsl, "discardHandDrawDamage", "triggered"))
    if m := _UNLESS.fullmatch(s):
        np = m.group("np") or ""
        ability = _built(f"{m.group('head')} a {np}spell", man, dsl)
        nth = _v(man)["abilityKinds"]["triggered"]["fields"]["trigger"]["fields"].get("nth")
        if nth is None or not dsl_at_least(dsl, str(nth.get("since", "99"))):
            return Refused("nth_spell", "the pinned manifest has no trigger.nth at this stamp")
        amount = {"kind": "statOf", "of": "source", "stat": m.group("stat")}
        ability = _with(ability, shape(man, dsl, "drawUnlessPaid", "triggered", count=1, generic=amount))
        if isinstance(ability, dict):
            ability["trigger"] = {**ability["trigger"], "nth": 1}
        return ability
    if m := _HOST_ATTACKS.fullmatch(s):
        ability = _built("Whenever equipped creature attacks", man, dsl)
        return _with(ability, [{"node": "addCounters", "kind": "p1p1", "count": _N[m.group("n")],
                                "target": {"of": "permanent", "ref": "triggerObject"}}])
    if m := _HOST_ROLL.fullmatch(s):
        effects = shape(man, dsl, "rollThenDouble", "triggered", sides=int(m.group("sides")),
                        orAtLeast=int(m.group("least")))
        if isinstance(effects, Refused):
            return effects
        return {"kind": "triggered", "effects": effects,
                "trigger": {"on": "dealsDamage", "source": {"of": "permanent", "relation": "host"}, "combat": True}}
    if m := _ROLLED.fullmatch(s):
        kind = batch10.counter_name(m.group("kind"), man, dsl, "triggered")
        if isinstance(kind, Refused):
            return kind
        effects = shape(man, dsl, "countersThatMany", "triggered", kind=kind)
        if isinstance(effects, Refused):
            return effects
        return {"kind": "triggered", "trigger": {"on": "rollsDice", "scope": "you"}, "effects": effects}
    return None


# ------------------------------------------------------------------------------------------------- statics
def _attack_tax(m: re.Match, man: dict, dsl: str) -> dict | Refused:
    from . import batch4
    per_field = _v(man)["abilityKinds"]["static"]["fields"].get("per")
    if per_field is None or not dsl_at_least(dsl, str(per_field.get("since", "99"))):
        return Refused("attack_cost", "the pinned manifest's attackCost has no `per` at this stamp")
    if m.string.find("planeswalkers") >= 0 and "Planeswalker" in man.get("cardTypes", []):
        return Refused("attack_cost", "the pinned manifest's attackCost defender has no planeswalkers")
    duration = batch4._rule_duration(man)
    fields = {"cost": "{1}", "defender": "you"}
    if duration is None or not batch4._static_ok(man, "attackCost", dsl, fields):
        return Refused("attack_cost", "the pinned manifest has no attackCost static at this stamp")
    per = {"of": "permanent", "controller": "you", "types": [m.group("what")[:-1].capitalize()]}
    return {"kind": "static", "static": "attackCost", **fields, "per": per,
            "affected": {"of": "permanent", "mode": "each", "types": ["Creature"]}, "duration": duration}


# ------------------------------------------------------------------------------------------------- activated
def _body(body: str, man: dict, dsl: str) -> list[dict] | Refused | None:
    if m := _PUMP.fullmatch(body):
        return shape(man, dsl, "pumpAttackers", "activated", power=int(m.group("p")), toughness=int(m.group("t")))
    if _COUNTED.fullmatch(body):
        of = {"of": "permanent", "controller": "you", "types": ["Creature"], "subtypes": [{"chosen": "creatureType"}]}
        return shape(man, dsl, "manaCounted", "activated", color=_COLORS[0], orColors=list(_COLORS[1:]), of=of)
    if m := _RIDER.fullmatch(body):
        symbols = _mana(m.group("mana"))
        if len(set(symbols)) != 1:
            return None
        rider = {"spentOn": {"of": "spell", "types": ["Creature"]}, "grantKeyword": "haste",
                 "duration": "untilEndOfTurn"}
        eff = {"node": "addMana", "color": symbols[0], "target": dict(_YOU), "rider": rider}
        if len(symbols) > 1:
            eff["amount"] = len(symbols)
        return [eff]
    if _TWO_COLORS.fullmatch(body):
        return [{"node": "addMana", "combinations": [list(p) for p in itertools.combinations(_COLORS, 2)],
                 "target": dict(_YOU)}]
    if m := _TABLE.fullmatch(body):
        rows = []
        for i in ("1", "2"):
            kind = batch10.counter_name(m.group("kind" + i), man, dsl, "cost")
            if isinstance(kind, Refused):
                return kind
            rows.append({"min": int(m.group("min" + i)), "max": int(m.group("max" + i)),
                         "effects": [{"node": "addCounters", "kind": kind, "count": _N[m.group("n" + i).lower()],
                                      "target": {"self": True}}]})
        return shape(man, dsl, "rollForCounters", "activated", sides=int(m.group("sides")), results=rows)
    if m := _ANY_THEN_ROLL.fullmatch(body):
        return [{"node": "addMana", "color": _COLORS[0], "orColors": list(_COLORS[1:]), "target": dict(_YOU)},
                {"node": "rollDice", "sides": int(m.group("sides")), "target": dict(_YOU)}]
    return None


def _activated(s: str, man: dict, dsl: str, parse_one) -> dict | Refused | None:
    m = _ACTIVATED.fullmatch(s)
    if not m:
        return None
    effects = _body(m.group("body"), man, dsl)
    costs = parse_costs(m.group("costs"), man, dsl)
    if effects is None:
        # P159: an ability already read, with a counter removed as a further cost the older reader can't count.
        if not isinstance(costs, list) or not any(c["cost"] == "removeCounters" and c["count"] > 5 for c in costs):
            return None
        rest = [c for c in m.group("costs").split(", ") if not _REMOVE.fullmatch(c)]
        _pid, frag = parse_one(f"{', '.join(rest) or '{T}'}: {m.group('body')}")
        ability = (frag or {}).get("ability")
        if not ability or ability.get("kind") != "activated":
            return None
        removed = [c for c in costs if c["cost"] == "removeCounters"]
        return {**ability, "costs": [c for c in ability["costs"] if rest or c["cost"] != "tap"] + removed}
    if costs is None or isinstance(costs, Refused):
        return costs
    if isinstance(effects, Refused):
        return effects
    return {"kind": "activated", "costs": costs, "effects": effects}


# ------------------------------------------------------------------------------------------------- entry points
def read(sentence: str, man: dict, dsl: str, parse_one) -> tuple[str | None, dict] | None:
    """One sentence (or a text `join` makes) of this batch, a named refusal, or None."""
    if not dsl_at_least(dsl, SINCE):
        return None
    s = " ".join(sentence.split())
    if m := _PER.fullmatch(s):
        built = _attack_tax(m, man, dsl)
    else:
        built = _trigger(s, man, dsl) or _activated(s, man, dsl, parse_one)
    if built is None:
        return None
    if isinstance(built, Refused):
        return _missing(s, built)
    return ID, {"ability": built}


_JOINS = (_KEPT, _DISCARD, _HOST_ROLL)


def join(marked: list[tuple[str, bool]], man: dict, dsl: str) -> list[tuple[str, bool]]:
    """Sentences that only say one thing together, as one text."""
    if not dsl_at_least(dsl, SINCE):
        return marked
    out: list[tuple[str, bool]] = []
    i = 0
    while i < len(marked):
        s, bound = marked[i]
        for n in (3, 2):
            if bound or i + n > len(marked):
                continue
            text = " ".join(" ".join(x.split()) for x, _ in marked[i:i + n])
            m = _ACTIVATED.fullmatch(text)
            if any(r.fullmatch(text) for r in _JOINS) or (m and any(
                    r.fullmatch(m.group("body")) for r in (_COUNTED, _RIDER, _TABLE, _ANY_THEN_ROLL))):
                out.append((text, False))
                i += n
                break
        else:
            out.append((s, bound))
            i += 1
    return out
