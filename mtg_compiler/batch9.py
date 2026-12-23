"""Card batch 9 (ruling COMPILER-2026-12-23-c8b-repin-0.3.53): chosen targets and other shapes of engine 0.3.53 /
DSL v0.36. Everything here is read only at DSL 0.36 or later (I13) and only where the pinned manifest declares the
shape (C3); the oracle judges the finished card (C4). Each reader takes a whole body and returns None when any word is
unread.
"""

from __future__ import annotations

import json
import re

from . import amounts, batch5, events
from .search import CLAUSE as SEARCH_CLAUSE, Refused, build_search
from .version import dsl_at_least

SINCE = "0.36"
_YOU = {"controller": "you", "of": "player"}
_CREATURE = {"mode": "target", "of": "permanent", "types": ["Creature"]}


def _key(man: dict, name: str, dsl: str) -> dict | None:
    spec = batch5._v(man).get(name)
    return spec if spec and dsl_at_least(dsl, str(spec["since"])) else None


def _refused(construct: str, why: str) -> Refused:
    return Refused(construct, why)


# ------------------------------------------------------------------------------------------------- triggered bodies
_ATTACH_IT = re.compile(r"(?P<may>you may )?attach (?:~|this equipment) to it", re.I)
_ATTACH_THAT = re.compile(r"(?P<may>you may )?attach that equipment to target creature you control", re.I)
_TAP = re.compile(r"(?P<may>you may )?tap target creature(?P<theirs> you don't control)?", re.I)
_TAP_SENTENCE = re.compile(r"(?:When|Whenever) [^,]+, (?:you may )?tap target creature(?: you don't control)?\.$", re.I)
_PING_DRAW = re.compile(r"(?:~|this equipment) deals (?P<n>\d+) damage to any target and you draw a card", re.I)


def trigger_effect(body: str, ctx: dict, man: dict, dsl: str) -> list[dict] | Refused | None:
    if not dsl_at_least(dsl, SINCE):
        return None
    b = body.strip().rstrip(".")
    m = _ATTACH_IT.fullmatch(b)
    if m:
        if not _key(man, "attachTriggerObject", dsl):
            return _refused("trigger_attach", "the pinned manifest cannot attach to the trigger object")
        return [_optional({"node": "attach", "attachment": {"self": True},
                           "to": {"of": "permanent", "ref": "triggerObject"}}, m)]
    m = _ATTACH_THAT.fullmatch(b)
    if m:
        word = batch5._v(man)["selector"]["shorthands"]["target"].get("targetCreatureYouControl")
        if not _key(man, "attachTriggerObject", dsl) or word is None:
            return _refused("trigger_attach", "the pinned manifest cannot attach the trigger object to a chosen target")
        return [_optional({"node": "attach", "attachment": {"of": "permanent", "ref": "triggerObject"},
                           "to": json.loads(word)}, m)]
    m = _TAP.fullmatch(b)
    if m:
        spec = _key(man, "triggerListTarget", dsl)
        if not spec or "tap" not in spec["singleNodes"]:
            return _refused("trigger_target", "the pinned manifest has no triggered tap on a chosen target")
        target = dict(_CREATURE, **({"controller": "opponent"} if m.group("theirs") else {}))
        return [_optional({"node": "tap", "target": target}, m)]
    m = _PING_DRAW.fullmatch(b)
    if m:
        spec = _key(man, "triggerListTarget", dsl)
        if not spec or "damage" not in spec["listNodes"] or "any" not in spec["damageOf"]:
            return _refused("trigger_target", "the pinned manifest has no listed damage to any target")
        return [{"node": "damage", "amount": int(m.group("n")), "target": {"mode": "target", "of": "any"}},
                {"node": "draw", "target": dict(_YOU), "count": 1}]
    return None


def _optional(effect: dict, m: re.Match) -> dict:
    return dict(effect, optional=True) if m.group("may") else effect


def read(sentence: str, man: dict, dsl: str) -> tuple[str, dict] | None:
    """A sentence an older reader would refuse first: a triggered chosen-target tap (the missing-construct detector for
    "tap target") and X damage to each creature (P054's amount refusal) -> (pattern id, fragment), or None."""
    if not dsl_at_least(dsl, SINCE):
        return None
    from . import batch2, batch6
    s = sentence.strip()
    if _X_EACH.fullmatch(s):
        built = spell(s, man, dsl)
        return (batch6.SPELL_ID, built) if isinstance(built, dict) else None
    if not _TAP_SENTENCE.match(s):
        return None
    built = batch2.build_trigger(s, man, dsl)
    if isinstance(built, dict) and [e.get("node") for e in built.get("effects", [])] == ["tap"]:
        return batch6.TRIGGER_ID, {"ability": built}
    return None


# ------------------------------------------------------------------------------------------------- activated bodies
_INDESTRUCTIBLE = re.compile(r"another target creature you control gains indestructible until end of turn", re.I)
_COUNTERS_EACH = re.compile(r"put a \+1/\+1 counter on each creature you control", re.I)


def activated(body: str, man: dict, dsl: str) -> list[dict] | Refused | None:
    if not dsl_at_least(dsl, SINCE):
        return None
    b = body.strip().rstrip(".")
    if _INDESTRUCTIBLE.fullmatch(b):
        spec = _key(man, "qualifiedTarget", dsl)
        if not spec or "grantKeyword" not in spec["nodes"]:
            return _refused("activated_target", "the pinned manifest has no qualified activated target")
        return [{"node": "grantKeyword", "keyword": "indestructible", "duration": "untilEndOfTurn",
                 "target": dict(_CREATURE, controller="you", other=True)}]
    if _COUNTERS_EACH.fullmatch(b):
        spec = _key(man, "activatedGroups", dsl)
        if not spec or "addCounters" not in spec["nodes"]:
            return _refused("activated_target", "the pinned manifest has no activated counters on a group")
        return [{"node": "addCounters", "kind": "p1p1", "count": 1,
                 "target": {"of": "permanent", "mode": "each", "controller": "you", "types": ["Creature"]}}]
    return None


# ------------------------------------------------------------------------------------------------- spells
_X_EACH = re.compile(r"~ deals X damage to each creature, where X is the number of (?P<np>creatures on the battlefield)\.",
                     re.I)
_PATH = re.compile(r"Exile target creature\. Its controller may search their library for " + SEARCH_CLAUSE + r"\.", re.I)


def spell(text: str, man: dict, dsl: str) -> dict | Refused | None:
    """A whole spell text -> {"spell": ...}."""
    if not dsl_at_least(dsl, SINCE):
        return None
    s = text.strip()
    m = _X_EACH.fullmatch(s)
    if m:
        spec = batch5._amount_kind(man, "count", dsl, "effect")
        sel = None if spec is None else amounts._count_selector(m.group("np"), spec, man, dsl, plural=True)
        if sel is None or isinstance(sel, Refused):
            return sel
        return {"spell": {"targets": "none", "effects": [{"node": "damage", "amount": {"kind": "count", "of": sel},
                          "target": {"of": "permanent", "mode": "each", "types": ["Creature"]}}]}}
    m = _PATH.fullmatch(s)
    if m:
        el = _key(man, "effectLists", dsl)
        if not el or "search.targetController" not in el["shapes"]["spell"]:
            return _refused("spell_search", "the pinned manifest has no search for the target's controller")
        search = build_search(m)
        if search is None or isinstance(search, Refused):
            return search
        search = dict(search, library="targetController", optional=True)
        return {"spell": {"targets": "targetCreature", "effects": [
            {"node": "moveZone", "destination": "exile", "target": dict(_CREATURE)}, search]}}
    return None
