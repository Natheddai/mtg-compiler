"""Card batch 11 (ruling COMPILER-2026-12-23-c8d): the shapes of engine 0.3.55 / DSL v0.38, read only at DSL 0.38 or
later (I13) and only where the pinned manifest declares them (C3). Each reader takes a whole sentence and returns None
when any word is unread.
"""

from __future__ import annotations

import re

from .search import CLAUSE, Refused, build_search, parse_filter
from .version import dsl_at_least

SINCE = "0.38"
ID = "P108_batch11"
_LAND = re.compile(r"You may play an additional land this turn\.?", re.I)


def additional_land(man: dict, dsl: str) -> list[dict] | Refused:
    since = man["v06"]["abilityKinds"]["spell"].get("effectsSince", {}).get("additionalLand")
    if since is None or not dsl_at_least(dsl, since):
        return Refused("additional_land", "the pinned manifest has no additional land play in a spell")
    return [{"node": "additionalLand", "target": "you", "count": 1}]


_FLASH = re.compile(r"(?P<cond>(?:as long as|if|during)\b[^,]+, )?(?P<who>.+?) may cast (?P<what>.+?) spells "
                    r"as though (?:they|it) had flash\.?", re.I)


def _subtype(word: str, man: dict) -> str | None:
    listed = man["v06"]["subtypes"]
    groups = listed.values() if isinstance(listed, dict) else [listed]
    return next((w for g in groups for w in g if w.lower() == word.lower()), None)


def flash_permission(m: re.Match, man: dict, dsl: str) -> dict | Refused:
    v06 = man["v06"]
    since = v06["abilityKinds"]["static"]["fields"]["static"].get("valuesSince", {}).get("castAsThoughFlash")
    players = v06.get("ruleStaticPlayers", {}).get("players", {}).get("castAsThoughFlash", [])
    if since is None or not dsl_at_least(dsl, since):
        return Refused("flash_permission", "the pinned manifest has no permission to cast as though it had flash")
    if m.group("who").lower() != "you" or "you" not in players:
        return Refused("flash_permission_player", "flash permission is for you only")
    if m.group("cond"):
        return Refused("flash_permission_condition", "flash permission cannot have a condition")
    subtypes = [_subtype(w, man) for w in re.split(r" and |, (?:and )?", m.group("what"))]
    if None in subtypes:
        return Refused("flash_permission_spells", "these spells are not read")
    return {"kind": "static", "static": "castAsThoughFlash", "players": "you",
            "spells": {"of": "spell", "anySubtypes": subtypes}, "duration": "whileSourceRemains"}


def _missing(built: Refused, s: str) -> tuple[str, dict]:
    return ID, {"missing_only": {"construct": built.construct, "oraclePhrase": s,
                                 "proposedNodeShape": {"note": built.reason}}}


_STORY = re.compile(r"As long as you have an enduring story, (?P<rest>.+)", re.I)
_GROUPS = {"creatures you control": {"types": ["Creature"]},
           "artifacts and creatures you control": {"anyTypes": ["Artifact", "Creature"]},
           "creature tokens you control that are enchanted or equipped":
               {"types": ["Creature"], "token": True, "attachedBy": {"anySubtypes": ["Aura", "Equipment"]}}}
_GROUP = re.compile(r"(?P<subj>" + "|".join(_GROUPS) + r") (?:get \+(?P<p>\d+)/\+(?P<t>\d+)|have (?P<kw>ward \{\d+\}))\.?",
                    re.I)
_EXTRA = re.compile(r"if a triggered ability of an? (?P<sub>[A-Z][a-z]+) you control triggers, that ability triggers an "
                    r"additional time\.?", re.I)


def _story(man: dict, dsl: str) -> dict | Refused:
    spec = man["v06"]["conditions"]["kinds"].get("enduringStory")
    if not spec or not dsl_at_least(dsl, spec.get("since", SINCE)):
        return Refused("enduring_story", "the pinned manifest has no enduring story condition")
    return {"condition": "enduringStory"}


def _while(ability: dict, cond: dict | None) -> dict:
    return dict(ability, duration="asLongAs", **{"while": cond}) if cond else ability


def group_static(m: re.Match, cond: dict | None, man: dict, dsl: str) -> dict | Refused | None:
    from . import grants
    selector = _GROUPS[m.group("subj").lower()]
    since = man["v06"]["filteredAffected"].get("fieldsSince", {})
    if any(f in since and not dsl_at_least(dsl, since[f]) for f in selector):
        return Refused("group_static", "the pinned manifest cannot filter a static's group this way")
    if m.group("kw"):
        item = grants.grant_item(m.group("kw"), man, dsl, [])
        if item is None or isinstance(item, Refused):
            return item
    else:
        item = {"static": "modifyPT", "power": int(m.group("p")), "toughness": int(m.group("t"))}
    affected = {"of": "permanent", "controller": "you", "mode": "each", **selector}
    return _while({"kind": "static", **item, "affected": affected, "duration": "indefinite"}, cond)


