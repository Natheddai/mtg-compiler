"""Activation costs that take something of your choice, or exile the source (ruling COMPILER-2027-01-01-costs-and-triggers 2).

  Sacrifice a|an <phrase>          sacrifice, one permanent you control (701.21a); it may be the source itself
  Sacrifice two|three|... <phrase> the same with `count`
  Discard a card | two|... cards   discard, your choice of card
  Exile ~ | this <permanent>       exile the source, from the battlefield

`joined_parts._Reader.cost` joins them with the costs the other readers know, in printed order. A phrase is a card type, a
subtype, both, or "permanent", and nothing else: "another", a token, a colour, "or", "at random", a described card to discard
and a card in the graveyard are unread (C4). What the engine takes of it is `ManifestOracle`'s question."""

from __future__ import annotations

import re

from . import object_phrases

_MANY = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
_SACRIFICE = re.compile(r"Sacrifice (?P<n>an?|" + "|".join(_MANY) + r") (?P<np>[A-Za-z' -]+)", re.IGNORECASE)
_DISCARD = re.compile(r"Discard (?:a card|(?P<n>" + "|".join(_MANY) + r") cards)", re.IGNORECASE)
_EXILE = re.compile(r"Exile (?:~|this (?:creature|artifact|enchantment|land|Aura|Equipment|Vehicle))", re.IGNORECASE)


def read(part: str, man: dict) -> dict | None:
    """One cost of these kinds, or None."""
    if _EXILE.fullmatch(part):
        return {"cost": "exile", "selector": {"self": True}}
    m = _DISCARD.fullmatch(part)
    if m:
        return {"cost": "discard", "count": _MANY[m["n"].lower()] if m["n"] else 1}
    m = _SACRIFICE.fullmatch(part)
    if not m or re.search(r"\bcards?\b", m["np"]):
        return None
    many = _MANY.get(m["n"].lower())
    selector = object_phrases.describe(m["np"], {"of": "permanent", "controller": "you"}, man, "bare" if many else None)
    if selector is None or selector["controller"] != "you" or not set(selector) <= {"of", "controller", "types", "subtypes"}:
        return None
    return {"cost": "sacrifice", "selector": selector, **({"count": many} if many else {})}


def split(costs: str, man: dict) -> tuple[list[tuple[int, dict]], list[str]]:
    """A cost list -> (the costs read here with their places, the other parts in order)."""
    mine, rest = [], []
    for i, part in enumerate(costs.split(", ")):
        cost = read(part, man)
        if cost is None:
            rest.append(part)
        else:
            mine.append((i, cost))
    return mine, rest


def takes_an_object(costs: list[dict]) -> bool:
    """A permanent other than the source is paid, so "it" in the effect could mean that one."""
    return any(c["cost"] == "sacrifice" and c["selector"] != {"self": True} for c in costs)
