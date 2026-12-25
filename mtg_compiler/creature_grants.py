"""What creatures get or do: riot, "can't be countered" for your creature spells, a counter for an opponent's spell,
and a counter that comes with bushido and a creature type (DSL 0.46; manifest `v06.abilityShapes`,
`entryReplacements`, `v06.ruleStaticPlayers`).

P196  Creature spells you control can't be countered.
P197  Nontoken creatures you control have riot.
P198  Whenever an opponent casts a spell, you may put a +1/+1 counter on ~.
P199  <costs>: Put a <kind> counter on target creature. That creature gains bushido N and becomes a <Subtype> in addition
      to its other creature types.
"""

from __future__ import annotations

import re

from . import batch10, batch14, cost_modifiers, mixed_mana, token_copy
from .search import Refused
from .version import dsl_at_least

SINCE = "0.46"
_SELF = r"(?:~|this creature)"
_UNCOUNTERABLE = re.compile(r"Creature spells you control can't be countered\.")
_RIOT = re.compile(r"Nontoken creatures you control have riot\.")
_OPPONENT_CAST = re.compile(rf"Whenever an opponent casts a spell, you may put a \+1/\+1 counter on {_SELF}\.")
_MARK = re.compile(r"(?P<costs>\{[^:\"]*): Put a (?P<kind>[a-z]+) counter on target creature\. That creature gains "
                   r"bushido (?P<n>[0-9]+) and becomes an? (?P<type>[A-Z][a-z]+) in addition to its other creature "
                   r"types\.")


def read(s: str, man: dict, dsl: str) -> dict | Refused | None:
    """One text of P196-P199 as {"ability": ...}, a refusal, or None."""
    if not dsl_at_least(dsl, SINCE):
        return None
    v06 = man.get("v06", {})
    if _UNCOUNTERABLE.fullmatch(s):
        players = v06.get("ruleStaticPlayers", {}).get("players", {}).get("cantBeCountered", [])
        since = (v06.get("abilityKinds", {}).get("static", {}).get("fields", {}).get("static", {})
                 .get("valuesSince", {}).get("cantBeCountered"))
        if "you" not in players or since is None or not dsl_at_least(dsl, since):
            return Refused("cant_be_countered", "the pinned manifest cannot stop your spells being countered")
        return {"ability": {"kind": "static", "static": "cantBeCountered", "players": "you",
                            "spells": {"of": "spell", "types": ["Creature"]}, "duration": "whileSourceRemains"}}
    if _RIOT.fullmatch(s):
        entry = man.get("entryReplacements", {})
        since = entry.get("nodesSince", {}).get("riot")
        if since is None or not dsl_at_least(dsl, since) or "riot" not in entry.get("otherScopeNodes", []):
            return Refused("riot_grant", "the pinned manifest cannot give riot to other permanents")
        return {"ability": {"kind": "replacement", "instead": {"node": "riot"}, "duration": "indefinite",
                            "replaces": {"event": "entersBattlefield", "scope": "other",
                                         "affected": {"of": "permanent", "types": ["Creature"], "controller": "you",
                                                      "token": False}}}}
    if _OPPONENT_CAST.fullmatch(s):
        return {"ability": {"kind": "triggered", "trigger": {"on": "castSpell",
                                                             "source": {"of": "spell", "controller": "opponent"}},
                            "effects": [{"node": "addCounters", "kind": "p1p1", "count": 1, "optional": True,
                                         "target": {"self": True}}]}}
    if m := _MARK.fullmatch(s):
        kind = batch10.counter_name(m.group("kind"), man, dsl, "static")
        if isinstance(kind, Refused):
            return kind
        if m.group("type") not in cost_modifiers._vocab(man)[2]:
            return Refused("mark_grant", f"{m.group('type')} is no subtype")
        costs = batch14.parse_costs(m.group("costs"), man, dsl)
        if costs is None or isinstance(costs, Refused):
            return costs
        effects = mixed_mana.shape("markGrantBecome", man, dsl, {"$namedCounter": kind, "$n": int(m.group("n")),
                                                                 "$creatureTypes": [m.group("type")]})
        if isinstance(effects, Refused):
            return effects
        return {"ability": {"kind": "activated", "costs": costs, "effects": effects}}
    return None


def join(marked: list[tuple[str, bool]], dsl: str) -> list[tuple[str, bool]]:
    """The counter and what its creature gains, as one text."""
    return token_copy.joined_runs(marked, (_MARK,)) if dsl_at_least(dsl, SINCE) else marked
