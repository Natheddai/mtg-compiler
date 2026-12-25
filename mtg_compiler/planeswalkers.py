"""Loyalty abilities and the two planeswalker statics (DSL 0.46; manifest `v06.planeswalkers`, `v06.abilityShapes`,
`v06.wholeStatics`; CR 606).

P200  +N|0|-N: Put a +1/+1 counter on up to one target creature. It gains <keyword> until end of turn.
P201  +N|0|-N: Create <a token>.  |  Exile target tapped creature. You gain N life.
P202  +N|0|-N: Exile up to one target artifact or creature. Return that card ... at the beginning of that player's next
      end step.  |  For each player, choose a creature that player controls. Each player sacrifices all creatures they
      control not chosen this way.
P203  No more than one creature can attack ~ each combat.
P204  As long as ~ entered this turn, you may activate <her> loyalty abilities any time you could cast an instant.
"""

from __future__ import annotations

import re
from collections.abc import Callable

from . import mixed_mana, token_copy
from .search import Refused
from .version import dsl_at_least

SINCE = "0.46"
_LOYALTY = re.compile(r"(?P<sign>[+−-]?)(?P<n>[0-9]+): (?P<body>.+)")
_COUNTER = re.compile(r"Put a \+1/\+1 counter on up to one target creature\. It gains (?P<kw>[a-z ]+) until end of turn\.")
_TAPPED = re.compile(r"Exile target tapped creature\. You gain (?P<n>[0-9]+) life\.")
_BLINK = re.compile(r"Exile up to one target artifact or creature\. Return that card to the battlefield under its owner's "
                    r"control at the beginning of that player's next end step\.")
_ONE_EACH = re.compile(r"For each player, choose a creature that player controls\. Each player sacrifices all creatures "
                       r"they control not chosen this way\.")
_TOKEN = re.compile(r"Create an? [^.]+ creature token(?: with [a-z ]+)?\.")
_LIMIT = re.compile(r"No more than one creature can attack ~ each combat\.")
_INSTANT = re.compile(r"As long as ~ entered this turn, you may activate (?:her|his|their|its) loyalty abilities any time "
                      r"you could cast an instant\.")


def _static(name: str, man: dict, dsl: str, values: dict) -> dict | Refused:
    """The manifest's whole static `name`, each "$..." replaced by its value."""
    whole = man.get("v06", {}).get("wholeStatics", {})
    form = whole.get("forms", {}).get(name)
    if form is None or not dsl_at_least(dsl, whole["since"]):
        return Refused("planeswalker_static", f"the pinned manifest has no static {name} at this stamp")
    return {"ability": {k: values.get(v, v) if isinstance(v, str) else v for k, v in form.items()}}


def _effects(body: str, man: dict, dsl: str, read: Callable[[str], dict]) -> list[dict] | Refused | None:
    if m := _COUNTER.fullmatch(body):
        keyword = m.group("kw").replace(" ", "_")
        if keyword not in man.get("keywords", []):
            return Refused("loyalty_ability", f"{m.group('kw')} is no keyword of the pinned manifest")
        return mixed_mana.shape("counterAndKeywordOnUpToOne", man, dsl, {"$n": 1, "$keyword": keyword})
    if m := _TAPPED.fullmatch(body):
        return mixed_mana.shape("exileTappedThenGainLife", man, dsl, {"$n": int(m.group("n"))})
    if _BLINK.fullmatch(body):
        return mixed_mana.shape("exileUpToOneUntilOwnersEndStep", man, dsl, {})
    if _ONE_EACH.fullmatch(body):
        return mixed_mana.shape("sacrificeAllButOneEach", man, dsl, {})
    if _TOKEN.fullmatch(body):
        effects = (read(body).get("spell") or {}).get("effects", [])
        if len(effects) != 1 or effects[0].get("node") != "createToken":
            return None
        implemented = (man.get("v06", {}).get("abilityKinds", {}).get("activated", {}).get("effectsImplemented", []))
        if "createToken" not in implemented:
            return Refused("loyalty_ability", "the pinned manifest cannot create a token from an activated ability")
        return effects
    return None


def read(s: str, man: dict, dsl: str, read_sentence: Callable[[str], dict]) -> dict | Refused | None:
    """One text of P200-P204 as {"ability": ...}, a refusal, or None."""
    if not dsl_at_least(dsl, SINCE):
        return None
    if _LIMIT.fullmatch(s):
        return _static("attackLimit", man, dsl, {"$n": 1})
    if _INSTANT.fullmatch(s):
        return _static("loyaltyAtInstantSpeed", man, dsl, {})
    if not (m := _LOYALTY.fullmatch(s)):
        return None
    walkers = man.get("v06", {}).get("planeswalkers")
    if not walkers or not dsl_at_least(dsl, walkers["since"]):
        return Refused("loyalty_ability", "the pinned manifest has no planeswalkers at this stamp")
    effects = _effects(m.group("body"), man, dsl, read_sentence)
    if effects is None or isinstance(effects, Refused):
        return effects
    amount = int(m.group("n")) * (-1 if m.group("sign") in ("-", "−") else 1)
    return {"ability": {"kind": "activated", "costs": [{"cost": walkers["cost"], walkers["costField"]: amount}],
                        "effects": effects}}


_JOINED = tuple(re.compile(r"[+−-]?[0-9]+: " + rx.pattern) for rx in (_COUNTER, _TAPPED, _BLINK, _ONE_EACH))


def join(marked: list[tuple[str, bool]], dsl: str) -> list[tuple[str, bool]]:
    """A loyalty ability of two sentences, as one text."""
    return token_copy.joined_runs(marked, _JOINED) if dsl_at_least(dsl, SINCE) else marked
