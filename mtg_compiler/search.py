"""Library searches: Oracle "Search your library for ..." -> the DSL 0.15 `search` effect.

Ruling COMPILER-2026-11-27-b0e43da item 2, engine 0.3.16 (`schema/COMPILER_README.md`, "Node `search`"). One
grammar reads the clause after "Search your library for"; the callers (patterns P049-P051) wrap the result
as a spell, an activated ability or an "enters" trigger. The grammar is the general wording, not a card:

    <quantity> <filter> card[s][, reveal <ref>] then one of
      , put <ref> <destination>[ and the other <destination>], then shuffle
      , exile <ref>, then shuffle
      , then shuffle and put <ref> on top[ of your library][ in any order]

Words that name something are read from the vendored manifest (C3): the card types, the supertypes and the
subtype table. Anything else in the filter ("with mana value ...", "named ...", "another player's library")
builds nothing (C4); the sentence stays residue.

Refused with a reason, not residue-by-accident, only where the pinned manifest says so (C3): when it declares
`v06.searchLimits.maxBattlefieldCards`, a search that can put more cards onto the battlefield than that (`count`
> limit, "any number" to the battlefield, or two battlefield destinations) is not emitted. A manifest with no
such limit (0.3.18: simultaneous entry works) refuses nothing; the same code refuses again if a pin declares it.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .version import ENGINE_VERSION

_ROOT = Path(__file__).resolve().parents[1]

_COUNTS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}

# The grammar as one regex, so a sentence it does not read never reaches a builder (the C8 audit).
_REF = r"(?:it|that card|them|those cards)"
_DEST = r"(?:onto the battlefield(?: tapped)?|into your (?:hand|graveyard))"
_QTY = r"(?P<qty>an?|one|two|three|four|five|six|up to (?:one|two|three|four|five|six)|any number of)"
_FILTER = r"(?: (?P<filter>[A-Za-z][A-Za-z' -]*?))?"
CLAUSE = (
    rf"{_QTY}{_FILTER} cards?"
    rf"(?:, reveal (?P<reveal>{_REF}))?"
    rf"(?:"
    rf", put (?P<put>{_REF}|one) (?P<d1>{_DEST})(?: and the other (?P<d2>{_DEST}))?, then shuffle"
    rf"|, exile (?P<exile>{_REF}), then shuffle"
    rf"|, then shuffle and put (?P<top>{_REF}) on top(?: of your library)?(?: in any order)?"
    rf")")

_SINGULAR = {"it", "that card"}
_PLURAL = {"them", "those cards"}
_DESTINATION = {"onto the battlefield": "battlefield", "onto the battlefield tapped": "battlefieldTapped",
                "into your hand": "hand", "into your graveyard": "graveyard"}


@dataclass(frozen=True)
class Refused:
    """The clause is read in full, and the compiler will not emit it (named reason, C4)."""
    construct: str
    reason: str


@lru_cache(maxsize=1)
def _vocabulary() -> tuple[dict[str, str], dict[str, str], frozenset[str]]:
    """(card types by lower-case word, supertypes by lower-case word, subtype table) from the pinned manifest."""
    v06 = json.loads((_ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))["v06"]
    fields = v06["selector"]["fields"]
    return ({t.lower(): t for t in fields["types"]["values"]},
            {t.lower(): t for t in fields["supertypes"]["values"]},
            frozenset(v06["subtypes"]))


def battlefield_limit() -> int | None:
    """`v06.searchLimits.maxBattlefieldCards` of the pinned manifest, or None when it declares no limit."""
    v06 = json.loads((_ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))["v06"]
    return (v06.get("searchLimits") or {}).get("maxBattlefieldCards")


def _over_limit(cards: int | None) -> bool:
    """Can a search put `cards` cards (None = any number) onto the battlefield past the manifest's limit?"""
    limit = battlefield_limit()
    return limit is not None and (cards is None or cards > limit)


