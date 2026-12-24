"""Cards exiled from your library that you may play (DSL 0.43; manifest effect `exileTop`, `v06.delayedAfterExile`).

P169  Exile the top card of your library. <Until end of turn | Until the end of your next turn>, you may play that card.
      (an activated ability, or "At the beginning of your upkeep, ...")
P170  Whenever <head>, exile the top X cards ..., where X is the number of creatures you control with power N or
      greater. You may play those cards until your next end step. At the beginning of your next end step, ~ deals D
      damage to each opponent for each of those cards that are still exiled.
"""

from __future__ import annotations

import re

from . import batch2
from .search import Refused
from .version import dsl_at_least

_ONE = (r"exile the top card of your library\. (?P<until>Until end of turn|Until the end of your next turn), you may play "
        r"that card\.")
_ACTIVATED = re.compile(r"(?P<costs>\{[^:\".]*): E" + _ONE[1:])
_TRIGGERED = re.compile(r"(?P<head>At the beginning of your upkeep), " + _ONE)
_HAWK = re.compile(r"(?P<head>Whenever [^,]+), exile the top X cards of your library, where X is the number of creatures "
                   r"you control with power (?P<power>\d+) or greater\. You may play those cards until your next end step\. "
                   r"At the beginning of your next end step, ~ deals (?P<each>\d+) damage to each opponent for each of those "
                   r"cards that are still exiled\.")
_PLAY = {"Until end of turn": "untilEndOfTurn", "Until the end of your next turn": "untilEndOfYourNextTurn"}
_YOU = {"controller": "you", "of": "player"}
_ALL = (_ACTIVATED, _TRIGGERED, _HAWK)


def _effects(man: dict, dsl: str) -> Refused | None:
    spec = man.get("v06", {}).get("effects", {}).get("exileTop")
    if not spec or not dsl_at_least(dsl, str(spec.get("since", "99"))):
        return Refused("exile_top", "the pinned manifest has no exileTop at this stamp")
    return None


def read(s: str, man: dict, dsl: str, costs_of) -> dict | Refused | None:
    """One text of P169/P170 as an ability, a refusal, or None."""
    m = next((m for r in _ALL if (m := r.fullmatch(s))), None)
    if m is None:
        return None
    if refused := _effects(man, dsl):
        return refused
    if m.re is _HAWK:
        spec = man["v06"].get("delayedAfterExile")
        since = man["v06"]["amount"].get("effectCountFieldsSince", {}).get("stats")
        if not spec or since is None or not dsl_at_least(dsl, str(since)):
            return Refused("delayed_after_exile", "the pinned manifest cannot count or delay this at this stamp")
        count = {"kind": "count", "of": {"of": "permanent", "types": ["Creature"], "controller": "you",
                                         "stats": [{"stat": "power", "op": ">=", "value": int(m.group("power"))}]}}
        effects = [{"node": "exileTop", "count": count, "play": "untilYourNextEndStep", "target": dict(_YOU)},
                   {"node": spec["node"], "at": "yourNextEndStep", "ability": {"effects": [{
                       "node": "damage", "amount": {"kind": "stillExiled", "times": int(m.group("each"))},
                       "target": {"of": "player", "mode": "each", "controller": "opponent"}}]}}]
    else:
        effects = [{"node": "exileTop", "count": 1, "play": _PLAY[m.group("until")], "target": dict(_YOU)}]
    if m.re is _ACTIVATED:
        costs = costs_of(m.group("costs"), man, dsl)
        if costs is None or isinstance(costs, Refused):
            return costs
        return {"kind": "activated", "costs": costs, "effects": effects}
    ability = batch2.build_trigger(f"{m.group('head')}, draw a card.", man, dsl)
    if ability is None or isinstance(ability, Refused):
        return ability
    return {**ability, "effects": effects}


def join(marked: list[tuple[str, bool]], dsl: str) -> list[tuple[str, bool]]:
    """The sentences of one of these wordings as one text."""
    if not dsl_at_least(dsl, "0.43"):
        return marked
    out: list[tuple[str, bool]] = []
    i = 0
    while i < len(marked):
        for n in (3, 2):
            text = " ".join(" ".join(s.split()) for s, _ in marked[i:i + n])
            if i + n <= len(marked) and any(r.fullmatch(text) for r in _ALL):
                out.append((text, False))
                i += n
                break
        else:
            out.append(marked[i])
            i += 1
    return out
