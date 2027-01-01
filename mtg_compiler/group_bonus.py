"""Bonuses for a group named by what it is or what it shares, the counters such a bonus counts, and "can be attached
only to" (DSL 0.45; manifest `v06.filteredAffected`, `v06.attachOnlyTo`, `entryReplacements.counted`).

P183  Each <Subtype> you control gets +N/+M as long as it's a creature.
P184  Creatures that share a color | creature type with equipped creature get +N/+M.
P185  <self> can be attached only to a legendary creature.              -> the card field `attachOnlyTo`
P186  <self> enters with a <kind> counter on it for each creature you control of the chosen type.
P232  [All | Each | Other] <description> [you control | your opponents control] get +N/+M [and have <keywords>], or have
      <keywords>, for every group the manifest can describe (type, subtype, token, untapped, other). "All" and no owner reach
      every player's; a type name without "creature" is a permanent of that type (`read_group`, 0.49).
"""

from __future__ import annotations

import re

from . import batch10, bonus_body, cost_modifiers, object_phrases
from .search import Refused
from .version import dsl_at_least

SINCE = "0.45"
GROUP_SINCE = "0.49"
_GROUP = re.compile(r"(?P<np>[A-Z][A-Za-z -]*?) (?P<body>(?P<one>gets|has|get|have) .+)\.")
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


def read_group(s: str, man: dict, dsl: str) -> dict | Refused | None:
    """P232, asked only of a sentence no other reader read."""
    m = _GROUP.fullmatch(s) if dsl_at_least(dsl, GROUP_SINCE) else None
    if m is None or (m["one"][-1] == "s") != bool(re.match(r"Each\b", m["np"])):
        return None
    sel = object_phrases.objects(m["np"], man)
    if sel is None or sel.get("mode") != "each":
        return None
    if "anySubtypes" in sel and re.fullmatch(r"have [a-z ]+", m["body"]):
        return _each_subtype(s, m, sel, man, dsl)
    built = bonus_body.read(m["body"], sel, man, dsl, cant=False, quoted=False)
    if not isinstance(built, list):
        return built
    fa = man["v06"]["filteredAffected"]
    since = {**{f: fa["since"] for f in fa["fields"]}, **fa["fieldsSince"]}
    bad = [f for f in sel if f not in since or not dsl_at_least(dsl, since[f])]
    bad += [x for x in sel.get("state", []) if x not in fa["states"]]
    if bad or not set(sel) & set(fa["requiredOneOf"]):
        return _refused(f"the pinned manifest's filtered group cannot say this description ({', '.join(bad) or 'no type'})")
    return {"abilities": built}


def _each_subtype(s: str, m: re.Match, sel: dict, man: dict, dsl: str) -> dict | Refused:
    """"Other Treefolk and Forests you control have indestructible": a group of one subtype is all the engine's statics take,
    so one static for each. Only for one keyword, which a permanent of both kinds has twice to no effect; "get
    +1/+1" would count twice."""
    out: list[dict] = []
    for sub in sel["anySubtypes"]:
        one = {**{f: v for f, v in sel.items() if f != "anySubtypes"}, "subtypes": [sub]}
        built = bonus_body.read(m["body"], one, man, dsl, cant=False, quoted=False)
        if not isinstance(built, list):
            return built
        out += built
    if len(out) != len(sel["anySubtypes"]) or any(a.get("static") != "grantKeyword" or a.get("keyword") != "indestructible" for a in out):
        return _refused("one static for each of two subtypes says only \"have indestructible\"")
    return {"abilities": out}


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
