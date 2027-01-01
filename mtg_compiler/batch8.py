"""Card batch 8 (ruling COMPILER-2026-12-23-c8a-repin-0.3.52): shapes the pinned engine (0.3.52, DSL v0.35) already accepts.
Everything here is read only at DSL 0.35 or later (I13); the manifest decides what is emitted (C3) and the oracle judges the
finished card (C4).

  P106  "[Other] <Subtype>s | <Subtype> creatures | artifact creatures you control get +N/+M [for each <noun> you control]
        [and have <keywords>]." / "... have <keywords>." -> modifyPT / grantKeyword statics on a filtered group
        (`filteredAffected`). A group the manifest cannot say (colours, legendary, token or nontoken, tapped, attacking,
        "A and B") is refused by name.
  trigger pieces (read inside `batch2.build_trigger`):
        "it gets +N/+M until end of turn"                 on a self trigger: `pump` on the source
        "you may discard a card. If you do, draw a card"  an optional discard and an `ifYouDid` draw
        "you draw N cards and you lose N life"
        "[you may] search your library for ..."           P049's grammar (`search.CLAUSE`) as a triggered effect
        "<this> or another X you control enters and whenever a Y you control enters"
                                                          one trigger on `anySubtypes` [X, Y]; only when the card is an X
"""

from __future__ import annotations

import re

from . import amounts, batch3, batch5, cost_modifiers, events, grants
from .pattern_words import NUMBER
from .search import CLAUSE as SEARCH_CLAUSE, Refused, build_search
from .version import dsl_at_least

SINCE = "0.35"
LORD_ID = "P106_lords"
_PT = r"(?P<p>[+-]\d+)/(?P<t>[+-]\d+)"
LORD_REGEX = re.compile(
    r"^(?P<other>[Oo]ther )?(?P<np>[A-Za-z][A-Za-z' -]*?) you control "
    rf"(?:get {_PT}(?: for each (?P<each>[A-Za-z' -]+?) you control)?(?: and have (?P<kw1>[a-z ,]+))?"
    r"|have (?P<kw2>[a-z ,]+))\.$", re.IGNORECASE)
_UNSAYABLE = (("colour", r"white|blue|black|red|green|colorless|multicolored|monocolored"), ("legendary", r"(?:non)?legendary"),
              ("token", r"(?:non)?tokens?"), ("tapped", r"(?:un)?tapped"), ("attacking", r"attacking|blocking"),
              ("two groups", r"and|or"))


def _refused(why: str) -> Refused:
    return Refused("filtered_affected", why)


def _group(np: str, man: dict) -> dict | Refused | None:
    """"Goblins" / "Goblin creatures" / "artifact creatures" -> the group's noun fields; a named `Refused`; None."""
    types, _supers, subs = cost_modifiers._vocab(man)
    if np.lower() == "artifact creatures":
        return {"types": ["Artifact", "Creature"]}
    words = np.split(" ")
    if len(words) == 2 and words[1].lower() == "creatures" and words[0] in subs:
        return {"types": ["Creature"], "subtypes": [words[0]]}
    if len(words) == 3 and words[2].lower() == "creatures" and words[0] in subs and words[1] in subs:
        return {"types": ["Creature"], "subtypes": words[:2]}                     # "Eldrazi Spawn creatures": both
    if len(words) == 1:
        noun = cost_modifiers._noun(np, types, subs, True)
        if noun and noun[0] == "subtypes":
            return {"subtypes": [noun[1]]}
    for name, pattern in _UNSAYABLE:
        if any(re.fullmatch(pattern, w, re.IGNORECASE) for w in words):
            return _refused(f"the pinned manifest's filtered group cannot say this noun phrase ({name})")
    return None


