"""Copies on the stack and new targets (DSL 0.48; manifest `v06.abilityShapes`, engine `COMPILER_README.md` 0.3.79).

P220  <costs>: Copy target triggered ability you control. You may choose new targets for the copy.
P221  You may choose new targets for target spell or ability.
P222  Choose target spell or ability with one or more targets. Roll a dN and add the greatest power among creatures
      you control. A—B | You may choose new targets for that spell or ability. C+ | (the same) Then copy it. You may
      choose new targets for the copy.

The sides of the die and the bounds of the rows come from the text. Any other wording stays unread (C4).
"""

from __future__ import annotations

import re
from typing import Callable

from . import mixed_mana
from .search import Refused
from .version import dsl_at_least

SINCE = "0.48"
_NEW = r"You may choose new targets for "
_COPY_ABILITY = re.compile(r"(?P<costs>[^:\"]+): Copy target triggered ability you control\. " + _NEW + r"the copy\.")
_RETARGET = re.compile(_NEW + r"target spell or ability\.")
_ROLL = re.compile(r"Choose target spell or ability with one or more targets\. Roll a d(?P<sides>[0-9]+) and add the "
                   r"greatest power among creatures you control\. (?P<low>[0-9]+)[—–-](?P<high>[0-9]+) \| " + _NEW
                   + r"that spell or ability\. (?P<top>[0-9]+)\+ \| " + _NEW + r"that spell or ability\. Then copy it\. "
                   + _NEW + r"the copy\.")
_TARGET = {"mode": "target", "of": "spellOrAbility", "withTargets": True}


def read(s: str, man: dict, dsl: str, parse_costs: Callable) -> dict | Refused | None:
    """One text of P220-P222 as {"ability": ...} or {"spell": ...}, a refusal, or None."""
    if not dsl_at_least(dsl, SINCE):
        return None
    if m := _COPY_ABILITY.fullmatch(s):
        costs = parse_costs(m["costs"], man, dsl)
        if costs is None or isinstance(costs, Refused):
            return costs
        effects = mixed_mana.shape("copyTriggeredAbility", man, dsl, {})
        if isinstance(effects, Refused):
            return effects
        return {"ability": {"kind": "activated", "costs": costs, "effects": effects}}
    if _RETARGET.fullmatch(s):
        return _spell("chooseNewTargets", man, dsl, {})
    if m := _ROLL.fullmatch(s):
        low, high, top = int(m["low"]), int(m["high"]), int(m["top"])
        if not (1 <= low <= high < top):
            return Refused("dice_result", "result rows out of order or overlapping")
        change = {"node": "chooseNewTargets", "target": _TARGET}
        rows = [{"min": low, "max": high, "effects": [change]},
                {"min": top, "effects": [change, {"node": "copySpell", "newTargets": "choose", "target": _TARGET}]}]
        return _spell("rollForNewTargets", man, dsl, {"$die": int(m["sides"]), "$retargetRows": rows})
    return None


def _spell(name: str, man: dict, dsl: str, values: dict) -> dict | Refused:
    effects = mixed_mana.shape(name, man, dsl, values)
    if isinstance(effects, Refused):
        return effects
    row = next(r for r in man["v06"]["abilityShapes"]["shapes"] if r["name"] == name)
    return {"spell": {"targets": row["targets"], "effects": effects}}


def join(marked: list[tuple[str, bool]], dsl: str) -> list[tuple[str, bool]]:
    """Each text of several sentences, as one."""
    if not dsl_at_least(dsl, SINCE):
        return marked
    out: list[tuple[str, bool]] = []
    i = 0
    while i < len(marked):
        for n in range(min(6, len(marked) - i), 1, -1):
            text = " ".join(" ".join(s.split()) for s, _ in marked[i:i + n])
            if _COPY_ABILITY.fullmatch(text) or _ROLL.fullmatch(text):
                out.append((text, marked[i][1]))
                i += n
                break
        else:
            out.append(marked[i])
            i += 1
    return out
