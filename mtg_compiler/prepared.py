"""Cards with a prepare spell (DSL 0.49; manifest `v06.prepare`, `v06.conditionShapes`, `v06.abilityShapes`,
engine `COMPILER_README.md` 0.3.82; CR 723).

P229  <head>, [if there are N or more [artifact and/or] creature cards in your graveyard,] this creature becomes
      prepared.
P230  Exile target [artifact or] creature card from your graveyard. Create a token that's a copy of it.

Refused by name: "enters prepared", "becomes unprepared" and every other condition stay unread (C4).
"""

from __future__ import annotations

import re
from collections.abc import Callable

from . import mixed_mana, token_copy
from .search import Refused
from .version import dsl_at_least

SINCE = "0.49"
_NUMBERS = {w: i for i, w in enumerate(
    ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"), 1)}
_TYPES = r"(?:artifact and/or creature|artifact or creature|artifact|creature)"
_PREPARED = re.compile(
    r"(?P<head>(?:When|Whenever|At) [^,.]+), (?P<if>if there are (?P<n>[a-z]+) or more (?:(?P<of>" + _TYPES
    + r") )?cards in your graveyard, )?(?:~|this creature) becomes prepared\.")
_COPY = re.compile(r"Exile target (?P<of>" + _TYPES + r") card from your graveyard\. Create a token that's a copy "
                   r"of it\.")


def _types(words: str) -> list[str]:
    return [w.capitalize() for w in ("artifact", "creature") if w in words.split()]


def read(s: str, man: dict, dsl: str, read_sentence: Callable[[str], dict]) -> dict | Refused | None:
    """One text of P229-P230 as {"ability": ...} or {"spell": ...}, a refusal, or None."""
    if not dsl_at_least(dsl, SINCE):
        return None
    if m := _PREPARED.fullmatch(s):
        return _prepared(m, man, dsl, read_sentence)
    if m := _COPY.fullmatch(s):
        if "and/or" in m["of"]:
            return None
        types = _types(m["of"])
        target = {"of": "card", "zone": "graveyard", "mode": "target", "controller": "you",
                  "types" if len(types) == 1 else "anyTypes": types}
        effects = mixed_mana.shape("exileCardThenCopy", man, dsl, {"$permanentCardInGraveyard": target})
        if isinstance(effects, Refused):
            return effects
        row = next(r for r in man["v06"]["abilityShapes"]["shapes"] if r["name"] == "exileCardThenCopy")
        return {"spell": {"targets": row["targets"], "effects": effects}}
    return None


def _prepared(m: re.Match, man: dict, dsl: str, read_sentence: Callable[[str], dict]) -> dict | Refused | None:
    effects = mixed_mana.shape("becomePrepared", man, dsl, {})
    if isinstance(effects, Refused):
        return effects
    drawn = read_sentence(f"{m['head']}, draw a card.").get("ability") or {}
    if set(drawn) != {"kind", "trigger", "effects"} or drawn["kind"] != "triggered":
        return None
    ability = {**drawn, "effects": effects}
    if m["if"]:
        spec = man.get("v06", {}).get("conditionShapes", {}).get("graveyardCount")
        count = _NUMBERS.get(m["n"])
        if not spec or count is None or (m["of"] and m["of"] == "artifact or creature"):
            return None
        selector = dict(spec["selector"])
        if m["of"]:
            types = _types(m["of"].replace("and/or", "and"))
            selector["types" if len(types) == 1 else "anyTypes"] = types
        ability["interveningIf"] = {"condition": "graveyardCount", "selector": selector, "atLeast": count}
    return {"ability": ability}


def join(marked: list[tuple[str, bool]], dsl: str) -> list[tuple[str, bool]]:
    """The exile and the token that copies it, as one text."""
    return token_copy.joined_runs(marked, (_COPY,)) if dsl_at_least(dsl, SINCE) else marked
