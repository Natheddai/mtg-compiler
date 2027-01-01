"""Refusals asked of a finished card, whichever reader read it. Called where a card the manifest takes is judged
(`tools/deck_report.py`, `intake_v06.py`)."""

from __future__ import annotations

from . import auras, written_out
from .search import Refused

_LEAVES = {"dies", "leavesBattlefield"}


def granted_farewell(node) -> Refused | None:
    """The named refusal `granted_leaves_trigger`: an ability given to a permanent that triggers when that permanent itself
    dies or leaves ("Enchanted creature has \"When this creature dies, draw a card.\""). 603.10a looks back to what it had,
    but the engine reads a permanent that leaves alone after the gift is gone, so it stays silent (review
    COMPILER-2027-01-01-e03ab32, engine 0.3.90). Delete this and O-40 when the pin has the repair."""
    if isinstance(node, list):
        return next((r for r in map(granted_farewell, node) if r), None)
    if not isinstance(node, dict):
        return None
    if "grantAbility" in (node.get("static"), node.get("node")):
        trigger = node.get("ability", {}).get("trigger", {})
        if trigger.get("source") == {"self": True} and _LEAVES & {trigger.get("on"), *trigger.get("orOn", [])}:
            return Refused("granted_leaves_trigger", "the engine misses a given ability that triggers when its own bearer dies or "
                                                     "leaves alone, review COMPILER-2027-01-01-e03ab32")
    return granted_farewell(list(node.values()))


def refusal(card: dict) -> Refused | None:
    """The first named refusal of a card, or None."""
    for ask in (granted_farewell, auras.wrong_host, written_out.asked):
        found = ask(card)
        if found is not None:
            return found
    return None
