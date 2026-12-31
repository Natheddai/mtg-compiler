"""Pattern parser, one part: activation costs. See `patterns.py`."""

from __future__ import annotations

import re


# Activation cost list "<cost>[, <cost>]*" for P041+ (0.12, ruling 2026-11-27-a81c4fc item 2): one mana
# cost, {T}, paying life (0.15 search fetch lands) and sacrificing the source itself, each at most once. Anything else -> None -> residue (C4).
_MANA_COST_RE = re.compile(r"(?:\{(?:[0-9]+|[WUBRGC])\})+", re.IGNORECASE)
_SACRIFICE_SELF_RE = re.compile(r"Sacrifice (?:~|this (?:artifact|creature|enchantment|land|Equipment))", re.IGNORECASE)
_PAY_LIFE_RE = re.compile(r"Pay ([1-9][0-9]*) life", re.IGNORECASE)


# The cost prefix a P041+ regex captures: only cost-shaped parts, so a trigger ("When ...: ") never matches.
_COST_PART = r'(?:(?:\{(?:[0-9]+|[WUBRGCT])\})+|Sacrifice [^,:"]+|Pay [1-9][0-9]* life)'
_COSTS = rf"({_COST_PART}(?:, {_COST_PART})*)"


def parse_activation_costs(text: str) -> list[dict] | None:
    costs: list[dict] = []
    for part in text.split(", "):
        if part.upper() == "{T}":
            cost = {"cost": "tap"}
        elif _SACRIFICE_SELF_RE.fullmatch(part):
            cost = {"cost": "sacrifice", "selector": {"self": True}}
        elif _PAY_LIFE_RE.fullmatch(part):
            cost = {"cost": "payLife", "amount": int(_PAY_LIFE_RE.fullmatch(part).group(1))}
        elif _MANA_COST_RE.fullmatch(part):
            cost = {"cost": "mana", "amount": part.upper()}
        else:
            return None
        if any(c["cost"] == cost["cost"] for c in costs):
            return None
        costs.append(cost)
    return costs
