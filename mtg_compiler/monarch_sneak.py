"""The monarch, casting creature spells from your graveyard, and sneak (DSL 0.47; manifest `v06.abilityShapes`,
`v06.conditions`, `v06.costModifier`, `v06.staticNodes`, `v06.sneak`).

P216  When <head> enters, [if there is no monarch,] you become the monarch.
P217  Equip {N}. This ability costs {M} less to activate if you're the monarch.
P218  During your turn, you may cast creature spells with power or toughness N or less from your graveyard. If you
      cast a spell this way, that creature enters with a finality counter on it.
P219  Sneak {cost}
"""

from __future__ import annotations

import re
from typing import Callable

from . import mixed_mana, token_copy
from .search import Refused
from .version import dsl_at_least

SINCE = "0.47"
_MONARCH = re.compile(r"(?P<head>When(?:ever)? [^,.]+ enters), (?P<if>if there is no monarch, )?you become the monarch\.")
_EQUIP = re.compile(r"Equip (?P<cost>(?:\{(?:[0-9]+|[WUBRGC])\})+)\. This ability costs (?P<less>\{[0-9]+\}) less to "
                    r"activate if you're the monarch\.")
_GRAVE = re.compile(r"During your turn, you may cast creature spells with power or toughness (?P<n>[0-9]+) or less "
                    r"from your graveyard\. If you cast a spell this way, that creature enters with a finality counter "
                    r"on it\.")
_SNEAK = re.compile(r"Sneak (?P<cost>(?:\{[^}]+\})+)\.?")


def _v06(man: dict) -> dict:
    return man.get("v06", {})


def _has_since(spec: dict | None, dsl: str, key: str = "since") -> bool:
    return bool(spec) and key in spec and dsl_at_least(dsl, str(spec[key]))


def read(s: str, man: dict, dsl: str, read_sentence: Callable[[str], dict]) -> dict | Refused | None:
    """One text of P216-P219 as {"ability": ...}, a refusal, or None."""
    if not dsl_at_least(dsl, SINCE):
        return None
    if m := _MONARCH.fullmatch(s):
        return _monarch(m, man, dsl, read_sentence)
    if m := _EQUIP.fullmatch(s):
        if not _has_since(_v06(man).get("costModifier"), dsl, "keywordSelfSince"):
            return Refused("equip_discount", "the pinned manifest has no cost modifier on an equip ability")
        return {"ability": {"kind": "keyword", "keyword": "equip", "costs": [{"cost": "mana", "amount": m["cost"]}],
                            "costModifier": {"direction": "reduce", "amount": {"mana": m["less"]}, "ifMonarch": True}}}
    if m := _GRAVE.fullmatch(s):
        if not _has_since(_v06(man).get("abilityKinds", {}).get("static", {}).get("fields", {}).get("withCounter"), dsl):
            return Refused("cast_from_graveyard", "the pinned manifest cannot cast from a graveyard")
        rows = [{"types": ["Creature"], "stats": [{"stat": stat, "op": "<=", "value": int(m["n"])}]}
                for stat in ("power", "toughness")]
        return {"ability": {"kind": "static", "static": "castFromGraveyard", "players": "you",
                            "spells": {"of": "spell", "anyOf": rows}, "during": "yourTurn", "withCounter": "finality",
                            "duration": "whileSourceRemains"}}
    if m := _SNEAK.fullmatch(s):
        spec = _v06(man).get("sneak")
        if not _has_since(spec, dsl):
            return Refused("sneak", "the pinned manifest has no sneak")
        if not re.fullmatch(spec["manaPattern"], m["cost"]):
            return Refused("sneak", "a sneak cost with a symbol the manifest does not list")
        return {"ability": {"_sneak": m["cost"]}}          # the card field `sneak` (pipeline)
    return None


def _monarch(m: re.Match, man: dict, dsl: str, read_sentence: Callable[[str], dict]) -> dict | Refused | None:
    """The trigger head is read by the usual trigger readers, on a plain draw; its effect is then replaced."""
    effects = mixed_mana.shape("becomeMonarch", man, dsl, {})
    if isinstance(effects, Refused):
        return effects
    drawn = read_sentence(f"{m['head']}, draw a card.").get("ability") or {}
    if set(drawn) != {"kind", "trigger", "effects"} or drawn["kind"] != "triggered":
        return None
    ability = {**drawn, "effects": effects}
    if m["if"]:
        condition = _v06(man).get("conditions", {}).get("kinds", {}).get("noMonarch")
        if not _has_since(condition, dsl) or "interveningIf" not in condition["positions"]:
            return Refused("monarch", "the pinned manifest has no condition noMonarch")
        ability["interveningIf"] = {"condition": "noMonarch"}
    return {"ability": ability}


def join(marked: list[tuple[str, bool]], dsl: str) -> list[tuple[str, bool]]:
    """Each text of two sentences, as one."""
    return token_copy.joined_runs(marked, (_EQUIP, _GRAVE)) if dsl_at_least(dsl, SINCE) else marked
