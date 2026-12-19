"""Rolling dice (ruling COMPILER-2026-12-04-ee377f7 items 2 and 3; engine 0.3.30, DSL v0.23; CR 706).

Engine 0.3.30 adds the effect `rollDice` (`sides`, `count`; triggered and activated abilities, `you` rolls) and the trigger
event `rollsDice` ("whenever you roll one or more dice": once per roll instruction, however many dice it rolled). This
module holds their grammar and every manifest gate (C3); the patterns that use it are in `patterns.py`:

  clause   roll a d<S> | roll <N> d<S>                         -> {node: rollDice, target: you, sides: S[, count: N]}
           (read by `events._effect`, so a self trigger P058 and the dice trigger P060 can carry it, and by P061)
  P060     Whenever you roll one or more dice, <one effect>.   -> trigger {on: rollsDice, scope: you}
           Whenever a player rolls one or more dice, <one effect>.  -> scope `each`
  P061     <costs>: Roll a d<S>. | <costs>: Roll <N> d<S>.     -> an activated ability with one `rollDice`

Result-dependent text is not in the engine (its O-32: results tables, "if the result is ...", 706.3, roll modifiers,
"the highest result"), so it is refused by name (`dice_result`), never guessed:
  * every sentence `RESULT` matches is the missing construct `dice_result` (M16 in `patterns.MISSING_PATTERNS`): a
    results-table row ("1—9 | Scry 1."), "Whenever you roll a 1", "equal to the result", "If the roll was 4 or higher";
  * on a card with such a sentence, the roll itself is refused too (`refuse_rolls`): a roll emitted without the table
    that gives it meaning would be a partial ability (C4).
Named refusals of what is read in full but cannot be said: `dice_roll` (the kind does not implement `rollDice`, or the
roller word / a slot is not in the manifest) and `dice_trigger` (`rollsDice` is not a trigger value at this DSL, or the
roller is not a `triggerSource` word). Not read: "roll a six-sided die", "roll X d6", "whenever you roll a die" (each
die, not each instruction), "an opponent rolls", "roll to visit your Attractions", a spell's roll.
"""

from __future__ import annotations

import json
import re

from .search import Refused
from .version import dsl_at_least

_NUMBER = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
_COUNT = r"(?P<count>a|one|two|three|four|five|six|\d+)"
ROLL_CLAUSE = re.compile(rf"roll {_COUNT} d(?P<sides>\d+)", re.IGNORECASE)

# The clause body as in `events.py`: no period of its own except inside a quoted token ability.
_BODY = r'(?P<body>(?:[^."]|"[^"]*")+?)\.?'
TRIGGER_REGEX = rf"^Whenever (?P<who>you roll|a player rolls) one or more dice, {_BODY}$"
_ROLLERS = {"you roll": "you", "a player rolls": "each"}

# A results-table row ("1—9 | ...", "20 | ..."; a station's "8+ | ..." is not one), a trigger on a result ("Whenever you
# roll a 1 or 2"), and the words a result-dependent instruction uses. Checked against the whole corpus: no card without a
# dice word matches.
RESULT = re.compile(
    r"^\s*\d+(?:\s*[—–-]\s*\d+)?\s*\|"
    r"|\broll(?:s|ed)? (?:a|an) \d"
    r"|\b(?:the|that|those|any of those|each|a) results?\b"
    r"|\bthe roll was\b|\byou rolled\b"
    r"|\bhighest (?:natural )?(?:roll|result)\b|\blow(?:er|est) roll\b",
    re.IGNORECASE)


def _count(tok: str) -> int | None:
    tok = tok.lower()
    return int(tok) if tok.isdigit() else _NUMBER.get(tok)


def build_roll(body: str, kind: str, manifest: dict, dsl: str) -> dict | Refused | None:
    """"roll a d20" / "roll two d6" (the whole clause) -> one `rollDice` effect of a `kind` ability, a `Refused`, or None
    when the clause is anything else."""
    m = ROLL_CLAUSE.fullmatch(body.strip())
    if not m:
        return None
    count, sides = _count(m.group("count")), int(m.group("sides"))
    if count is None:
        return None
    v06 = manifest["v06"]
    ak = v06["abilityKinds"].get(kind, {})
    since = ak.get("effectsImplementedSince", {}).get("rollDice")
    if "rollDice" not in ak.get("effectsImplemented", []) or (since is not None and not dsl_at_least(dsl, since)):
        return Refused("dice_roll", f"the pinned manifest implements no `rollDice` in a {kind} ability at DSL {dsl}")
    words = (v06.get("triggerShapes", {}) if kind == "triggered" else v06.get("activatedTargets", {})).get("rollDice", [])
    if "you" not in words:
        return Refused("dice_roll", f"`you` is not a {kind} `rollDice` word in the pinned manifest")
    slots = v06["effects"].get("rollDice", {}).get("slots", {})
    if sides < slots.get("sides", {}).get("min", 2) or (count != 1 and "count" not in slots) \
            or count < slots.get("count", {}).get("min", 1):
        return Refused("dice_roll", f"{count} d{sides}: outside the pinned manifest's `rollDice` slots")
    eff: dict = {"node": "rollDice", "target": "you", "sides": sides}
    if count != 1:
        eff["count"] = count
    return eff


def trigger_refusal(who: str, manifest: dict, dsl: str) -> Refused | None:
    """Why the pinned manifest cannot say "whenever <who> one or more dice" (named), or None when it can."""
    on = manifest["v06"]["abilityKinds"]["triggered"]["fields"]["trigger"]["fields"]["on"]
    since = on.get("valuesSince", {}).get("rollsDice")
    if "rollsDice" not in on.get("values", []) or (since is not None and not dsl_at_least(dsl, since)):
        return Refused("dice_trigger", f"`rollsDice` is not a value of trigger.on in the pinned manifest at DSL {dsl}")
    if _ROLLERS[who] not in manifest["v06"]["selector"]["shorthands"].get("triggerSource", {}):
        return Refused("dice_trigger", f"`{_ROLLERS[who]}` is not a triggerSource word in the pinned manifest")
    return None


def roller(who: str) -> str:
    return _ROLLERS[who.lower()]


def has_result_text(sentences: list[str]) -> bool:
    """True when any sentence of the card depends on a die's result (see RESULT)."""
    return any(RESULT.search(s) for s in sentences)


def has_roll(frag: dict) -> bool:
    """True when a built fragment contains a `rollDice` effect anywhere."""
    if isinstance(frag, dict):
        if frag.get("node") == "rollDice" and "results" in frag:
            return False                    # 0.35 (`rollDice.results`): the table is in the card
        if frag.get("kind") == "triggered" and "diceResult" in json.dumps(frag):
            return False                    # 0.35: its "X is the result" is read (`batch6.trigger_effect`)
        return frag.get("node") == "rollDice" or any(has_roll(v) for v in frag.values())
    if isinstance(frag, list):
        return any(has_roll(v) for v in frag)
    return False