def parse_filter(text: str | None) -> dict | None:
    """The filter words of "a <filter> card" -> a `search`-position selector, or None when any word is unread.

    Leading modifiers: a supertype ("basic", "legendary") or "non<type>". Then either card types (one: `types`,
    several joined by "or": `anyTypes`), or subtypes (one: `subtypes`, several: `anySubtypes`), or subtypes
    followed by one card type ("Elf creature"). Nothing is guessed: a mix this does not name builds nothing."""
    types, supers, subs = _vocabulary()
    sel: dict = {"of": "card"}
    if not text:
        return sel
    words = text.split(" ")
    supertypes: list[str] = []
    not_types: list[str] = []
    while words and (words[0].lower() in supers or words[0].lower().startswith("non")):
        w = words.pop(0).lower()
        if w in supers:
            supertypes.append(supers[w])
        elif w[3:] in types:
            not_types.append(types[w[3:]])
        else:
            return None
    rest = " ".join(words)
    parts = rest.split(" or ") if rest else []
    if not parts:
        if not not_types or supertypes:
            return None                                   # "basic card": nothing the engine names
    elif all(p in types for p in parts):
        kinds = [types[p] for p in parts]
        sel["types" if len(kinds) == 1 else "anyTypes"] = kinds
    elif all(p in subs for p in parts):
        sel["subtypes" if len(parts) == 1 else "anySubtypes"] = parts
    else:
        m = re.fullmatch(r"(.+) ([a-z]+)", rest)
        if not m or m.group(2) not in types:
            return None
        names = m.group(1).split(" or ")
        if not all(n in subs for n in names):
            return None
        sel["subtypes" if len(names) == 1 else "anySubtypes"] = names
        sel["types"] = [types[m.group(2)]]
    if supertypes:
        if "anyTypes" in sel or "anySubtypes" in sel:
            return None                                   # "legendary artifact or creature": which does it bind?
        sel["supertypes"] = supertypes
    if not_types:
        sel["notTypes"] = not_types
    return sel


def build_search(m: re.Match, read_filter=None) -> dict | Refused | None:
    """The `search` effect for a CLAUSE match (named groups of CLAUSE), a `Refused`, or None when unread."""
    qty = m.group("qty").lower()
    effect: dict = {"node": "search"}
    flt = (read_filter or parse_filter)(m.group("filter"))
    if flt is None:
        return None
    effect["filter"] = flt
    if qty == "any number of":
        n, many = 1, True
        effect["anyNumber"] = True
    elif qty.startswith("up to "):
        n = _COUNTS[qty[6:]]
        many = n > 1
        effect["count"] = n
        effect["upTo"] = True
    else:
        n = _COUNTS[qty]
        many = n > 1
        if n > 1:
            effect["count"] = n

    def agrees(ref: str) -> bool:
        return ref in (_PLURAL if many else _SINGULAR)

    if m.group("reveal"):
        if not agrees(m.group("reveal")):
            return None
        effect["reveal"] = True

    if m.group("top"):
        if not agrees(m.group("top")):
            return None
        effect["destination"] = "libraryTop"
        effect["shuffle"] = "beforePlacing"
        return effect
    if m.group("exile"):
        if not agrees(m.group("exile")):
            return None
        effect["destination"] = "exile"
        effect["shuffle"] = "after"
        return effect

    put, d1, d2 = m.group("put"), m.group("d1"), m.group("d2")
    effect["shuffle"] = "after"
    if d2:                                                # "put one onto X and the other into Y": two found cards
        if put != "one" or not many or n != 2 or "anyNumber" in effect:
            return None
        dests = [_DESTINATION[d1], _DESTINATION[d2]]
        if all(d.startswith("battlefield") for d in dests) and _over_limit(2):
            return Refused("search_multiple_battlefield",
                           "two cards onto the battlefield: the pinned manifest limits a search to fewer")
        effect["destinations"] = dests
        return effect
    if put == "one" or not agrees(put):
        return None
    dest = _DESTINATION[d1]
    if dest.startswith("battlefield") and many and _over_limit(None if "anyNumber" in effect else n):
        return Refused("search_multiple_battlefield",
                       "more cards onto the battlefield than the pinned manifest allows a search")
    effect["destination"] = dest
    return effect
