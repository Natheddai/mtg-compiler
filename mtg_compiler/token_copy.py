"""Tokens that are copies of a permanent, and no legend rule for some permanents (DSL 0.45; manifest
`v06.abilityShapes`, names starting `copyToken` and `payCopyToken`, and `v06.legendRuleAffected`).

P188  At the beginning of combat on your turn, create a token that's a copy of equipped creature, except the token isn't
      legendary. That token gains haste.
P189  Whenever another nontoken legendary permanent you control enters, you may pay <mana>. If you do, create a token
      that's a copy of it. That token gains haste. Sacrifice it at the beginning of the next end step.
P190  The "legend rule" doesn't apply to tokens you control.
"""

from __future__ import annotations

import re

from . import mixed_mana
from .search import Refused
from .version import dsl_at_least

SINCE = "0.45"
_HOST = re.compile(r"At the beginning of combat on your turn, create a token that's a copy of equipped creature, except "
                   r"the token isn't legendary\. That token gains haste\.")
_ENTERING = re.compile(r"Whenever another nontoken legendary permanent you control enters, you may pay "
                       r"(?P<mana>(?:\{(?:[0-9]+|[WUBRGC])\})+)\. If you do, create a token that's a copy of it\. That "
                       r"token gains haste\. Sacrifice it at the beginning of the next end step\.")
_LEGEND = re.compile(r"The \"legend rule\" doesn't apply to tokens you control\.")


def read(s: str, man: dict, dsl: str) -> dict | Refused | None:
    """One text of P188-P190 as {"ability": ...}, a refusal, or None."""
    if not dsl_at_least(dsl, SINCE):
        return None
    if _LEGEND.fullmatch(s):
        table = man.get("v06", {}).get("legendRuleAffected")
        if table is None or not dsl_at_least(dsl, table["since"]):
            return Refused("legend_rule", "the pinned manifest cannot switch the legend rule off")
        return {"ability": {"kind": "static", "static": "noLegendRule", "duration": "whileSourceRemains",
                            "affected": {"of": "permanent", "mode": "each", "controller": "you", "token": True}}}
    if _HOST.fullmatch(s):
        trigger = {"on": "beginningOfCombat", "source": {"controller": "you", "of": "any"}}
        effects = mixed_mana.shape("copyTokenNotLegendaryGains", man, dsl,
                                   {"$copied": {"of": "permanent", "relation": "host"}, "$keywords": ["haste"]})
    elif m := _ENTERING.fullmatch(s):
        trigger = {"on": "entersBattlefield", "source": {"of": "permanent", "controller": "you", "other": True,
                                                         "supertypes": ["Legendary"], "token": False}}
        effects = mixed_mana.shape("payCopyTokenGainsNextEndStep", man, dsl,
                                   {"$mana": m.group("mana"), "$copied": {"of": "permanent", "ref": "triggerObject"},
                                    "$keywords": ["haste"], "$leaves": "sacrifice"})
    else:
        return None
    if isinstance(effects, Refused):
        return effects
    return {"ability": {"kind": "triggered", "trigger": trigger, "effects": effects}}


_JOINED = (_HOST, _ENTERING)


def join(marked: list[tuple[str, bool]], dsl: str) -> list[tuple[str, bool]]:
    """The token and what happens to it, as one text (longest run first)."""
    if not dsl_at_least(dsl, SINCE):
        return marked
    return joined_runs(marked, _JOINED)


def joined_runs(marked: list[tuple[str, bool]], patterns) -> list[tuple[str, bool]]:
    """Each run of sentences that one of `patterns` reads whole, as one sentence."""
    out: list[tuple[str, bool]] = []
    i = 0
    while i < len(marked):
        for n in range(min(5, len(marked) - i), 1, -1):
            text = " ".join(" ".join(s.split()) for s, _ in marked[i:i + n])
            if any(rx.fullmatch(text) for rx in patterns):
                out.append((text, marked[i][1]))
                i += n
                break
        else:
            out.append(marked[i])
            i += 1
    return out