def extra_trigger(m: re.Match, cond: dict | None, man: dict, dsl: str) -> dict | Refused | None:
    v06 = man["v06"]
    since = v06["abilityKinds"]["static"]["fields"]["static"].get("valuesSince", {}).get("extraTrigger")
    if since is None or not dsl_at_least(dsl, since):
        return Refused("extra_trigger", "the pinned manifest has no additional trigger")
    sub = _subtype(m.group("sub"), man)
    if sub is None:
        return None
    return _while({"kind": "static", "static": "extraTrigger", "duration": "whileSourceRemains",
                   "affected": {"of": "permanent", "controller": "you", "mode": "each", "subtypes": [sub]}}, cond)


def story_static(s: str, man: dict, dsl: str) -> dict | Refused | None:
    """A static of a group, on its own or while you have an enduring story (which also gates `attackCost`)."""
    story = _STORY.fullmatch(s)
    body, cond = (story.group("rest") if story else s), None
    if story:
        cond = _story(man, dsl)
        if isinstance(cond, Refused):
            return cond
    m = _GROUP.fullmatch(body)
    if m:
        # Without the condition, "creatures you control get ..." is an older reader's sentence.
        if not story and m.group("subj").lower() == "creatures you control":
            return None
        return group_static(m, cond, man, dsl)
    m = _EXTRA.fullmatch(body)
    if m:
        return extra_trigger(m, cond, man, dsl)
    if story:
        from .patterns import parse_text
        abilities = parse_text(body[0].upper() + body[1:], dsl)[0]
        if len(abilities) == 1 and abilities[0].get("static") == "attackCost":
            return _while(abilities[0], cond)
    return None


_SACRIFICE_MANY = re.compile(r"(?P<costs>[^:]{0,80}?[Ss]acrifice (?:two|three|four|five|six|seven|eight|nine|ten) [^:]{1,40}): "
                             r"(?P<body>.+)")
_ONE_SACRIFICE = re.compile(r"Sacrifice (?P<n>[a-z]+) (?P<noun>[A-Z][a-z]+)s")
_COUNTS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
_SEARCH = re.compile(rf"Search your library for {CLAUSE}\.?")


def _either(text: str | None, man: dict) -> dict | None:
    """A search filter; "artifact or Dragon" (a card type or a subtype) is an `anyOf` of the two."""
    got = parse_filter(text)
    if got is not None or not text:
        return got
    types = {t.lower(): t for t in man["v06"]["selector"]["fields"]["types"]["values"]}
    members = []
    for word in text.split(" or "):
        sub = _subtype(word, man)
        if word not in types and sub is None:
            return None
        members.append({"types": [types[word]]} if word in types else {"subtypes": [sub]})
    return {"of": "card", "anyOf": members} if len(members) > 1 else None


