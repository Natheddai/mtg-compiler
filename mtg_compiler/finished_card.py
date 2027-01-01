"""Refusals asked of a finished card, whichever reader read it. Called where a card the manifest takes is judged
(`tools/deck_report.py`, `intake_v06.py`)."""

from __future__ import annotations

from . import activated_extras, auras, written_out
from .search import Refused


def refusal(card: dict) -> Refused | None:
    """The first named refusal of a card, or None."""
    for ask in (activated_extras.unoffered_target, auras.wrong_host, written_out.asked):
        found = ask(card)
        if found is not None:
            return found
    return None