def build_lord(m: re.Match, man: dict, dsl: str) -> list[dict] | Refused | None:
    """P106 -> one static per part (modifyPT, then grantKeyword), a `Refused`, or None when any word is unread."""
    noun = _group(m.group("np"), man)
    if noun is None or isinstance(noun, Refused):
        return noun
    fa = batch5._v(man).get("filteredAffected")
    if not fa or not dsl_at_least(dsl, fa["since"]):
        return _refused("the pinned manifest has no filtered affected group at this stamp")
    affected = {"of": fa["of"], "mode": fa["mode"], "controller": "you", **noun}
    if m.group("other"):
        affected["other"] = True
    if any(f not in fa["fields"] for f in affected):
        return _refused("a group field is not in the pinned manifest's filteredAffected")
    parts: list[dict] = []
    if m.group("p") is not None:
        pt = _power_toughness(m, man, dsl)
        if pt is None or isinstance(pt, Refused):
            return pt
        parts.append({"static": "modifyPT", **pt})
    words = m.group("kw1") or m.group("kw2")
    if words:
        kws = grants._split_list(words)
        if not kws or len(set(kws)) != len(kws):
            return None
        for kw in kws:
            item = grants.grant_item(kw, man, dsl, [])
            if item is None or isinstance(item, Refused):
                return item
            parts.append(item)
    if any(p["static"] not in fa["nodes"] or not batch5._static_ok(man, p["static"], dsl) for p in parts):
        return _refused("the pinned manifest has no filtered group for that static")
    return [{"kind": "static", **p, "affected": dict(affected), "duration": "indefinite"} for p in parts]


