"""Creatures that must attack, and Chaos Dragon's roll (DSL 0.49; manifest `v06.wholeStatics`, `v06.abilityShapes`,
engine `COMPILER_README.md` 0.3.80).

P223  This creature attacks each combat if able.
P224  At the beginning of combat on your turn, each player rolls a dN. If one or more opponents had the highest
      result, this creature can't attack those players or planeswalkers they control this combat.

Only these words, about the card itself. Another creature or a group, "each turn", "unless" and "as long as" stay
unread (C4).
"""

from __future__ import annotations

import copy
import re

from . import mixed_mana
from .search import Refused
from .version import dsl_at_least

SINCE = "0.49"
_MUST = re.compile(r"(?:~|[Tt]his creature) attacks each combat if able\.")
_ROLL = re.compile(r"At the beginning of combat on your turn, each player rolls a d(?P<sides>[0-9]+)\. If one or more "
                   r"opponents had the highest result, (?:~|this creature) can't attack those players or planeswalkers "
                   r"they control this combat\.")


def read(s: str, man: dict, dsl: str) -> dict | Refused | None:
    """One text of P223-P224 as {"ability": ...}, a refusal, or None."""
    if not dsl_at_least(dsl, SINCE):
        return None
    if _MUST.fullmatch(s):
        whole = man.get("v06", {}).get("wholeStatics", {})
        form = whole.get("forms", {}).get("attacksIfAble")
        since = whole.get("laterSince", {}).get("attacksIfAble")
        if form is None or since is None or not dsl_at_least(dsl, since):
            return Refused("static_effect", "the pinned manifest has no static attacksIfAble at this stamp")
        return {"ability": copy.deepcopy(form)}
    if m := _ROLL.fullmatch(s):
        sides = int(m["sides"])
        if sides < 2:
            return Refused("dice_result", "a die has two sides or more")
        effects = mixed_mana.shape("rollToBarAttacks", man, dsl, {"$die": sides})
        if isinstance(effects, Refused):
            return effects
        return {"ability": {"kind": "triggered",
                            "trigger": {"on": "beginningOfCombat", "source": {"controller": "you", "of": "any"}},
                            "effects": effects}}
    return None


def join(marked: list[tuple[str, bool]], dsl: str) -> list[tuple[str, bool]]:
    """The roll and what it bars, as one text."""
    if not dsl_at_least(dsl, SINCE):
        return marked
    from .token_copy import joined_runs
    return joined_runs(marked, (_ROLL,))
