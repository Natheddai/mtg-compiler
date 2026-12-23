"""Card batch 11 (ruling COMPILER-2026-12-23-c8d): the shapes of engine 0.3.55 / DSL v0.38, read only at DSL 0.38 or
later (I13) and only where the pinned manifest declares them (C3). Each reader takes a whole sentence and returns None
when any word is unread.
"""

from __future__ import annotations

import re

from .search import Refused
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


def read(sentence: str, man: dict, dsl: str) -> tuple[str, dict] | None:
    if not dsl_at_least(dsl, SINCE):
        return None
    s = sentence.strip()
    if _LAND.fullmatch(s):
        built = additional_land(man, dsl)
        return _missing(built, s) if isinstance(built, Refused) else (ID, {"spell": {"targets": "none", "effects": built}})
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


def trigger_effect(body: str, ctx: dict, man: dict, dsl: str) -> list[dict] | None:
    """"Whenever an Equipment you control enters, you may attach it to target creature you control": "it" is the
    entering Equipment. Same shape as batch 9's "attach that Equipment"."""
    token = _ARTIFACT_TOKEN.fullmatch(body.strip().rstrip("."))
    if token and dsl_at_least(dsl, SINCE):
        return artifact_token(token, man, dsl)
    m = _ATTACH_TARGET.fullmatch(body.strip().rstrip("."))
    if not m or ctx.get("it") != "triggerObject" or not dsl_at_least(dsl, SINCE):
        return None
    from . import batch9
    return batch9.trigger_effect(f"{m.group('may') or ''}attach that equipment to target creature you control",
                                 ctx, man, dsl)