def sacrifice_many(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    """"Sacrifice five Treasures: Search your library for ...": a sacrifice cost with a `count` above 1."""
    v06 = man["v06"]
    since = v06["costs"]["kinds"]["sacrifice"]["params"].get("count", {}).get("since")
    if since is None or not dsl_at_least(dsl, since):
        return Refused("sacrifice_count", "the pinned manifest cannot sacrifice more than one permanent as a cost")
    cost = _ONE_SACRIFICE.fullmatch(m.group("costs"))
    if not cost:
        if ", " in m.group("costs"):
            return Refused("sacrifice_count_with_cost", "a sacrifice of more than one must be the ability's only cost")
        return None
    noun = _subtype(cost.group("noun"), man)
    found = _SEARCH.fullmatch(m.group("body"))
    if noun is None or cost.group("n") not in _COUNTS or not found:
        return None
    effect = build_search(found, lambda text: _either(text, man))
    if effect is None or isinstance(effect, Refused):
        return effect
    if "anyOf" in effect["filter"]:
        where = v06["selector"]["fields"]["anyOf"].get("positionsSince", {}).get("search")
        if where is None or not dsl_at_least(dsl, where):
            return Refused("search_any_of", "the pinned manifest cannot search for either of two kinds of card")
    selector = {"of": "permanent", "subtypes": [noun], "controller": "you"}
    return {"kind": "activated", "costs": [{"cost": "sacrifice", "selector": selector, "count": _COUNTS[cost.group("n")]}],
            "effects": [effect]}


def read(sentence: str, man: dict, dsl: str) -> tuple[str, dict] | None:
    if not dsl_at_least(dsl, SINCE):
        return None
    s = sentence.strip()
    built = story_static(s, man, dsl)
    if built is not None:
        return _missing(built, s) if isinstance(built, Refused) else (ID, {"abilities": [built]})
    if _LAND.fullmatch(s):
        built = additional_land(man, dsl)
        return _missing(built, s) if isinstance(built, Refused) else (ID, {"spell": {"targets": "none", "effects": built}})
    m = _SACRIFICE_MANY.fullmatch(s)
    if m:
        built = sacrifice_many(m, man, dsl)
        if built is not None:
            return _missing(built, s) if isinstance(built, Refused) else (ID, {"abilities": [built]})
    m = _FLASH.fullmatch(s)
    if m:
        built = flash_permission(m, man, dsl)
        return _missing(built, s) if isinstance(built, Refused) else (ID, {"abilities": [built]})
    return None


_ATTACH_TARGET = re.compile(r"(?P<may>you may )?attach it to target creature you control", re.I)


_ARTIFACT_TOKEN = re.compile(r'create a colorless (?P<sub>[A-Z][a-z]+) artifact token named (?P<name>[A-Z][a-z]+) with '
                             r'"(?P<static>[^"]+?)\.?" and (?P<equip>equip \{\d+\})', re.I)


def artifact_token(m: re.Match, man: dict, dsl: str) -> list[dict] | None:
    """A named artifact token: no power or toughness, and it carries its own abilities."""
    from . import tokens
    sub = _subtype(m.group("sub"), man)
    abilities = [tokens.read_token_ability(t, dsl) for t in (m.group("static"), m.group("equip"))]
    if sub is None or any(a is None or isinstance(a, Refused) for a in abilities):
        return None
    return [{"node": "createToken", "name": m.group("name"), "types": ["Artifact"], "subtypes": [sub],
             "abilities": abilities, "target": "you"}]


_WAS_ATTACHED = "it was enchanted or equipped"
_RETURN_DIED = re.compile(r"return (?:it|that card) to (?P<where>.+)", re.I)


def died_attached(cond: str, trigger: dict) -> dict | None:
    """"Whenever another nontoken creature you control dies, if it was enchanted or equipped, ...": the dead creature's
    last known state, so it is part of the trigger's source (603.10a). None when the trigger is not such a watcher."""
    source = trigger.get("source", {})
    if cond.lower() != _WAS_ATTACHED or trigger.get("on") != "dies" or source.get("of") != "permanent" \
            or "attachedBy" in source or "ref" in source:
        return None
    return dict(trigger, source=dict(source, attachedBy={"anySubtypes": ["Aura", "Equipment"]}))


def died_return(m: re.Match, man: dict, dsl: str) -> list[dict] | Refused:
    spec = man["v06"]["zoneReturns"].get("diedCard")
    if not spec or not dsl_at_least(dsl, spec.get("since", SINCE)):
        return Refused("died_card_return", "the pinned manifest cannot return the card of a creature that died")
    where = {"its owner's hand": "hand"}.get(m.group("where").lower())
    if where not in spec["destinations"]:
        return Refused("died_card_destination", "a creature that died returns only to its owner's hand")
    return [{"node": spec["node"], "destination": where, "target": {"of": "permanent", "ref": "triggerObject"}}]


def trigger_effect(body: str, ctx: dict, man: dict, dsl: str) -> list[dict] | Refused | None:
    """"Whenever an Equipment you control enters, you may attach it to target creature you control": "it" is the
    entering Equipment. Same shape as batch 9's "attach that Equipment"."""
    token = _ARTIFACT_TOKEN.fullmatch(body.strip().rstrip("."))
    if token and dsl_at_least(dsl, SINCE):
        return artifact_token(token, man, dsl)
    died = _RETURN_DIED.fullmatch(body.strip().rstrip("."))
    if died and ctx.get("events") == ["dies"] and ctx.get("self") is False and ctx.get("it") == "triggerObject" \
            and dsl_at_least(dsl, SINCE):
        return died_return(died, man, dsl)
    m = _ATTACH_TARGET.fullmatch(body.strip().rstrip("."))
    if not m or ctx.get("it") != "triggerObject" or not dsl_at_least(dsl, SINCE):
        return None
    from . import batch9
    return batch9.trigger_effect(f"{m.group('may') or ''}attach that equipment to target creature you control",
                                 ctx, man, dsl)
