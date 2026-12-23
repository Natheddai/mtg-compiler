"""Card batch 10 (ruling COMPILER-2026-12-23-c8c-repin-0.3.54): the chosen creature type, named counters and counted
bonuses of engine 0.3.54 / DSL v0.37. Everything here is read only at DSL 0.37 or later (I13) and only where the pinned
manifest declares the shape (C3); the oracle judges the finished card (C4). Each reader takes a whole sentence or body
and returns None when any word is unread.
"""

from __future__ import annotations

import re

from . import amounts, batch5, grants
from .search import Refused
from .version import dsl_at_least

SINCE = "0.37"
ID = "P107_chosen_counted"
_SELF = r"(?:~|this (?:artifact|creature|enchantment|equipment|permanent))"   # a card names itself by its type too
_N = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}


def _v(man: dict) -> dict:
    return man["v06"]


def _since(spec, dsl: str, key: str = "since") -> bool:
    return bool(spec) and dsl_at_least(dsl, str(spec.get(key, "99")))


def chosen_type(man: dict, dsl: str, position: str) -> dict | Refused:
    """The `{"chosen": "creatureType"}` entry at `position`, or a refusal."""
    spec = _v(man)["selector"].get("chosen", {})
    at = spec.get("positionsSince", {}).get(position)
    if at is None or not dsl_at_least(dsl, at) or spec.get("fields", {}).get("subtypes") != "creatureType":
        return Refused("chosen_selector", f"the pinned manifest cannot read the chosen type at {position}")
    return {"chosen": "creatureType"}


def counter_name(name: str, man: dict, dsl: str, use: str) -> str | Refused:
    """A named counter ("charge", "gold") as `kind`, `use` being triggered | cost | static."""
    spec = _v(man).get("namedCounters")
    name = name.lower()
    if not _since(spec, dsl) or not re.fullmatch(spec["pattern"], name):
        return Refused("named_counter", f"the pinned manifest has no {name} counters at this stamp")
    if name in spec["ruled"]:
        return Refused("named_counter", f"{name} counters have rules of their own")
    if use == "triggered" and "triggered" not in spec["kinds"]:
        return Refused("named_counter", "no named counter put by a triggered ability in the pinned manifest")
    if use == "cost":
        kind = _v(man).get("costs", {}).get("kinds", {}).get("removeCounters", {}).get("params", {}).get("kind")
        if not _since(kind, dsl, "namedSince"):
            return Refused("named_counter", "the pinned manifest cannot remove a named counter as a cost")
    return name


# ------------------------------------------------------------------------------------------------- triggered bodies
_PUT = re.compile(r"put (?P<n>a|an|one|two|three|four|five) (?P<kind>[a-z][a-z' -]*?) counters? on " + _SELF, re.I)


def trigger_effect(body: str, man: dict, dsl: str) -> list[dict] | Refused | None:
    if not dsl_at_least(dsl, SINCE):
        return None
    m = _PUT.fullmatch(body.strip().rstrip("."))
    if not m or m.group("kind").lower() in ("+1/+1", "hone"):
        return None
    kind = counter_name(m.group("kind"), man, dsl, "triggered")
    if isinstance(kind, Refused):
        return kind
    return [{"node": "addCounters", "kind": kind, "count": _N[m.group("n").lower()], "target": {"self": True}}]


# ------------------------------------------------------------------------------------------------- activated bodies
_LOSE = re.compile(r"(?P<np>permanents|creatures) your opponents control lose (?P<kws>[a-z ,]+?) until end of turn", re.I)
_ONE_LOSES = re.compile(r".*\btarget\b.* loses? (?:flying|hexproof|indestructible|shroud|[a-z]+ strike).*", re.I)


def activated(body: str, man: dict, dsl: str) -> list[dict] | Refused | None:
    if not dsl_at_least(dsl, SINCE):
        return None
    b = body.strip().rstrip(".")
    if _ONE_LOSES.fullmatch(b):
        return Refused("lose_keyword_target", "the pinned manifest only removes keywords from a group, not one target")
    m = _LOSE.fullmatch(b)
    if not m:
        return None
    spec = _v(man).get("removeKeywordGroup")
    if not _since(spec, dsl) or "activated" not in spec["kinds"]:
        return Refused("lose_keyword", "the pinned manifest has no activated group keyword removal")
    words = grants._split_list(m.group("kws").lower())
    if not words or any(w not in grants._kw_values(man, dsl) for w in words):
        return None
    target = {"of": "permanent", "mode": "each", "controller": "opponent"}
    if m.group("np").lower() == "creatures":
        target["types"] = ["Creature"]
    return [{"node": "removeKeyword", "keywords": words, "duration": "untilEndOfTurn", "target": target}]


