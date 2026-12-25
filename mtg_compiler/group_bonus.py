"""Bonuses for a group named by what it is or what it shares, the counters such a bonus counts, and "can be attached
only to" (DSL 0.45; manifest `v06.filteredAffected`, `v06.attachOnlyTo`, `entryReplacements.counted`).

P183  Each <Subtype> you control gets +N/+M as long as it's a creature.
P184  Creatures that share a color | creature type with equipped creature get +N/+M.
P185  <self> can be attached only to a legendary creature.              -> the card field `attachOnlyTo`
P186  <self> enters with a <kind> counter on it for each creature you control of the chosen type.
"""

from __future__ import annotations

import re

from . import batch10, cost_modifiers
from .search import Refused
from .version import dsl_at_least

SINCE = "0.45"
_SELF = r"(?:~|[Tt]his (?:artifact|creature|enchantment|equipment|permanent))"
_AS_CREATURE = re.compile(r"Each (?P<sub>[A-Z][a-z]+) you control gets \+(?P<p>\d+)/\+(?P<t>\d+) as long as it's a "
                          r"creature\.")
_SHARES = re.compile(r"Creatures that share a (?P<what>color|creature type) with equipped creature get "
                     r"\+(?P<p>\d+)/\+(?P<t>\d+)\.")
_ONLY = re.compile(_SELF + r" can be attached only to a legendary creature\.")
_ENTERS = re.compile(_SELF + r" enters with a (?P<kind>[a-z]+) counter on it for each creature you control of the "
                     r"chosen type\.")
_WHAT = {"color": "color", "creature type": "creatureType"}


def _refused(reason: str) -> Refused:
    return Refused("filtered_affected", reason)


def _bonus(m: re.Match, man: dict, dsl: str, group: dict) -> dict | Refused | None:
    fa = man.get("v06", {}).get("filteredAffected", {})
    affected = {"of": fa.get("of"), "mode": fa.get("mode"), **group}
    for field in affected:
        since = fa.get("fieldsSince", {}).get(field, fa.get("since"))
        if field not in [*fa.get("fields", []), *fa.get("fieldsSince", {})] or since is None or not dsl_at_least(dsl, since):
            return _refused(f"the pinned manifest's filtered group cannot say {field} at this stamp")
    if "sharesWithHost" in group and "modifyPT" not in fa.get("hostNodes", []):
        return _refused("no power and toughness bonus for a group compared with the equipped creature")
    p, t = int(m.group("p")), int(m.group("t"))
    if p == 0 and t == 0:
        return None
    return {"ability": {"kind": "static", "static": "modifyPT", "affected": affected, "power": p, "toughness": t,
                        "duration": "indefinite"}}


def _as_creature(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    sub = m.group("sub")
    if sub not in cost_modifiers._vocab(man)[2]:
        return _refused(f"{sub} is not a subtype")
    return _bonus(m, man, dsl, {"controller": "you", "types": ["Creature"], "subtypes": [sub]})


def _shares(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    return _bonus(m, man, dsl, {"types": ["Creature"], "sharesWithHost": _WHAT[m.group("what")]})


def _only(m: re.Match, man: dict, dsl: str) -> dict | Refused:
    spec = man.get("v06", {}).get("attachOnlyTo")
    if not spec or not dsl_at_least(dsl, spec["since"]) or not {"types", "supertypes"} <= set(spec["lists"]):
        return Refused("attach_only_to", "the pinned manifest cannot restrict what this may be attached to")
    return {"ability": {"_attachOnlyTo": {"of": spec["of"], "types": ["Creature"], "supertypes": ["Legendary"]}}}


def _enters(m: re.Match, man: dict, dsl: str) -> dict | Refused:
    spec = man.get("entryReplacements", {}).get("counted")
    kind = batch10.counter_name(m.group("kind"), man, dsl, "static")
    if isinstance(kind, Refused):
        return kind
    if not spec or not dsl_at_least(dsl, spec["since"]) or not spec.get("namedCounters"):
        return Refused("enters_with_counters", "the pinned manifest cannot count named counters as this enters")
    of = {"of": "permanent", "controller": "you", "types": ["Creature"], "subtypes": [{"chosen": "creatureType"}]}
    return {"ability": {"kind": "replacement", "replaces": {"event": "entersBattlefield", "scope": "self"},
                        "instead": {"node": spec["node"], "kind": kind,
                                    "amount": {"kind": spec["amountKind"], "of": of}},
                        "duration": "indefinite"}}


_READERS = ((_AS_CREATURE, _as_creature), (_SHARES, _shares), (_ONLY, _only), (_ENTERS, _enters))


def read(s: str, man: dict, dsl: str) -> dict | Refused | None:
    """One sentence of P183-P186 as {"ability": ...}, a refusal, or None."""
    if not dsl_at_least(dsl, SINCE):
        return None
    for rx, build in _READERS:
        m = rx.fullmatch(s)
        if m:
            return build(m, man, dsl)
    return None
