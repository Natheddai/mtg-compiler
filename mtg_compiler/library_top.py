"""The top card of your library, and hideaway (DSL 0.46; manifest `v06.wholeStatics`, `v06.abilityShapes`,
`v06.staticNodes`).

P207  You may look at the top card of your library any time.
P208  You may cast <type> spells [and <type> spells] from the top of your library.
P209  <costs>: Exile the top card of your library.
P210  Hideaway N.
P211  <costs>: You may play the exiled card without paying its mana cost if creatures you control have total power N or
      greater.
"""

from __future__ import annotations

import re

from . import batch14, mixed_mana, planeswalkers
from .search import Refused
from .version import dsl_at_least

SINCE = "0.46"
_LOOK = re.compile(r"You may look at the top card of your library any time\.")
_KIND = r"(?:artifact|creature|enchantment|instant|sorcery|planeswalker|colorless)"
_CAST = re.compile(rf"You may cast (?P<a>{_KIND}) spells(?: and (?P<b>{_KIND}) spells)? from the top of your library\.")
_EXILE = re.compile(r"(?P<costs>\{[^:\"]*): Exile the top card of your library\.")
HIDEAWAY = re.compile(r"Hideaway (?P<n>[1-9][0-9]*)\.?")
_PLAY = re.compile(r"(?P<costs>\{[^:\"]*): You may play the exiled card without paying its mana cost if creatures you "
                   r"control have total power (?P<n>[0-9]+) or greater\.")


def _costs(text: str, man: dict, dsl: str) -> list[dict] | Refused | None:
    """The costs before the colon; "Pay N life" is read here, the rest by `batch14.parse_costs`."""
    life = re.fullmatch(r"(?P<rest>.+), Pay (?P<n>[1-9][0-9]*) life", text)
    costs = batch14.parse_costs(life.group("rest") if life else text, man, dsl)
    if costs is None or isinstance(costs, Refused) or not life:
        return costs
    return costs + [{"cost": "payLife", "amount": int(life.group("n"))}]


def read(s: str, man: dict, dsl: str) -> dict | Refused | None:
    """One text of P207-P211 as {"ability": ...}, a refusal, or None."""
    if not dsl_at_least(dsl, SINCE):
        return None
    if _LOOK.fullmatch(s):
        return planeswalkers._static("seeTopCard", man, dsl, {})
    if m := _CAST.fullmatch(s):
        if "castFromTop" not in man.get("v06", {}).get("staticNodes", {}):
            return Refused("cast_from_top", "the pinned manifest cannot cast from the top of a library")
        rows = [{"colorless": True} if w == "colorless" else {"types": [w.capitalize()]}
                for w in m.group("a", "b") if w]
        spells = {"of": "spell", **({"anyOf": rows} if len(rows) > 1 else rows[0])}
        return {"ability": {"kind": "static", "static": "castFromTop", "players": "you", "spells": spells,
                            "duration": "whileSourceRemains"}}
    if m := HIDEAWAY.fullmatch(s):
        effects = mixed_mana.shape("hideaway", man, dsl, {"$n": int(m.group("n"))})
        if isinstance(effects, Refused):
            return effects
        return {"ability": {"kind": "triggered", "trigger": {"on": "entersBattlefield", "source": {"self": True}},
                            "effects": effects}}
    if m := _EXILE.fullmatch(s):
        costs = _costs(m.group("costs"), man, dsl)
        if costs is None or isinstance(costs, Refused):
            return costs
        if "you" not in man.get("v06", {}).get("activatedTargets", {}).get("exileTop", []):
            return Refused("exile_top", "the pinned manifest cannot exile your top card from an activated ability")
        return {"ability": {"kind": "activated", "costs": costs,
                            "effects": [{"node": "exileTop", "count": 1, "target": {"controller": "you", "of": "player"}}]}}
    if m := _PLAY.fullmatch(s):
        costs = _costs(m.group("costs"), man, dsl)
        if costs is None or isinstance(costs, Refused):
            return costs
        effects = mixed_mana.shape("playExiledIfTotalPower", man, dsl, {"$n": int(m.group("n"))})
        if isinstance(effects, Refused):
            return effects
        return {"ability": {"kind": "activated", "costs": costs, "effects": effects}}
    return None
