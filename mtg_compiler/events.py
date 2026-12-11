"""Combat and damage trigger events, `orOn`, a triggered pump, and bushido (ruling COMPILER-2026-12-03-095205a item 2).

Engine 0.3.26 (DSL v0.19) adds the trigger events `blocks`, `becomesBlocked` and `isDealtDamage`, the field
`trigger.orOn` (one ability, several events), a triggered `pump` on `self`, and the keyword `bushido` with `n`.
Three patterns read them (`patterns.py`); this module holds their grammar and every manifest gate (C3):

  P057  Bushido N                                   -> {kind: keyword, keyword: bushido, n: N}
  P058  When|Whenever ~ <event> [or <event>]..., <one effect>.
                                                    -> a triggered ability, source `self`, `orOn` for the 2nd.. event
  P059  Whenever a|another|an <noun phrase> blocks | becomes blocked | is dealt damage, <one effect>.
                                                    -> a triggered ability with a watcher `source` selector

  event: attacks | enters [the battlefield] | dies | leaves the battlefield | blocks | becomes blocked | is dealt damage | deals damage
         (a single attacks / enters / dies / leaves event is read only with the pump: other patterns own the rest)
  effect: a fixed-amount clause of `watchers` (gain/lose life, draw, damage), a computed-amount clause of `amounts`
          (self triggers only: "its" there means the card itself, which a watched creature is not),
          or "~ gets +N/+M until end of turn" (a pump on `self`); since 0.3.30 also "roll a dN" (`dice.py`) and
          "~ deals N damage to itself" (`watchers`, `triggerShapesSince`). `build_dice_trigger` is P060 (`dice.py`).

Every word is read or nothing is built (C4). A sentence read in full that the pinned manifest cannot say is refused
by name (`Refused`), never emitted with a part dropped:
  * `trigger_event`   -- an event is not a value of `trigger.on` / `trigger.orOn` (or `orOn` is not a field);
  * `trigger_orOn`    -- the events break a manifest constraint (the same event twice);
  * `trigger_pump`    -- the manifest lacks a triggered `pump`, or its `triggerShapes` has no `self` word for it;
  * `trigger_watcher_*` -- as in `watchers.py`;
  * `keyword_bushido` -- the manifest lacks the keyword `bushido` or its `n`.
Not read here: "one or more" for these events, `orOn` on a watcher, "its controller", a pump with a variable or negative
amount. "you may" is stripped before the pattern runs (`optional.py`, `patterns.parse_sentences`); this module sees the
sentence without it and `optional.make_optional` sets the flag on the effect it built.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from . import amounts, dice, tokens, trigger_targets, watchers
from .search import Refused
from .version import ENGINE_VERSION

_ROOT = Path(__file__).resolve().parents[1]

# Oracle phrase -> trigger event. Longest phrase first, so "enters the battlefield" is read before "enters".
EVENTS: dict[str, str] = {
    "enters the battlefield": "entersBattlefield", "enters": "entersBattlefield",
    "leaves the battlefield": "leavesBattlefield", "becomes blocked": "becomesBlocked",
    "is dealt damage": "isDealtDamage", "deals damage": "dealsDamage", "attacks": "attacks", "blocks": "blocks", "dies": "dies",
}
OLD_EVENTS = frozenset({"attacks", "entersBattlefield", "dies", "leavesBattlefield"})
_EV = "(?:" + "|".join(sorted(map(re.escape, EVENTS), key=len, reverse=True)) + ")"

BUSHIDO_REGEX = r"^Bushido (\d+)\.?$"
# A clause body has no period of its own except inside a quoted token ability, which the sentence splitter leaves
# as `..."` followed by the period it adds.
_BODY = r'(?P<body>(?:[^."]|"[^"]*")+?)\.?'
SELF_REGEX = rf"^(?:When|Whenever) ~ (?P<ev>{_EV}(?: or {_EV})*), {_BODY}$"
WATCHER_REGEX = (r"^Whenever (?P<head>another|an?) (?P<np>[A-Za-z][A-Za-z0-9' -]*?)"
                 r" (?P<verb>blocks|becomes blocked|is dealt damage), " + _BODY + "$")
PUMP_REGEX = re.compile(r"~ gets \+(\d+)/\+(\d+) until end of turn", re.IGNORECASE)


@lru_cache(maxsize=1)
def _manifest() -> dict:
    return json.loads((_ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))


def _trigger_fields(man: dict) -> dict:
    return man["v06"]["abilityKinds"]["triggered"]["fields"]["trigger"]["fields"]


# ------------------------------------------------------------------------------------------------- bushido
def build_bushido(m: re.Match, manifest: dict | None = None) -> dict | Refused | None:
    """P057: "Bushido N" -> the keyword with `n`. The reminder text is stripped before patterns run."""
    man = manifest or _manifest()
    n = int(m.group(1))
    kw = man["v06"]["abilityKinds"]["keyword"]["fields"]
    spec = kw.get("n")
    if "bushido" not in kw["keyword"].get("implemented", []) or spec is None:
        return Refused("keyword_bushido", "the pinned manifest has no implemented keyword `bushido` with `n`")
    if n < spec.get("min", 1):
        return None
    return {"kind": "keyword", "keyword": "bushido", "n": n}


# ------------------------------------------------------------------------------------------------- effects
def build_pump(body: str, manifest: dict) -> dict | Refused | None:
    """"~ gets +N/+M until end of turn" -> a pump on `self` (None when the clause is anything else)."""
    m = PUMP_REGEX.fullmatch(body)
    if not m:
        return None
    v06 = manifest["v06"]
    tr = v06["abilityKinds"]["triggered"]
    if "pump" not in tr.get("effectsImplemented", []) or "self" not in v06.get("triggerShapes", {}).get("pump", []):
        return Refused("trigger_pump", "the pinned manifest has no triggered `pump` on `self`")
    return {"node": "pump", "target": "self", "power": int(m.group(1)), "toughness": int(m.group(2)),
            "duration": "untilEndOfTurn"}


# The clauses the last rulings add; "roll a d20" since 0.3.30 (ruling ee377f7, `dice.py`).
NEW_CLAUSE_NODES = frozenset({"pump", "createToken", "sacrifice", "attach", "rollDice"})


def _effect(body: str, manifest: dict, dsl: str, computed: bool, *, self_trigger: bool = False) -> dict | Refused | None:
    eff = watchers.build_effect(body, manifest, dsl)
    if eff is not None:
        return eff
    eff = dice.build_roll(body, "triggered", manifest, dsl)
    if eff is not None:
        return eff
    eff = build_pump(body, manifest)
    if eff is not None:
        return eff
    eff = tokens.sacrifice_self(body, manifest, dsl, it_ok=self_trigger)
    if eff is not None:
        return eff
    eff = trigger_targets.build_attach(body, manifest, dsl, it_ok=self_trigger)
    if eff is not None:
        return eff
    if tokens.mentions_token(body):
        built = tokens.build_token(body, "triggered", manifest, dsl)
        return built if built is None or isinstance(built, Refused) else built[0]
    if not computed:
        return None
    built = amounts.build_effect(body, "triggered", manifest, dsl)
    if built is None or isinstance(built, Refused):
        return built
    return built[0]


# ------------------------------------------------------------------------------------------------- self
def parse_events(ev: str) -> list[str] | None:
    """"blocks or becomes blocked" -> ["blocks", "becomesBlocked"]; None on a repeated event."""
    out: list[str] = []
    rest = ev
    while rest:
        for phrase in sorted(EVENTS, key=len, reverse=True):
            if rest == phrase or rest.startswith(phrase + " or "):
                out.append(EVENTS[phrase])
                rest = rest[len(phrase):]
                rest = rest[4:] if rest.startswith(" or ") else rest
                break
        else:
            return None
    return out if len(set(out)) == len(out) else None


def events_refusal(events: list[str], manifest: dict) -> Refused | None:
    fields = _trigger_fields(manifest)
    if "dealsDamage" in events and "isDealtDamage" in events:      # isDealtAndDealsDamage / orOnDealsAndIsDealtDamage
        return Refused("trigger_orOn", "`dealsDamage` and `isDealtDamage` cannot share one trigger in the manifest")
    if events[0] not in fields["on"]["values"]:
        return Refused("trigger_event", f"{events[0]!r} is not a value of trigger.on in the pinned manifest")
    if len(events) > 1:
        if "orOn" not in fields:
            return Refused("trigger_event", "the pinned manifest has no trigger.orOn")
        for e in events[1:]:
            if e not in fields["orOn"]["values"]:
                return Refused("trigger_event", f"{e!r} is not a value of trigger.orOn in the pinned manifest")
    return None


def build_self(m: re.Match, manifest: dict | None = None, dsl: str | None = None) -> dict | Refused | None:
    """P058: a self trigger on one event or an "X or Y" of them."""
    man = manifest or _manifest()
    dsl = dsl or man["dsl"]
    events = parse_events(m.group("ev").lower())
    if events is None:
        return None
    effect = _effect(m.group("body"), man, dsl, computed=True, self_trigger=True)
    if effect is None or isinstance(effect, Refused):
        return effect
    # One of the four events other patterns already read ("When ~ enters, draw a card.") is read here only for the
    # clauses this and the last ruling add (a pump, a token, a sacrifice): the fixed and computed clauses on those
    # events are other rulings' (O-19), not widened here.
    if len(events) == 1 and events[0] in OLD_EVENTS and effect.get("node") not in NEW_CLAUSE_NODES:
        return None
    refusal = events_refusal(events, man)
    if refusal is not None:
        return refusal
    trigger: dict = {"on": events[0], "scope": "self"}
    if len(events) > 1:
        trigger["orOn"] = events[1:]
    return {"kind": "triggered", "trigger": trigger, "effects": [effect]}


# ------------------------------------------------------------------------------------------------- watcher
def build_watcher(m: re.Match, manifest: dict | None = None, dsl: str | None = None) -> dict | Refused | None:
    """P059: a watcher of blocks / becomes blocked / is dealt damage."""
    man = manifest or _manifest()
    dsl = dsl or man["dsl"]
    event = EVENTS[m.group("verb").lower()]
    other = m.group("head").lower() == "another"
    sel = watchers.parse_source(m.group("np"), False, other, man)
    if sel is None:
        return None
    effect = _effect(m.group("body"), man, dsl, computed=False)
    if effect is None or isinstance(effect, Refused):
        return effect
    refusal = watchers.source_refusal(sel, False, man, event, dsl=dsl)
    if refusal is not None:
        return refusal
    return {"kind": "triggered", "trigger": {"on": event, "source": sel}, "effects": [effect]}


# ------------------------------------------------------------------------------------------------- dice
def build_dice_trigger(m: re.Match, manifest: dict | None = None, dsl: str | None = None) -> dict | Refused | None:
    """P060: "Whenever you roll | a player rolls one or more dice, <one effect>." (`dice.py`). The effect is one of the
    fixed clauses (`watchers`, a token, "roll a dN", "~ deals N damage to itself"); no computed amount, because "the
    result" is refused by name before any pattern runs (M16) and "its" has no object here."""
    man = manifest or _manifest()
    dsl = dsl or man["dsl"]
    effect = _effect(m.group("body"), man, dsl, computed=False)
    if effect is None or isinstance(effect, Refused):
        return effect
    who = m.group("who").lower()
    refusal = dice.trigger_refusal(who, man, dsl)
    if refusal is not None:
        return refusal
    return {"kind": "triggered", "trigger": {"on": "rollsDice", "scope": dice.roller(who)}, "effects": [effect]}