# ------------------------------------------------------------------------------------------------- whole sentences
_CHOSEN_GROUP = re.compile(
    r"Creatures you control of the chosen type (?:get \+(?P<p>\d+)/\+(?P<t>\d+)"
    r"(?: for each (?P<counter>[a-z]+) counter on " + _SELF + r")?(?: and have (?P<kw1>[a-z ,]+?))?|have (?P<kw2>[a-z ,]+?))\.?", re.I)
_ATTACHED = re.compile(
    r"(?P<subj>Equipped creature|" + _SELF + r") gets \+(?P<p>\d+)/\+(?P<t>\d+) for each "
    r"(?P<subs>Aura and Equipment|Equipment and Aura|Aura|Equipment) attached to (?P<to>it|" + _SELF + r")"
    r"(?: and has (?P<kw>[^.]+?))?\.?", re.I)
_SHARES = re.compile(r"(?P<subj>Equipped creature|" + _SELF + r") gets \+(?P<p>\d+)/\+(?P<t>\d+) for each other creature you control "
                     r"that shares (?:at least one |a )creature type with it\.?", re.I)
_SELF_COUNT = re.compile(_SELF + r" gets \+(?P<p>\d+)/\+(?P<t>\d+) for each (?P<np>[A-Za-z' ]+? you control)\.?", re.I)
_REMOVE = re.compile(r"(?P<pre>(?:[^:,\"]+, )*)Remove (?P<n>a|an|one|two|three|four|five|X) (?P<kind>[a-z][a-z' -]*?) "
                     r"counters? from " + _SELF + r"(?P<post>(?:, [^:,\"]+)*): (?P<body>.+)")
_PUT_OTHERWISE = re.compile(r"(?:[^\"]*: )?Put (?:a|an|one|two|three|X) (?P<kind>[a-z]+) counters? on [^\"]+\.", re.I)


def _static(node: str, affected: dict, **fields) -> dict:
    return {"kind": "static", "static": node, "affected": dict(affected), "duration": "indefinite", **fields}


def _scaled(m: re.Match, amount: dict) -> dict | None:
    """+N/+M per `amount`: a zero stays the integer 0, N above one is `times`."""
    p, t = int(m.group("p")), int(m.group("t"))
    if p == 0 and t == 0:
        return None
    return {k: 0 if n == 0 else dict(amount, **({"times": n} if n != 1 else {})) for k, n in (("power", p),
                                                                                              ("toughness", t))}


def _amount_ok(man: dict, dsl: str, name: str) -> Refused | None:
    bad = batch5._static_amounts_ok(man, dsl, "modifyPT")
    if bad is not None:
        return bad
    if batch5._amount_kind(man, name, dsl, "static") is None:
        return Refused("static_amount", f"the pinned manifest has no {name} amount in a static at this stamp")
    return None


def _keywords(words: str, man: dict, dsl: str, affected: dict) -> list[dict] | Refused | None:
    out: list[dict] = []
    kws = grants._split_list(words)
    if not kws or len(set(kws)) != len(kws):
        return None
    for kw in kws:
        item = grants.grant_item(kw, man, dsl, [])
        if item is None or isinstance(item, Refused):
            return item
        if item["static"] != "grantKeyword":
            return None
        out.append({"kind": "static", **item, "affected": dict(affected), "duration": "indefinite"})
    return out


def _chosen_group(m: re.Match, man: dict, dsl: str) -> list[dict] | Refused | None:
    chosen = chosen_type(man, dsl, "staticAffected")
    if isinstance(chosen, Refused):
        return chosen
    fa = _v(man).get("filteredAffected")
    if not _since(fa, dsl):
        return Refused("filtered_affected", "the pinned manifest has no filtered affected group at this stamp")
    affected = {"of": fa["of"], "mode": fa["mode"], "controller": "you", "types": ["Creature"], "subtypes": [chosen]}
    out: list[dict] = []
    if m.group("p") is not None:
        if m.group("counter"):
            name = counter_name(m.group("counter"), man, dsl, "static")
            if isinstance(name, Refused):
                return name
            bad = _amount_ok(man, dsl, "countersOn")
            if bad is not None:
                return bad
            pt = _scaled(m, {"kind": "countersOn", "counter": name, "of": "source"})
        else:
            pt = {"power": int(m.group("p")), "toughness": int(m.group("t"))}
        if not pt or pt == {"power": 0, "toughness": 0}:
            return None
        out.append(_static("modifyPT", affected, **pt))
    words = m.group("kw1") or m.group("kw2")
    if words:
        kws = _keywords(words, man, dsl, affected)
        if kws is None or isinstance(kws, Refused):
            return kws
        out += kws
    if any(a["static"] not in fa["nodes"] for a in out):
        return Refused("filtered_affected", "the pinned manifest has no filtered group for that static")
    return out


