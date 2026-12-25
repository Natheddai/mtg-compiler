"""Attacks that are not blocked, equipped attackers, goad, a token Equipment put on at once, and "historic" spells
(DSL 0.46; manifest `v06.abilityShapes`, `v06.whenCreated`, `v06.triggerLimit`, `v06.castSource`).

P191  Whenever ~ attacks and isn't blocked, you may have it deal damage equal to its power to target creature. If you do,
      it assigns no combat damage this turn.
P192  Whenever ~ attacks, each equipped attacking creature gains <keyword> until end of turn.
P193  When ~ enters, create a colorless Equipment artifact token named <Name> with "Equipped creature gets +P/+T" and
      equip <mana>. When you do, attach it to target creature you control.
P194  Whenever you cast a historic spell, create a Treasure token. This ability triggers only once each turn.
P195  {T}, Sacrifice a <artifact type>: Goad target creature.
"""

from __future__ import annotations

import copy
import re

from . import cost_modifiers, mixed_mana, token_copy
from .keywords import KEYWORD_PHRASES
from .search import Refused
from .version import dsl_at_least

SINCE = "0.46"
_SELF = r"(?:~|this creature)"
_MANA = r"(?:\{(?:[0-9]+|[WUBRGC])\})+"
_UNBLOCKED = re.compile(rf"Whenever {_SELF} attacks and isn't blocked, you may have it deal damage equal to its power to "
                        rf"target creature\. If you do, {_SELF} assigns no combat damage this turn\.")
_EQUIPPED = re.compile(rf"Whenever {_SELF} attacks, each equipped attacking creature gains (?P<kw>[a-z ]+) until end of "
                       r"turn\.")
_ARM = re.compile(r"When (?:~|this creature) enters, create a colorless Equipment artifact token named "
                  r"(?P<name>[A-Z][a-z]+) with \"Equipped creature gets \+(?P<p>[0-9]+)/\+(?P<t>[0-9]+)\" and equip "
                  rf"(?P<mana>{_MANA})\. When you do, attach it to target creature you control\.")
_HISTORIC = re.compile(r"Whenever you cast a historic spell, create a Treasure token\. This ability triggers only once "
                       r"each turn\.")
_GOAD = re.compile(r"\{T\}, Sacrifice an? (?P<noun>[A-Z][a-z]+): Goad target creature\.")
_YOU = {"controller": "you", "of": "player"}


def read(s: str, man: dict, dsl: str) -> dict | Refused | None:
    """One text of P191-P195 as {"ability": ...}, a refusal, or None."""
    if not dsl_at_least(dsl, SINCE):
        return None
    v06 = man.get("v06", {})
    if _UNBLOCKED.fullmatch(s):
        return _triggered({"on": "attacksUnblocked", "source": {"self": True}},
                          mixed_mana.shape("damageThenNoCombatDamage", man, dsl, {}))
    if m := _EQUIPPED.fullmatch(s):
        keyword = KEYWORD_PHRASES.get(m.group("kw"))
        if keyword is None or keyword not in man.get("keywords", []):
            return Refused("keyword_grant", f"{m.group('kw')} is no keyword of the pinned manifest")
        return _triggered({"on": "attacks", "source": {"self": True}},
                          mixed_mana.shape("equippedAttackersGain", man, dsl, {"$keyword": keyword}))
    if m := _ARM.fullmatch(s):
        made = v06.get("whenCreated")
        if made is None or not dsl_at_least(dsl, made["since"]):
            return Refused("trigger_reflexive", "the pinned manifest has no 'when you do' after a token")
        token = {"node": "createToken", "name": m.group("name"), "types": ["Artifact"], "subtypes": [made["subtype"]],
                 "count": made["count"], "target": dict(_YOU), "abilities": [
                     {"kind": "static", "static": "modifyPT", "power": int(m.group("p")), "toughness": int(m.group("t")),
                      "duration": "whileSourceRemains", "affected": {"of": "permanent", "relation": "host"}},
                     {"kind": "keyword", "keyword": "equip", "costs": [{"cost": "mana", "amount": m.group("mana")}]}]}
        return _triggered({"on": "entersBattlefield", "source": {"self": True}},
                          [token, copy.deepcopy(made["whole"])])
    if _HISTORIC.fullmatch(s):
        limit = v06.get("triggerLimit", {}).get("also")
        spells = v06.get("castSource", {})
        if (limit is None or not dsl_at_least(dsl, limit["since"]) or "historic" not in spells.get("fields", [])
                or not dsl_at_least(dsl, spells["since"])):
            return Refused("trigger_limit", "the pinned manifest cannot limit a historic-spell trigger to once a turn")
        built = _triggered({"on": "castSpell", "source": {"of": "spell", "controller": "you", "historic": True}},
                           [{"node": "createToken", "predefined": "Treasure", "target": dict(_YOU)}])
        built["ability"]["limit"] = "oncePerTurn"
        return built
    if m := _GOAD.fullmatch(s):
        if m.group("noun") not in cost_modifiers._vocab(man)[2]:
            return Refused("sacrifice_cost", f"{m.group('noun')} is no subtype")
        effects = mixed_mana.shape("goadTarget", man, dsl, {})
        if isinstance(effects, Refused):
            return effects
        costs = [{"cost": "tap"}, {"cost": "sacrifice", "selector": {"of": "permanent", "controller": "you",
                                                                     "subtypes": [m.group("noun")]}}]
        return {"ability": {"kind": "activated", "costs": costs, "effects": effects}}
    return None


def _triggered(trigger: dict, effects: list | Refused) -> dict | Refused:
    if isinstance(effects, Refused):
        return effects
    return {"ability": {"kind": "triggered", "trigger": trigger, "effects": effects}}


_JOINED = (_UNBLOCKED, _ARM, _HISTORIC)


def join(marked: list[tuple[str, bool]], dsl: str) -> list[tuple[str, bool]]:
    """A trigger and the sentence that goes with it, as one text."""
    return token_copy.joined_runs(marked, _JOINED) if dsl_at_least(dsl, SINCE) else marked
