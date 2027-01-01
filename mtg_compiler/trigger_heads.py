"""Trigger phrases no other reader knows (ruling COMPILER-2027-01-01-costs-and-triggers 3), for `joined_parts._Reader.head`.

  At the beginning of combat on your turn             beginningOfCombat, yours; also in a turn without an attack (507.1)
  At the beginning of the | each end step             endStep of every player's turn (513.1)
  At the beginning of each | each player's upkeep     upkeep of every player's turn
  At the beginning of your first main phase           firstMainPhase, yours (505.1a)
  Whenever you cast | a player casts | an opponent casts a[n] [historic | <colour>] spell
                                                      castSpell; "a player" includes you (601.2i)
  Whenever ~ deals damage to an opponent | a player   dealsDamage of any kind, not only combat damage (120)
  Whenever ~ attacks and isn't blocked                attacksUnblocked (509.3g)
  Whenever a | another <subtype> | nontoken creature [you control | an opponent controls] enters | dies
  Whenever a | another [nontoken] <subtype> or <subtype> [creature] [you control | an opponent controls] enters | dies

Every word is read or nothing is (C4): "that player", "during your turn", "or a planeswalker" stay unread. Whether the engine
has the event or the field is `ManifestOracle`'s question."""

from __future__ import annotations

import re

from .object_phrases import COLORS

_SELF = r"(?:~|this (?:creature|artifact|enchantment|land|permanent|Aura|Equipment|Vehicle))"
_ANYONE = {"of": "any"}
_YOU = {"controller": "you", "of": "any"}
_PHASES = {
    "combat on your turn": ("beginningOfCombat", _YOU),
    "the end step": ("endStep", _ANYONE), "each end step": ("endStep", _ANYONE),
    "each upkeep": ("upkeep", _ANYONE), "each player's upkeep": ("upkeep", _ANYONE),
    "your first main phase": ("firstMainPhase", _YOU),
}
_CAST = re.compile(r"Whenever (?P<who>you cast|a player casts|an opponent casts) an? (?:(?P<what>[a-z]+) )?spell")
_CASTER = {"you cast": {"controller": "you"}, "a player casts": {}, "an opponent casts": {"controller": "opponent"}}
_DAMAGE = re.compile(rf"Whenever {_SELF} deals damage to (?P<to>an opponent|a player)")
_UNBLOCKED = re.compile(rf"Whenever {_SELF} attacks and isn't blocked")
_GROUP = re.compile(r"Whenever (?P<head>another|an?) (?P<sub>[A-Z][A-Za-z'-]+|nontoken) creature(?P<who> you control| an opponent controls)?"
                    r" (?P<event>enters|dies)")


_EVENTS = {"enters": "entersBattlefield", "dies": "dies"}
_KINDS = re.compile(r"Whenever (?P<head>another|an?) (?P<nontoken>nontoken )?(?P<a>[A-Z][A-Za-z'-]+) or (?P<b>[A-Z][A-Za-z'-]+)"
                    r"(?P<what> creature)?(?P<who> you control| an opponent controls)? (?P<event>enters|dies)")


def read(head: str, man: dict) -> dict | None:
    """The phrase before the first comma -> the trigger, or None."""
    m = re.fullmatch(r"At the beginning of (.+)", head)
    if m:
        found = _PHASES.get(m[1])
        return found and {"on": found[0], "source": dict(found[1])}
    m = _CAST.fullmatch(head)
    if m:
        what = m["what"]
        if what is not None and what != "historic" and what not in COLORS:
            return None
        said = {} if what is None else {"historic": True} if what == "historic" else {"colors": [COLORS[what]]}
        return {"on": "castSpell", "source": {"of": "spell", **_CASTER[m["who"]], **said}}
    m = _DAMAGE.fullmatch(head)
    if m:
        who = {"of": "player", **({"controller": "opponent"} if m["to"] == "an opponent" else {})}
        return {"on": "dealsDamage", "source": {"self": True}, "recipient": who}
    if _UNBLOCKED.fullmatch(head):
        return {"on": "attacksUnblocked", "source": {"self": True}}
    m = _GROUP.fullmatch(head)
    if m and (m["sub"] == "nontoken" or m["sub"] in man["v06"]["subtypes"]):
        source = {"of": "permanent", "types": ["Creature"],
                  **({"token": False} if m["sub"] == "nontoken" else {"subtypes": [m["sub"]]})}
        if m["head"] == "another":
            source["other"] = True
        if m["who"]:
            source["controller"] = "you" if m["who"] == " you control" else "opponent"
        return {"on": _EVENTS[m["event"]], "source": source}
    m = _KINDS.fullmatch(head)
    if m and m["a"] != m["b"] and {m["a"], m["b"]} <= set(man["v06"]["subtypes"]):
        return {"on": _EVENTS[m["event"]], "source": {
            "of": "permanent", "anySubtypes": [m["a"], m["b"]], **({"types": ["Creature"]} if m["what"] else {}),
            **({"token": False} if m["nontoken"] else {}), **({"other": True} if m["head"] == "another" else {}),
            **({"controller": "you" if m["who"] == " you control" else "opponent"} if m["who"] else {})}}
    return None