def _counted(m: re.Match, man: dict, dsl: str, name: str, amount: dict) -> list[dict] | Refused | None:
    bad = _amount_ok(man, dsl, name)
    if bad is not None:
        return bad
    subj = m.groupdict().get("subj") or "~"
    affected = grants._affected(subj if subj.lower() == "equipped creature" else "~", man)
    pt = _scaled(m, amount)
    if affected is None or pt is None:
        return None
    out = [_static("modifyPT", affected, **pt)]
    if m.groupdict().get("kw"):
        kws = _keywords(m.group("kw"), man, dsl, affected)
        if kws is None or isinstance(kws, Refused):
            return kws
        out += kws
    return out


def _sentence(s: str, man: dict, dsl: str) -> list[dict] | Refused | None:
    m = _CHOSEN_GROUP.fullmatch(s)
    if m:
        return _chosen_group(m, man, dsl)
    m = _ATTACHED.fullmatch(s)
    if m:
        if m.group("subj").lower() != "equipped creature" or m.group("to").lower() == "it":
            subs = ["Aura", "Equipment"] if " and " in m.group("subs") else [m.group("subs").capitalize()]
            return _counted(m, man, dsl, "attachedTo",
                            {"kind": "attachedTo", "of": {"anySubtypes": subs}, "to": "affected"})
        return Refused("attached_to_source", "a count of what is attached to the source, not to the boosted creature")
    m = _SHARES.fullmatch(s)
    if m:
        return _counted(m, man, dsl, "sharesType",
                        {"kind": "sharesType", "of": {"of": "permanent", "controller": "you", "types": ["Creature"]},
                         "with": "affected"})
    m = _SELF_COUNT.fullmatch(s)
    if m:
        spec = batch5._amount_kind(man, "count", dsl, "static")
        sel = None if spec is None else amounts._count_selector(m.group("np"), spec, man, dsl, plural=False)
        if sel is None or isinstance(sel, Refused):
            return sel
        return _counted(m, man, dsl, "count", {"kind": "count", "of": sel})
    return None


def read(sentence: str, man: dict, dsl: str, parse_one) -> tuple[str, dict] | None:
    """One sentence -> (pattern id, fragment) or None. `parse_one` reads an activated sentence without the counter cost."""
    if not dsl_at_least(dsl, SINCE):
        return None
    s = sentence.strip()
    m = _REMOVE.fullmatch(s)
    if m:
        return _remove_cost(m, man, dsl, parse_one)
    built = _sentence(s, man, dsl)
    if isinstance(built, list):
        return ID, {"abilities": built}
    if built is None:
        m = _PUT_OTHERWISE.fullmatch(s)
        if not m or m.group("kind").lower() in ("hone", "poison"):
            return None
        built = Refused("named_counter", "a named counter put by an activated ability or a spell is not in the manifest")
    return ID, {"missing_only": {"construct": built.construct, "oraclePhrase": s, "proposedNodeShape": {"note": built.reason}}}


def _remove_cost(m: re.Match, man: dict, dsl: str, parse_one) -> tuple[str, dict] | None:
    def missing(why: str, construct: str = "named_counter"):
        return ID, {"missing_only": {"construct": construct, "oraclePhrase": m.string, "proposedNodeShape": {"note": why}}}
    if m.group("n") == "X":
        return missing("X counters as a cost are not in the manifest")
    kind = counter_name(m.group("kind"), man, dsl, "cost")
    if isinstance(kind, Refused):
        return missing(kind.reason, kind.construct)
    rest = [c for c in (m.group("pre") + m.group("post").lstrip(", ")).split(", ") if c]
    pid, frag = parse_one(f"{', '.join(rest) or '{T}'}: {m.group('body')}")
    ability = (frag or {}).get("ability") or next(iter((frag or {}).get("abilities", [])), None)
    if not ability or ability.get("kind") != "activated":
        return None
    costs = [c for c in ability["costs"] if rest or c["cost"] != "tap"]
    costs.append({"cost": "removeCounters", "kind": kind, "count": _N[m.group("n").lower()]})
    return pid, {"ability": dict(ability, costs=costs)}
