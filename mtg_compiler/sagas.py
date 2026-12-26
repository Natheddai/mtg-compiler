"""Sagas, and the three chapter effects of Summon: Yojimbo (DSL 0.49; manifest `v06.sagas`, `v06.abilityShapes`,
engine `COMPILER_README.md` 0.3.81; CR 714).

P225  I — <effect> / II, III — <effect>: each chapter's effect is read as the effect of an upkeep trigger of the Saga
      (the manifest's `judgedAs`), so every effect a triggered ability can hold is one a chapter can hold.
P226  <head>, exile target artifact, enchantment, or tapped creature an opponent controls.
P227  <head>, until your next turn, creatures can't attack you unless their controller pays {N} for each of those
      creatures.
P228  <head>, create X Treasure tokens, where X is the number of opponents who control a creature with power N or
      greater.

The reminder text ("As this Saga enters ... Sacrifice after IV.") writes nothing: it comes with the subtype. One
chapter not read leaves the card out whole (C4). Refused by name: read ahead, lore counters, a number out of order,
a reminder that names another last chapter (`reminder_fault`); another face (`deck_report`).
"""

from __future__ import annotations

import copy
import re
from collections.abc import Callable

from . import mixed_mana
from .keywords import extract_keywords
from .normalize import split_sentences
from .search import Refused
from .version import dsl_at_least

SINCE = "0.49"
_ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7, "VIII": 8, "IX": 9, "X": 10}
_NUMERAL = r"(?:VIII|VII|III|II|IV|IX|VI|V|X|I)"
CHAPTER = re.compile(rf"(?P<numbers>{_NUMERAL}(?:, {_NUMERAL})*) — (?P<body>.+)")
_AFTER = re.compile(rf"Sacrifice after (?P<last>{_NUMERAL})\.")
_HEAD = r"(?P<head>(?:When|Whenever|At) [^,.]+), "
_EXILE = re.compile(_HEAD + r"exile target artifact, enchantment, or tapped creature an opponent controls\.")
_TAX = re.compile(_HEAD + r"until your next turn, creatures can't attack you unless their controller pays "
                  r"(?P<cost>(?:\{(?:[0-9]+|[WUBRGC])\})+) for each of those creatures\.")
_TREASURE = re.compile(_HEAD + r"create X Treasure tokens, where X is the number of opponents who control a creature "
                       r"with power (?P<power>[0-9]+) or greater\.")
_YOU = {"controller": "you", "of": "player"}
# Heads a chapter's effect is read under. The upkeep is what the manifest judges a chapter as; some readers only
# take an enters trigger, and the effect is the same.
_HEADS = (("At the beginning of your upkeep", "upkeep"), ("When ~ enters", "entersBattlefield"))


def read(s: str, man: dict, dsl: str, read_sentence: Callable[[str], dict]) -> dict | Refused | None:
    """One text of P226-P228 as {"ability": ...}, a refusal, or None."""
    if not dsl_at_least(dsl, SINCE):
        return None
    if m := _EXILE.fullmatch(s):
        effects = mixed_mana.shape("exileOpponentsArtifactEnchantmentOrTappedCreature", man, dsl, {})
    elif m := _TAX.fullmatch(s):
        effects = mixed_mana.shape("attackCostUntilYourNextTurn", man, dsl, {"$mana": m["cost"]})
    elif m := _TREASURE.fullmatch(s):
        rule = man.get("v06", {}).get("amount", {}).get("kinds", {}).get("opponentsWhoControl")
        if not rule or not dsl_at_least(dsl, str(rule.get("since", "99"))):
            return Refused("amount", "the pinned manifest cannot count opponents who control something")
        of = {"of": "permanent", "types": ["Creature"],
              "stats": [{"stat": "power", "op": ">=", "value": int(m["power"])}]}
        effects = [{"node": "createToken", "predefined": "Treasure",
                    "count": {"kind": "opponentsWhoControl", "of": of}, "target": dict(_YOU)}]
    else:
        return None
    if isinstance(effects, Refused):
        return effects
    # The head is read by the usual trigger readers, on a plain draw; its effect is then replaced.
    drawn = read_sentence(f"{m['head']}, draw a card.").get("ability") or {}
    if set(drawn) != {"kind", "trigger", "effects"} or drawn["kind"] != "triggered":
        return None
    return {"ability": {**drawn, "effects": effects}}


