"""A one-turn spell on target creature (ruling COMPILER-2026-12-10-26360b0-repin-0.3.35 item 4; engine 0.3.35, DSL v0.24).

Engine 0.3.35 adds two `spellTriples` rows, `{pump, targetCreature, targetCreature}` and `{grantKeyword, targetCreature,
targetCreature}`, and `pump` to `v06.abilityKinds.spell.effectsImplemented`. P065 reads them:

  Target creature gets +N/+M until end of turn.         -> spell {targets: targetCreature, effects: [pump N/M untilEndOfTurn]}
  Target creature gains <keyword list> until end of turn. -> spell {targets: targetCreature, effects: [grantKeyword keywords]}

Fixed whole numbers only. Refused by name: `spell_target_creature` (the manifest has no such row, or no spell `pump`).
Not read here, and refused elsewhere: a computed amount ("+X/+X ... where X is", `variable_x`); a group pump ("Creatures you
control get +N/+M until end of turn", P023, which the oracle judges unsupported because `spellTriples` has no group row);
"gets ... and gains ...", a negative pump, a duration other than "until end of turn".
"""

from __future__ import annotations

import re

from .search import Refused

REGEX = r"^Target creature (?:gets \+(?P<p>\d+)/\+(?P<t>\d+)|gains (?P<kw>[a-z ,']+)) until end of turn\.?$"

TARGET = {"mode": "target", "of": "permanent", "types": ["Creature"]}


def _has_row(manifest: dict, node: str) -> bool:
    return any(r.get("node") == node and r.get("target") == "targetCreature" and r.get("targets") == "targetCreature"
               for r in manifest.get("spellTriples", []))


def build(m: re.Match, manifest: dict, keyword_tokens) -> dict | Refused | None:
    """P065 -> {"spell": ...}, a `Refused`, or None (a word unread). `keyword_tokens` is patterns.grantable_keyword_tokens."""
    if m.group("kw") is not None:
        tokens = keyword_tokens(m.group("kw"))
        if tokens is None or len(set(tokens)) != len(tokens):
            return None
        node, effect = "grantKeyword", {"node": "grantKeyword", "keywords": tokens, "duration": "untilEndOfTurn",
                                        "target": dict(TARGET)}
    else:
        node, effect = "pump", {"node": "pump", "target": dict(TARGET), "power": int(m.group("p")),
                                "toughness": int(m.group("t")), "duration": "untilEndOfTurn"}
    spell = manifest["v06"]["abilityKinds"].get("spell", {})
    if not _has_row(manifest, node) or node not in spell.get("effectsImplemented", []):
        return Refused("spell_target_creature", f"the pinned manifest has no spell `{node}` on target creature (`spellTriples`)")
    return {"spell": {"targets": "targetCreature", "effects": [effect]}}
