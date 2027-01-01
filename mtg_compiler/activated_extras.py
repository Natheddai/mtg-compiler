"""Two readers around activated abilities, and one refusal (ruling COMPILER-2026-12-04-03b91df item 1; engine 0.3.31, DSL 0.17+).

Neither is a pattern of its own: the ability underneath is always read by the patterns that already exist (C8), and
the manifest decides what is emitted (C3).

  from hand:    "[Channel — ]<costs>, Discard this card: <effect>" -> the same ability read as "<costs>: <effect>", then
                `zone: "hand"` and the cost `{"cost": "discard", "selector": {"self": true}}` put back where the words
                had it. An ability that discards its own card can only be activated from the hand (CR 602.2, 702.xx
                cycling and Channel alike), so the engine's `zone` field says it. "Channel" is an ability word with no
                rules meaning (207.2c); it is dropped only here, in front of the discard-self cost. Gated on
                `v06.abilityKinds.activated.fields.zone` (`implemented` holds `hand`) and the `discard` cost
                (`costsImplemented`, `v06.costs.kinds.discard` for the position and the `self` scope). A discard of
                anything else ("Discard a card", "Discard two cards") is not read.
  second effect: "<costs>: <A>. You gain N life." -> the second sentence on an activated ability's own line is a second
                effect of that ability (`implementedEffectsMax`), a `gainLife` on `you` (`activatedTargets.gainLife`).
                Only that one wording is read; any other second sentence stays residue (C4).
  never offered: an activated ability whose target on the battlefield is described by power, toughness or mana value
                (`unoffered_target`), asked of the finished card, whichever reader read it.
"""

from __future__ import annotations

import re

from .search import Refused
from .version import dsl_at_least

SINCE = "0.17"

_SELF_DISCARD = re.compile(r"Discard (?:this card|~)", re.IGNORECASE)
_NUMBER = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
           "eight": 8, "nine": 9, "ten": 10}
GAIN_LIFE = re.compile(r"^You gain (?P<n>[1-9]\d*|one|two|three|four|five|six|seven|eight|nine|ten) life\.$",
                       re.IGNORECASE)
_CHANNEL = re.compile(r"^Channel — (?=\S)")


def split_hand_cost(sentence: str) -> tuple[str, int] | None:
    """"[Channel — ]{2}, Discard this card: <body>" -> ("{2}: <body>", position of the discard among the costs), or None
    when the sentence is not of that shape. Exactly one cost is the self discard and at least one other cost remains
    (a bare "Discard this card: ..." has no cost the other patterns read)."""
    text = _CHANNEL.sub("", sentence.strip(), count=1)
    head, sep, body = text.partition(": ")
    if not sep or '"' in head or not body:
        return None
    parts = head.split(", ")
    hits = [i for i, p in enumerate(parts) if _SELF_DISCARD.fullmatch(p)]
    if len(hits) != 1 or len(parts) < 2:
        return None
    rest = [p for i, p in enumerate(parts) if i != hits[0]]
    return f"{', '.join(rest)}: {body}", hits[0]


def hand_refusal(manifest: dict, dsl: str) -> Refused | None:
    """The manifest gate for an activated ability from the hand, or the named refusal `activated_from_hand`."""
    def no(why: str) -> Refused:
        return Refused("activated_from_hand", why)

    activated = manifest.get("v06", {}).get("abilityKinds", {}).get("activated", {})
    zone = activated.get("fields", {}).get("zone", {})
    if "hand" not in zone.get("implemented", []) or not dsl_at_least(dsl, zone.get("since", SINCE)):
        return no("the pinned manifest does not implement zone hand on an activated ability")
    if "discard" not in activated.get("costsImplemented", []):
        return no("the pinned manifest does not implement the discard cost on an activated ability")
    discard = manifest["v06"].get("costs", {}).get("kinds", {}).get("discard", {})
    if "self" not in discard.get("objectScope", []) or "activated" not in discard.get("positions", []):
        return no("the pinned manifest's discard cost does not take the card itself on an activated ability")
    return None


def to_hand_ability(ability: dict, position: int) -> dict | None:
    """The ability read from "<costs>: <effect>" -> the same ability from the hand, or None when it is not one plain
    activated ability (a timing, a limit, a cost modifier or a zone already there is never carried over: C4)."""
    if ability.get("kind") != "activated" or "zone" in ability or ability.get("costModifier"):
        return None
    costs = list(ability["costs"])
    if any(c.get("cost") == "discard" for c in costs):
        return None
    costs.insert(min(position, len(costs)), {"cost": "discard", "selector": {"self": True}})
    return {**ability, "zone": "hand", "costs": costs}


def second_effect_refusal(host: dict, manifest: dict, dsl: str, node: str = "gainLife") -> Refused | None:
    """The gate for adding a `gainLife` (card batch 7: or a `damage`) on you as the second effect of an activated ability
    (`host`), or the named refusal `activated_two_effects`."""
    def no(why: str) -> Refused:
        return Refused("activated_two_effects", why)

    activated = manifest.get("v06", {}).get("abilityKinds", {}).get("activated", {})
    if not dsl_at_least(dsl, SINCE):
        return no("DSL is older than the second activated effect")
    if len(host.get("effects", [])) + 1 > activated.get("implementedEffectsMax", 1):
        return no("the pinned manifest implements fewer effects on an activated ability")
    if node not in activated.get("effectsImplemented", []):
        return no(f"{node} is not an implemented activated effect")
    if "you" not in manifest["v06"].get("activatedTargets", {}).get(node, []):
        return no(f"{node} on you is not in v06.activatedTargets")
    return None


def gain_life_effect(sentence: str) -> dict | None:
    """"You gain N life." -> the effect, or None."""
    m = GAIN_LIFE.match(sentence.strip())
    if m is None:
        return None
    n = m.group("n").lower()
    return {"node": "gainLife", "target": "you", "amount": int(n) if n.isdigit() else _NUMBER[n]}


_OTHER_ABILITIES = ("triggered", "static", "replacement", "keyword")


def _activated(node):
    """Every activated ability in `node`: the card's own, a face's, a granted one's or a token's."""
    if isinstance(node, dict):
        if node.get("kind") == "activated":
            yield node
        node = list(node.values())
    for v in node if isinstance(node, list) else ():
        yield from _activated(v)


def _targets_by_stats(node) -> bool:
    """A target on the battlefield with `stats`, its own or an alternative's, outside any ability inside this one."""
    if isinstance(node, list):
        return any(_targets_by_stats(v) for v in node)
    if not isinstance(node, dict) or node.get("kind") in _OTHER_ABILITIES:
        return False
    if node.get("mode") == "target" and node.get("of") in ("permanent", "any") \
            and any("stats" in s for s in (node, *node.get("anyOf", []))):
        return True
    return any(_targets_by_stats(v) for v in node.values())


def unoffered_target(card: dict) -> Refused | None:
    """The named refusal `activated_target_stats`, for a card the manifest takes and the engine never lets anyone use: up to
    0.3.88 it checks such a target without its power, toughness and mana value, so nothing fits. A trigger or a spell takes
    another path and works. Delete this, its line in `finished_card.py` and O-38 when the pin has the repair."""
    if not any(_targets_by_stats([v for k, v in a.items() if k != "costs"]) for a in _activated(card)):
        return None
    return Refused("activated_target_stats", "the engine never offers an activated ability that targets by power, toughness "
                                             "or mana value, review COMPILER-2026-12-31-3a82d78")