def _refusal(text: str, lines: list[str], construct: str, note: str) -> tuple:
    said = lines or [s for line in text.split("\n") for s in split_sentences(line)]
    return [], None, None, said, [{"construct": construct, "oraclePhrase": said[0] if said else text,
                                   "proposedNodeShape": {"note": note}}]


def _chapter_effects(body: str, dsl: str, parse_text: Callable) -> list[dict] | None:
    """The effects of one chapter, or None unless the whole body is the effect of one plain trigger."""
    if extract_keywords(split_sentences(body), dsl)[0]:
        return None
    for head, on in _HEADS:
        abilities, spell, modes, residue, missing = parse_text(f"{head}, {body[0].lower()}{body[1:]}", dsl)
        if residue or missing or spell is not None or modes is not None or len(abilities) != 1:
            continue
        ability = abilities[0]
        if set(ability) == {"kind", "trigger", "effects"} and ability["kind"] == "triggered" \
                and ability["trigger"]["on"] == on:
            return copy.deepcopy(ability["effects"])
    return None


def read_text(text: str, man: dict, dsl: str, parse_text: Callable) -> tuple | None:
    """A text with chapter lines as parse_text's five values, or None."""
    rule = man.get("v06", {}).get("sagas")
    if not dsl_at_least(dsl, SINCE) or not rule or not dsl_at_least(dsl, rule["since"]):
        return None
    lines = [line.strip() for line in (text or "").split("\n")]
    if not any(CHAPTER.fullmatch(line) for line in lines):
        return None
    if any(re.match(r"Read ahead\b", line) for line in lines):
        return _refusal(text, [], "saga_read_ahead", "read ahead is not supported")
    if re.search(r"\blore counter", text):
        return _refusal(text, [], "saga_lore", "a text that adds, removes or counts lore counters")
    chapters, rest, unread, number = [], [], [], rule["firstChapter"]
    for line in lines:
        m = CHAPTER.fullmatch(line)
        if not m:
            rest.append(line)
            continue
        numbers = [_ROMAN[n] for n in m["numbers"].split(", ")]
        if numbers != list(range(number, number + len(numbers))):
            return _refusal(text, [], "saga_order", "chapter numbers must run 1, 2, 3, ... without a gap")
        number += len(numbers)
        effects = _chapter_effects(m["body"], dsl, parse_text)
        if effects is None:
            unread.append(line)
        else:
            chapters.append({"kind": rule["kind"], "chapters": numbers, "effects": effects})
    abilities, spell, modes, residue, missing = parse_text("\n".join(rest), dsl)
    if unread or residue or missing or spell is not None or modes is not None:
        said = unread + residue
        missing = missing + [{"construct": "saga_chapter", "oraclePhrase": line,
                              "proposedNodeShape": {"note": "a chapter whose effect is not read"}} for line in unread]
        if not said and not missing:
            return _refusal(text, [], "saga_body", "a Saga with a text that is no permanent's ability")
        return [], None, None, said, missing
    return chapters + abilities, None, None, [], []


def other_lines(oracle_text: str) -> str:
    """The text without its chapter lines: where a card's own keywords stand."""
    return "\n".join(line for line in oracle_text.split("\n") if not CHAPTER.fullmatch(line.strip()))


def has_chapters(card: dict) -> bool:
    return any(a.get("kind") == "chapter" for a in card.get("abilities", []))


def reminder_fault(raw_text: str, abilities: list[dict]) -> str | None:
    """"Sacrifice after IV" names the last chapter, or the card is refused."""
    numbers = [n for a in abilities if a.get("kind") == "chapter" for n in a["chapters"]]
    if not numbers:
        return None
    m = _AFTER.search(raw_text or "")
    if m and _ROMAN[m["last"]] != max(numbers):
        return f"saga: the reminder text sacrifices after {m['last']}, not after the last chapter"
    return None
