"""Destroying what was chosen (DSL 0.46; manifest `v06.abilityShapes`).

P205  When ~ enters, starting with you, each player may choose an <type or type> you don't control. Destroy each
      permanent chosen this way.
P206  Destroy up to one target artifact, enchantment, or tapped creature. Then if you control an artifact and an
      enchantment, create <a token>.
"""

from __future__ import annotations

import re
from collections.abc import Callable

from . import mixed_mana, token_copy
from .search import Refused
from .version import dsl_at_least

SINCE = "0.46"
_EACH_CHOOSES = re.compile(r"When (?:~|this creature) enters, starting with you, each player may choose an? "
                           r"(?P<a>artifact|enchantment|creature|land|planeswalker)(?: or "
                           r"(?P<b>artifact|enchantment|creature|land|planeswalker))? you don't control\. Destroy each "
                           r"permanent chosen this way\.")
_SLASH = re.compile(r"Destroy up to one target artifact, enchantment, or tapped creature\. Then if you control an "
                    r"artifact and an enchantment, (?P<token>create an? [^.]+ creature token(?: with [a-z ]+)?)\.")


def read(s: str, man: dict, dsl: str, read_sentence: Callable[[str], dict]) -> dict | Refused | None:
    """One text of P205-P206 as {"ability": ...} or {"spell": ...}, a refusal, or None."""
    if not dsl_at_least(dsl, SINCE):
        return None
    if m := _EACH_CHOOSES.fullmatch(s):
        types = [w.capitalize() for w in m.group("a", "b") if w]
        effects = mixed_mana.shape("destroyChosenByEachPlayer", man, dsl, {"$cardTypes": types})
        if isinstance(effects, Refused):
            return effects
        return {"ability": {"kind": "triggered", "trigger": {"on": "entersBattlefield", "source": {"self": True}},
                            "effects": effects}}
    if m := _SLASH.fullmatch(s):
        token = m.group("token")
        made = (read_sentence(token[0].upper() + token[1:] + ".").get("spell") or {}).get("effects", [])
        if len(made) != 1 or made[0].get("node") != "createToken":
            return None
        rows = man.get("v06", {}).get("abilityShapes", {}).get("shapes", [])
        row = next((r for r in rows if r["name"] == "destroyUpToOneThenToken" and dsl_at_least(dsl, r["since"])), None)
        if row is None:
            return Refused("ability_shape", "the pinned manifest has no shape destroyUpToOneThenToken at this stamp")
        destroy, shaped = row["effects"]
        condition = {**shaped["if"], "types": ["Artifact", "Enchantment"]}
        token_effect = {"count": 1, **made[0]}                # the token reader leaves one token's count unwritten
        if set(token_effect) | {"if"} != set(shaped):
            return Refused("ability_shape", "the token does not have the fields destroyUpToOneThenToken names")
        return {"spell": {"targets": row["targets"], "effects": [destroy, {**token_effect, "if": condition}]}}
    return None


def join(marked: list[tuple[str, bool]], dsl: str) -> list[tuple[str, bool]]:
    """Each text of two sentences, as one."""
    return token_copy.joined_runs(marked, (_EACH_CHOOSES, _SLASH)) if dsl_at_least(dsl, SINCE) else marked