def _power_toughness(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    p, t = int(m.group("p")), int(m.group("t"))
    if p == 0 and t == 0:
        return None
    if m.group("each") is None:
        return {"power": p, "toughness": t}
    bad = batch5._static_amounts_ok(man, dsl, "modifyPT")
    if bad is not None:
        return bad
    spec = batch5._amount_kind(man, "count", dsl, "static")
    if spec is None:
        return Refused("static_amount", "the pinned manifest's count amount is not implemented in a static at this stamp")
    sel = amounts._count_selector(f"{m.group('each')} you control", spec, man, dsl, plural=False)
    if sel is None or isinstance(sel, Refused):
        return sel
    return {key: 0 if n == 0 else {"kind": "count", "of": dict(sel), **({"times": n} if n != 1 else {})}
            for key, n in (("power", p), ("toughness", t))}


def read(sentence: str, dsl: str) -> tuple[str, dict] | None:
    """A sentence no older pattern read -> (pattern id, fragment), or None. Only at DSL 0.35 or later."""
    if not dsl_at_least(dsl, SINCE):
        return None
    s = sentence.strip()
    m = LORD_REGEX.match(s)
    if m is None:
        return None
    built = build_lord(m, events._manifest(), dsl)
    if built is None:
        return None
    if isinstance(built, Refused):
        return LORD_ID, {"missing": {"construct": built.construct, "oraclePhrase": s,
                                     "proposedNodeShape": {"note": built.reason}}}
    return LORD_ID, {"abilities": built}


# ------------------------------------------------------------------------------------------------- a spell's last sentence
_TAIL = re.compile(r"(?:Draw (?:a|two|three) cards?|Scry [1-9]\d*|You gain [1-9]\d* life)\.")


def _shape_key(effect: dict) -> str | None:
    target = effect.get("target")
    if target == "you" or target == {"controller": "you", "of": "player"}:
        return f"{effect['node']}.you"
    return f"{effect['node']}.{target}" if isinstance(target, str) else None


def append_spell_tail(spell: dict | None, sentences: list[str], residue: list[str], dsl: str, parse_tail) \
        -> tuple[dict | None, list[str]]:
    """A spell read from the sentences before it, then "Draw a card." / "Scry N." / "You gain N life." as the last
    sentence -> one effect list in printed order (608.2c), only when the manifest's `effectLists` holds every effect's
    shape; otherwise the sentence stays unread (C4)."""
    if not dsl_at_least(dsl, SINCE) or spell is None or len(residue) != 1 or residue[0] != sentences[-1] \
            or not _TAIL.fullmatch(residue[0].strip()):
        return spell, residue
    el = batch5._v(events._manifest()).get("effectLists")
    tail = parse_tail(residue[0])
    if not el or tail is None or spell.keys() - {"targets", "effects"} or len(tail.get("effects", [])) != 1:
        return spell, residue
    effects = list(spell.get("effects", [])) + tail["effects"]
    shapes = el["shapes"]["spell"]
    if not 1 < len(effects) <= el["maxEffects"] or any(_shape_key(e) not in shapes for e in effects) \
            or any(set(e) & {"if", "optional", "ifYouDid"} for e in effects):
        return spell, residue
    return {**spell, "effects": effects}, []


# ------------------------------------------------------------------------------------------------- trigger pieces
_SELF_PUMP = re.compile(rf"it gets {_PT} until end of turn")
_LOOT = re.compile(r"you may discard a card\. if you do, draw a card", re.IGNORECASE)
_DRAW_LOSE = re.compile(rf"(?:you )?draw (?P<n>{NUMBER}) cards? and (?:you )?lose (?P<k>\d+) life")
_SEARCH = re.compile(rf"(?P<may>[Yy]ou may )?[Ss]earch your library for {SEARCH_CLAUSE}")
_TWO_ENTERS = re.compile(r"Whenever (?:~|this creature) or another (?P<a>[A-Z][a-z-]+) you control enters and whenever an? "
                         r"(?P<b>[A-Z][a-z-]+) you control enters")


def trigger_effect(body: str, ctx: dict, man: dict, dsl: str) -> list[dict] | Refused | None:
    """A whole triggered body this batch reads -> its effects, a `Refused`, or None."""
    if not dsl_at_least(dsl, SINCE):
        return None
    b = body.strip().rstrip(".")
    you = {"controller": "you", "of": "player"}
    m = _SELF_PUMP.fullmatch(b)
    if m and ctx.get("it") == "self":
        if not grants._trigger_shape_ok(man, dsl, "pump", "self"):
            return Refused("trigger_target", "the pinned manifest has no triggered pump on the source")
        return [{"node": "pump", "power": int(m.group("p")), "toughness": int(m.group("t")),
                 "duration": "untilEndOfTurn", "target": {"self": True}}]
    if _LOOT.fullmatch(b):
        return [{"node": "discard", "target": dict(you), "count": 1, "optional": True},
                {"node": "draw", "target": dict(you), "count": 1, "ifYouDid": True}]
    m = _DRAW_LOSE.fullmatch(b)
    if m:
        n = amounts_number(m.group("n"))
        return [{"node": "draw", "target": dict(you), "count": n},
                {"node": "loseLife", "target": dict(you), "amount": int(m.group("k"))}]
    m = _SEARCH.fullmatch(b)
    if m:
        eff = build_search(m)
        if eff is None or isinstance(eff, Refused):
            return eff
        return [dict(eff, optional=True) if m.group("may") else eff]
    return None


def amounts_number(token: str) -> int:
    return int(token) if token.isdigit() else {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
                                                "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}[token]


def two_enters_head(head: str, man: dict, dsl: str) -> tuple[dict, dict] | None:
    """The joined "this or another X enters and whenever a Y enters" head -> (trigger, context), or None. The card must
    itself be an X (`batch5.resolve_self_or_another` checks the marker), so "this" is inside the one selector."""
    if not dsl_at_least(dsl, SINCE):
        return None
    m = _TWO_ENTERS.fullmatch(head)
    if m is None:
        return None
    subs = batch5._v(man)["subtypes"]
    a, b = m.group("a"), m.group("b")
    if a == b or a not in subs or b not in subs:
        return None
    source = {"of": "permanent", "controller": "you", "anySubtypes": [a, b]}
    return ({"on": "entersBattlefield", "source": source},
            {"self": False, "it": "triggerObject", "selfOrAnother": {"noun": ["subtypes", a]}, "events": ["entersBattlefield"]})
