"""Spells whose number is the X paid in their cost (DSL 0.43; manifest `v06.xAmounts`).

P165  ~ deals X damage to each creature without flying[ and each planeswalker].
P166  Destroy up to X target artifacts and/or enchantments.
P167  Target creature you control gets +X/+X and <...> until end of turn.
P168  Reveal the top X plus one cards ... a creature card and/or a land card ... If X is 5 or more, instead ...

`compile_card` refuses any of these on a card whose mana cost has no {X} (107.3).
"""

from __future__ import annotations

import re

from .search import Refused
from .version import dsl_at_least

_X = {"kind": "x"}
_SWEEP = re.compile(r"~ deals X damage to each creature without flying(?P<pw> and each planeswalker)?\.")
_SMASH = "Destroy up to X target artifacts and/or enchantments."
_PUMP = re.compile(r"(?P<head>Target creature you control gets )\+X/\+X(?P<tail> and gains [a-z ,]+ until end of turn\.)")
_TWILIGHT = [
    "Reveal the top X plus one cards of your library.",
    "Choose a creature card and/or a land card from among them.",
    "Put those cards into your hand and the rest on the bottom of your library in a random order.",
    "If X is 5 or more, instead put the chosen cards onto the battlefield or into your hand and the rest on the bottom of "
    "your library in a random order.",
]


def _x_spec(man: dict, dsl: str) -> Refused | None:
    spec = man.get("v06", {}).get("xAmounts")
    if not spec or not dsl_at_least(dsl, str(spec.get("since", "99"))):
        return Refused("variable_x", "the pinned manifest has no {X} amounts at this stamp")
    return None


def spell_body(text: str, man: dict, dsl: str, parse) -> dict | Refused | None:
    """One of these texts as {targets, effects}; None for any other."""
    s = " ".join(text.split())
    body = None
    if m := _SWEEP.fullmatch(s):
        creature = {"types": ["Creature"], "notKeywords": ["flying"]}
        if m.group("pw"):
            target = {"of": "permanent", "mode": "each", "anyOf": [creature, {"types": ["Planeswalker"]}]}
        else:
            target = {"of": "permanent", "mode": "each", **creature}
        body = {"targets": "none", "effects": [{"node": "damage", "amount": dict(_X), "target": target}]}
    elif s == _SMASH:
        target = {"of": "permanent", "mode": "target", "anyTypes": ["Artifact", "Enchantment"],
                  "quantity": {"kind": "upTo", "n": dict(_X)}}
        body = {"targets": "targetArtifactOrEnchantment", "effects": [{"node": "destroy", "target": target}]}
    elif m := _PUMP.fullmatch(s):
        _a, spell, _m, residue, missing = parse(f"{m.group('head')}+1/+1{m.group('tail')}", dsl)
        if residue or missing or not spell:
            return None
        effects = [dict(e, power=dict(_X), toughness=dict(_X)) if e["node"] == "pump" else e for e in spell["effects"]]
        body = {**spell, "effects": effects}
    elif _is_twilight(s):
        body = {"targets": "none", "effects": [{
            "node": "lookTop", "count": {"kind": "x", "plus": 1}, "reveal": True,
            "take": {"each": [{"of": "card", "types": ["Creature"]}, {"of": "card", "types": ["Land"]}], "atLeast": 1},
            "destination": "hand",
            "alternative": {"destination": "battlefield",
                            "if": {"condition": "compare", "left": dict(_X), "op": "atLeast", "right": 5}},
            "rest": "bottomRandom"}]}
    if body is None:
        return None
    return _x_spec(man, dsl) or body


def _is_twilight(s: str) -> bool:
    return s == " ".join(_TWILIGHT)


def join(marked: list[tuple[str, bool]]) -> list[tuple[str, bool]]:
    """The four sentences of P168 as one text."""
    texts = [s for s, _ in marked]
    for i in range(len(texts) - 3):
        if texts[i:i + 4] == _TWILIGHT:
            return marked[:i] + [(" ".join(_TWILIGHT), False)] + marked[i + 4:]
    return marked


def amounts_without_cost(card: dict) -> bool:
    """True when an amount on the card is X and nothing on it pays an X."""
    def has_x(node) -> bool:
        if isinstance(node, dict):
            return node.get("kind") == "x" or any(has_x(v) for v in node.values())
        return isinstance(node, list) and any(has_x(v) for v in node)

    def pays_own(a: dict) -> bool:
        """DSL 0.45: X is chosen by the counters removed, or paid as the trigger resolves (107.3f)."""
        return any(c.get("cost") == "removeCounters" and has_x(c.get("count")) for c in a.get("costs", [])) or any(
            e.get("node") == "pay" and "{X}" in e.get("mana", "") for e in a.get("effects", []))

    rest = [a for a in card.get("abilities", []) if not pays_own(a)]
    return "{X}" not in card.get("manaCost", "") and has_x([card.get("spell"), rest])
