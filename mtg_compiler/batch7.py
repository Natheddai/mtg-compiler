"""Card batch 7 (ruling COMPILER-2026-12-19-long-tail-ordering): the phrases that finish the most cards among those the pinned
engine (0.3.51, DSL v0.35) already accepts. Everything here is read only at DSL 0.35 or later (I13); the manifest decides
what is emitted (C3) and the oracle judges the finished card (C4).

  P105  "~ enters tapped." (not a land: P029 reads that) -> the card field `entersTapped: true` (manifest `cardFields`); the ability list carries
                                         the marker `_entersTapped` to `pipeline.build_card_dsl`, like P053's self modifier.
                                         "enters tapped unless ..." and "enters tapped and ..." are other sentences, unread.
  second effect "<A>. ~ deals N damage to you."  -> the second effect of the activated ability before it on its line
                                         (a painland: `activated_extras.second_effect_refusal` gates it, `damage` on `you`).
Also in this batch (not in this file): signed and joined pumps in `batch6._grant_or_pump`; the host's own pump or keyword grant
and an activated "deals N damage to any target[ and N damage to you]" in `batch6._clause`; a one-sentence trigger of two or
more clauses in `batch6.read` (with the M08 exception for "..., then discard a card"); the keyword lines in `keywords.py`
(`shroud`, `~ can't block`, `~ can't attack`, `~ can't attack or block`); the ability words dropped in front of a trigger
(`strip_ability_words`, below).
"""

from __future__ import annotations

import re

from .version import dsl_at_least

SINCE = "0.35"
ENTERS_TAPPED_ID = "P105_enters_tapped"
ENTERS_TAPPED_MARKER = "_entersTapped"
SELF = r"(?:~|[Tt]his (?:creature|land|artifact|enchantment|Equipment|Vehicle|Aura|Saga|permanent))"
# A land is read by P029 (the entry replacement); the card field is for every other permanent (README: prefer it, 0.11 note).
ENTERS_TAPPED_REGEX = r"^(?:~|[Tt]his (?:creature|artifact|enchantment|Equipment|Vehicle|Aura|Saga|permanent)) enters tapped\.$"
DAMAGE_TO_YOU = re.compile(rf"^{SELF} deals (?P<n>[1-9]\d*) damage to you\.$")


def build_enters_tapped(man: dict, dsl: str) -> dict | None:
    """-> the marker ability, or None when the stamp is older than this batch or the manifest has no `entersTapped` field."""
    if not dsl_at_least(dsl, SINCE) or "entersTapped" not in man.get("v06", {}).get("cardFields", []):
        return None
    return {ENTERS_TAPPED_MARKER: True}


def damage_to_you_effect(sentence: str) -> dict | None:
    """"~ deals N damage to you." -> the effect, or None."""
    m = DAMAGE_TO_YOU.match(sentence.strip())
    if m is None:
        return None
    return {"node": "damage", "target": "you", "amount": int(m.group("n"))}


# CR 207.2c: an ability word has no rules meaning; the words below, in front of a triggered ability, are dropped (DSL 0.35).
# Only in front of "When", "Whenever" or "At the beginning": a cost, a restriction or a condition the word stands for is
# written in the sentence itself, so nothing is lost. An ability word not in the list stays in the sentence (and so in residue).
ABILITY_WORDS = ("Landfall", "Constellation", "Heroic", "Raid", "Revolt", "Morbid", "Metalcraft", "Threshold", "Delirium",
                 "Ferocious", "Formidable", "Hellbent", "Spell mastery", "Coven", "Alliance", "Magecraft", "Undergrowth",
                 "Domain", "Eerie", "Fateful hour", "Void", "Descend 4", "Descend 8", "Pack tactics", "Corrupted")
_ABILITY_WORD = re.compile(r"^(?:" + "|".join(re.escape(w) for w in ABILITY_WORDS)
                           + r") — (?=(?:When|Whenever|At the beginning)\b)")


def strip_ability_words(marked: list[tuple[str, bool]], dsl: str) -> list[tuple[str, bool]]:
    """Each (sentence, bound) with a leading ability word dropped where it stands in front of a triggered ability."""
    if not dsl_at_least(dsl, SINCE):
        return marked
    return [(_ABILITY_WORD.sub("", s, count=1), b) for s, b in marked]
