"""Refusals asked of a finished card, whichever reader read it. Called where a card the manifest takes is judged
(`tools/deck_report.py`, `intake_v06.py`)."""

from __future__ import annotations

from . import auras, written_out
from .search import Refused


def _others(card: dict) -> Refused | None:
    """"Zombies you control get +2/+1. Other creatures you control get +1/+1": other than the permanents the effect before
    named, not other than the source, which is all the engine's `other` can say (`v06.describedGroups.otherIn`)."""
    for part in (card.get("spell"), *(card.get("abilities") or []), *(card.get("modes") or [])):
        named = False
        for effect in (part or {}).get("effects") or []:
            target = effect.get("target")
            if not isinstance(target, dict) or target.get("of") in ("player", "card", "spell") or target.get("self"):
                continue
            if named and target.get("mode") == "each" and target.get("other"):
                return Refused("other_than_named", "\"other\" after an effect on other permanents means other than those")
            named = named or not target.get("other")     # the same "other creatures" twice is one group
    return None


def refusal(card: dict) -> Refused | None:
    """The first named refusal of a card, or None."""
    for ask in (auras.wrong_host, written_out.asked, _others):
        found = ask(card)
        if found is not None:
            return found
    return None
