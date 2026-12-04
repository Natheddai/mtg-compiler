"""Turn-gated damage prevention on itself (ruling COMPILER-2026-12-04-6d18ab9 item 2; engine 0.3.31, DSL v0.24; CR 615).

Engine 0.3.31 adds `amount: "all"` on `preventDamage` and the `turn` gate (`while: {condition: turn, whose}`, with
`duration: asLongAs`) on damage replacements. This module holds the grammar and every manifest gate (C3); the pattern
that uses it is `P062_turn_prevention` in `patterns.py`:

  P062   During your turn, prevent all damage that would be dealt to ~.
         During each opponent's turn, prevent all damage that would be dealt to ~.
         -> {kind: replacement, replaces: {event: damage, scope: self},
             instead: {node: preventDamage, amount: all, target: self}, duration: asLongAs,
             while: {condition: turn, whose: you | opponent}}

The key set is copied from `COMPILER_README.md` "Engine 0.3.31" (Frodo's static), not from the ruling's paragraph.
The whole sentence is read, in one of the two turn words, or not at all.

Everything the engine does not say is refused by name (`damage_prevention`, M17 in `patterns.MISSING_PATTERNS`), never
guessed: "prevent all damage that would be dealt to you", "... to target creature", "prevent all combat damage", a
spell's "prevent all damage that would be dealt this turn", and the same shapes with a turn word the manifest does not
list. The gate words are read from the manifest (`prevention`: `since`, `amountWords`, `gateConditions`, `turnWhose`,
`turnGateEvents`, and the replacement tables `replacesEvents`, `insteadNodes`, `insteadPairings`, `insteadTargets`,
`durations`); when the pinned manifest lacks one, the sentence is refused with the name of the word it lacks.
"""

from __future__ import annotations

from .search import Refused
from .version import dsl_at_least

# "your" -> the controller's turn; "each opponent's" -> an opponent's turn. The manifest's `turnWhose` words are
# "you" and "opponent" (read below, not assumed).
WHOSE = {"your": "you", "each opponent's": "opponent"}

SENTENCE_REGEX = (r"^During (?P<whose>your|each opponent's) turn, "
                  r"prevent all damage that would be dealt to ~\.?$")

# Every neighbour of the shape that this slice does not read: "prevent all [combat] damage ..." in any wording. The
# detector is the named refusal; P062's own sentence is excepted from it (`EXCEPT`, same regex) at the pinned DSL.
NEIGHBOUR_REGEX = r"\bprevent all (?:combat )?damage\b"
NOTE = ("prevention other than 'During your turn / each opponent's turn, prevent all damage that would be dealt to ~' "
        "(damage to you or to a target, combat-only damage, a spell's shield) is not read in this slice")


def refusal(whose_word: str, manifest: dict, dsl: str) -> Refused | None:
    """Why the pinned manifest cannot say the sentence (named), or None when it can."""
    word = WHOSE[whose_word.lower()]
    pv = manifest.get("prevention")
    if not isinstance(pv, dict):
        return Refused("damage_prevention", "the pinned manifest has no `prevention` table")
    since = pv.get("since")
    if since is None or not dsl_at_least(dsl, since):
        return Refused("damage_prevention", f"`amount: all` and the `turn` gate need DSL {since} in the pinned manifest;"
                                            f" this card is compiled at {dsl}")
    needs = [
        ("`all` in prevention.amountWords", "all" in pv.get("amountWords", [])),
        ("`turn` in prevention.gateConditions", "turn" in pv.get("gateConditions", [])),
        (f"`{word}` in prevention.turnWhose", word in pv.get("turnWhose", [])),
        ("`damage` in prevention.turnGateEvents", "damage" in pv.get("turnGateEvents", [])),
        ("`damage` in replacesEvents", "damage" in manifest.get("replacesEvents", [])),
        ("`preventDamage` in insteadNodes", "preventDamage" in manifest.get("insteadNodes", [])),
        ("`preventDamage` on `damage` in insteadPairings",
         "damage" in manifest.get("insteadPairings", {}).get("preventDamage", {})),
        ("`self` in insteadTargets", "self" in manifest.get("insteadTargets", [])),
        ("`asLongAs` in durations", "asLongAs" in manifest.get("durations", [])),
    ]
    for what, ok in needs:
        if not ok:
            return Refused("damage_prevention", f"the pinned manifest lacks {what}")
    return None


def build(m, manifest: dict, dsl: str) -> dict | Refused:
    """The matched sentence -> the replacement ability, or a `Refused` naming the manifest entry it lacks."""
    why = refusal(m.group("whose"), manifest, dsl)
    if why is not None:
        return why
    return {
        "kind": "replacement",
        "replaces": {"event": "damage", "scope": "self"},
        "instead": {"node": "preventDamage", "amount": "all", "target": "self"},
        "duration": "asLongAs",
        "while": {"condition": "turn", "whose": WHOSE[m.group("whose").lower()]},
    }
