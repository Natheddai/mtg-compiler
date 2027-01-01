"""Keywords the engine has no name for, written out as the ability the rules say they are (DSL 0.49).

  Cycling <mana>            702.29a  "<mana>, Discard this card: Draw a card.", from the hand
  <Type>cycling <mana>      702.29e  "<mana>, Discard this card: Search your library for a <type> card, reveal it, put it into
                                     your hand, then shuffle.", from the hand; <type> is a subtype or "basic land"
  Prowess                   702.108a "Whenever you cast a noncreature spell, this creature gets +1/+1 until end of turn."
  Exalted                   702.83a  "Whenever a creature you control attacks alone, that creature gets +1/+1 until end of turn."

Each instance is an ability of its own (702.108b, 702.83b). The sentence is read by the readers that exist, so nothing is
written twice. The card then no longer says that it has the keyword: right as long as no supported card asks, so a card that
asks ("When you cycle this card", "creature with exalted", a token with prowess) is refused (`asked`). `DESIGN_NOTE.md` has
the condition under which the engine needs the real keyword.
"""

from __future__ import annotations

import copy
import re
from functools import lru_cache

from .search import Refused
from .version import dsl_at_least

SINCE = "0.49"
_MANA = r"(?:\{(?:[0-9]+|[WUBRGC]|[WUBRG]/[WUBRG])\})+"     # mana costs only: "Cycling—Pay 2 life" is not read
_CYCLING = re.compile(rf"(?P<kind>basic land|[a-z]+)?cycling (?P<cost>{_MANA})", re.IGNORECASE)
_SENTENCES = {
    "prowess": "Whenever you cast a noncreature spell, ~ gets +1/+1 until end of turn.",
    "exalted": "Whenever a creature you control attacks alone, that creature gets +1/+1 until end of turn.",
}
_NAMED = re.compile(r"\b(?:cycle[sd]?|\w*cycling|prowess|exalted)\b", re.IGNORECASE)


def sentence(part: str) -> str | None:
    """One keyword of a keyword line -> the ability it stands for, as card text."""
    part = part.strip().rstrip(".")
    if part.lower() in _SENTENCES:
        return _SENTENCES[part.lower()]
    m = _CYCLING.fullmatch(part)
    if m is None:
        return None
    cost = f"{m['cost'].upper()}, Discard this card: "
    if not m["kind"]:
        return cost + "Draw a card."
    from . import events
    kind = m["kind"].lower()
    if kind != "basic land":
        kind = {s.lower(): s for s in events._manifest()["v06"]["subtypes"]}.get(kind)
    if kind is None:
        return None
    an = "an" if kind[0] in "AEIOU" else "a"
    return cost + f"Search your library for {an} {kind} card, reveal it, put it into your hand, then shuffle."


@lru_cache(maxsize=None)
def _read(text: str, dsl: str) -> dict | None:
    from .pattern_sentences import parse_sentences
    abilities, spell, residue, missing = parse_sentences([text], dsl)
    return abilities[0] if len(abilities) == 1 and spell is None and not residue and not missing else None


def ability(part: str, dsl: str | None) -> dict | None:
    """One keyword of a keyword line as its ability, or None."""
    if not dsl or not dsl_at_least(dsl, SINCE):
        return None
    text = sentence(part)
    got = _read(text, dsl) if text else None
    return copy.deepcopy(got)


def asked(card: dict) -> Refused | None:
    """The named refusal for a finished card whose text asks about one of these keywords anywhere but in a keyword line."""
    from .normalize import strip_reminder_text, substitute_tilde
    for face in (card, card.get("adventure") or {}, card.get("prepare") or {}):
        text = substitute_tilde(face.get("text", ""), face.get("name", card["name"]), "Legendary" in card.get("supertypes", []))
        for line in strip_reminder_text(text).split("\n"):
            rest = [p for p in line.split(", ") if sentence(p) is None]
            if _NAMED.search(", ".join(rest)):
                return Refused("keyword_written_out", "the card asks about cycling, prowess or exalted, which the engine only has "
                                                      "as a written out ability")
    return None
