"""Triggers on something other than the card itself entering (ruling COMPILER-2026-11-28-726f174 item 2, O-19).

"Whenever another creature you control enters, ..." and its siblings -> a triggered ability with
`trigger: {on: entersBattlefield, source: <selector>}` (and `oneOrMore: true` for "one or more ... enter").
Pattern P052 (`patterns.py`) is the one regex; this module reads its parts. The grammar is the general wording:

    Whenever <head> <noun phrase> enters[ the battlefield], <effect>.        head: another | a | an
    Whenever one or more [other] <plural noun phrase> enter[ the battlefield], <effect>.

    noun phrase: [nontoken] [legendary|basic] [non<type>]... <noun> [token] [you control | an opponent controls]
                 [with <power|toughness|mana value> N or (less|greater)]
    noun:        a card type the manifest's selector names (creature, artifact, ...), "permanent", or a subtype
                 (one or more: the type + "s", "permanents", "tokens", or the subtype plural from `plurals`)
    effect:      you gain N life | draw a card / draw N cards | you lose N life | each opponent loses N life
                 | each player loses N life | (~ | this <permanent word>) deals N damage to (each opponent |
                 each player | you)

Every word is read or nothing is built: an unread word ("white", "your team", "it") leaves the sentence
as residue, so the card is refused (C4). The names of types, supertypes and subtypes come from the pinned manifest
(C3). A sentence read in full whose source or effect the manifest cannot say is refused by name (`Refused`), never
emitted with a part dropped:
  * `trigger_watcher_field` -- the selector uses a field the manifest's `v06.watcherSource.fields` lacks, or one
    the selector table does not allow at position `triggerSource` (0.3.19: `stats`, so "with power 2 or less").
    A subtype plural is only the `plurals` table's spelling; one it cannot spell is unread (residue), never guessed;
  * `trigger_watcher_event` -- `entersBattlefield` is not a watcher event, or `trigger.oneOrMore` is absent;
  * `trigger_watcher_effect` -- the effect's player word is not in `v06.triggerShapes[<node>]`.
`named` filters and shuffle `none` are not read here (ruling: they stay out). "you may" is stripped before the pattern runs
(`optional.py`); it becomes `optional` on the effect.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from . import plurals
from .search import Refused
from .version import ENGINE_VERSION, dsl_at_least

_ROOT = Path(__file__).resolve().parents[1]

# The one regex P052 uses, so a sentence it does not read never reaches the builder (the C8 audit).
REGEX = (r"^Whenever (?P<head>another|an?|one or more(?: other)?) (?P<np>[A-Za-z][A-Za-z0-9' -]*?)"
         r" (?P<verb>enters|enter)(?: the battlefield)?, (?P<body>[^.]+)\.$")

_NUMBERS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
            "eight": 8, "nine": 9, "ten": 10}
_STAT = {"power": "power", "toughness": "toughness", "mana value": "manaValue"}
_SELF = r"(?:~|this (?:creature|artifact|enchantment|land|permanent))"
_N = r"(\d+|one|two|three|four|five|six|seven|eight|nine|ten)"
# (regex over the effect clause, node, player word) -- the player word is checked against v06.triggerShapes.
_EFFECTS: list[tuple[str, str, str | None]] = [
    (rf"you gain {_N} life", "gainLife", "you"),
    (r"draw (a card|one card|two cards|three cards|\d+ cards)", "draw", "you"),
    (rf"you lose {_N} life", "loseLife", "you"),
    (rf"each opponent loses {_N} life", "loseLife", "eachOpponent"),
    (rf"each player loses {_N} life", "loseLife", "eachPlayer"),
    (rf"{_SELF} deals {_N} damage to (each opponent|each player|you|itself)", "damage", None),
]
# "itself" is the card (`self`), a triggered damage word since DSL 0.23 (engine 0.3.30, `triggerShapesSince`).
_DAMAGE_TO = {"each opponent": "eachOpponent", "each player": "eachPlayer", "you": "you", "itself": "self"}


@lru_cache(maxsize=1)
def _manifest() -> dict:
    return json.loads((_ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))


def _number(tok: str) -> int | None:
    tok = tok.lower()
    if tok.isdigit():
        return int(tok) if int(tok) >= 1 else None
    return _NUMBERS.get(tok)


def parse_source(np: str, many: bool, other: bool, manifest: dict | None = None) -> dict | None:
    """The noun phrase -> a `triggerSource` selector, or None when any word is unread.

    `many`: the noun is plural ("one or more ..."). Nothing is checked about the engine here except the
    vocabulary (types, supertypes, subtypes); see `source_refusal`."""
    v06 = (manifest or _manifest())["v06"]
    fields = v06["selector"]["fields"]
    types = {t.lower(): t for t in fields["types"]["values"]}
    supers = {t.lower(): t for t in fields["supertypes"]["values"]}
    subs = {s: s for s in v06["subtypes"]}
    sel: dict = {"of": "permanent"}
    if other:
        sel["other"] = True
    rest = np
    m = re.fullmatch(r"(.+?) with (power|toughness|mana value) (\d+) or (less|greater)", rest)
    if m:
        rest = m.group(1)
        sel["stats"] = [{"stat": _STAT[m.group(2)], "op": "<=" if m.group(4) == "less" else ">=",
                         "value": int(m.group(3))}]
    for suffix, who in ((" you control", "you"), (" an opponent controls", "opponent")):
        if rest.endswith(suffix):
            rest = rest[: -len(suffix)]
            sel["controller"] = who
            break
    words = rest.split(" ")
    if words and words[0] == "nontoken":
        words.pop(0)
        sel["token"] = False
    while words and words[0] in supers:
        sel.setdefault("supertypes", []).append(supers[words.pop(0)])
    while words and words[0].startswith("non") and words[0][3:] in types:
        sel.setdefault("notTypes", []).append(types[words.pop(0)[3:]])
    plural = many
    if len(words) == 2 and words[1] == ("tokens" if many else "token") and "token" not in sel:
        sel["token"] = True                             # "creature token(s)": the noun before it is singular
        words, plural = words[:1], False
    if len(words) != 1:
        return None
    noun = words[0]
    if plural:
        if noun == "tokens" and "token" not in sel:
            sel["token"] = True
            return sel
        if noun == "permanents":
            return sel
        if noun.endswith("s") and noun[:-1] in types:
            sel["types"] = [types[noun[:-1]]]
            return sel
        sub = plurals.singular_of(noun, plurals.build_table(v06["subtypes"]))
        if sub is not None:
            sel["subtypes"] = [sub]
            return sel
        return None
    if noun == "permanent":
        return sel
    if noun in types:
        sel["types"] = [types[noun]]
        return sel
    if noun in subs:
        sel["subtypes"] = [noun]
        return sel
    return None


def source_refusal(sel: dict, many: bool, manifest: dict | None = None,
                   event: str = "entersBattlefield", dsl: str | None = None) -> Refused | None:
    """Why the pinned manifest cannot say this watcher (named), or None when it can. A field that joined the watcher
    later (`watcherSource.fieldsSince`, 0.3.37) or a position that a field gained later (`positionsSince`) counts only
    from that DSL minor on."""
    man = manifest or _manifest()
    dsl = dsl or man["dsl"]
    v06 = man["v06"]
    ws = v06.get("watcherSource")
    if not ws or event not in ws.get("events", []) or event not in man.get("triggerEvents", []):
        return Refused("trigger_watcher_event", f"the pinned manifest has no watcher for {event}")
    trig = v06["abilityKinds"]["triggered"]["fields"]["trigger"]["fields"]
    if many and "oneOrMore" not in trig:
        return Refused("trigger_watcher_event", "the pinned manifest has no trigger.oneOrMore")
    if sel.get("of") != ws.get("of"):
        return Refused("trigger_watcher_field", f"of {sel.get('of')!r}: the watcher watches {ws.get('of')!r}")
    fields = v06["selector"]["fields"]
    later = ws.get("fieldsSince", {})
    for f in sorted(sel):
        spec = fields.get(f, {})
        known = f in ws.get("fields", []) or (f in later and dsl_at_least(dsl, later[f]))
        pos_since = spec.get("positionsSince", {}).get("triggerSource")
        if not known or "triggerSource" not in spec.get("positions", []) \
                or (pos_since is not None and not dsl_at_least(dsl, pos_since)):
            return Refused("trigger_watcher_field", f"{f}: not a watcher field at triggerSource in the pinned manifest")
    return None


def build_effect(body: str, manifest: dict | None = None, dsl: str | None = None) -> dict | Refused | None:
    """The effect clause -> one effect node, a `Refused`, or None when unread. A word that joined a node's
    `triggerShapes` list later (`triggerShapesSince["<node>.<word>"]`, 0.3.30) is refused before that DSL minor."""
    man = manifest or _manifest()
    v06 = man["v06"]
    dsl = dsl or man["dsl"]
    shapes = v06.get("triggerShapes", {})
    for rx, node, who in _EFFECTS:
        m = re.fullmatch(rx, body, re.IGNORECASE)
        if not m:
            continue
        if node == "draw":
            tok = m.group(1).lower().split(" ")[0]
            n = _number(tok)
            eff = {"node": "draw", "target": who, "count": n}
        elif node == "damage":
            n = _number(m.group(1))
            who = _DAMAGE_TO[m.group(2).lower()]
            eff = {"node": "damage", "target": who, "amount": n}
        else:
            n = _number(m.group(1))
            eff = {"node": node, "target": who, "amount": n}
        if n is None:
            return None
        since = v06.get("triggerShapesSince", {}).get(f"{node}.{who}")
        if who not in shapes.get(node, []) or (since is not None and not dsl_at_least(dsl, since)):
            return Refused("trigger_watcher_effect", f"{node} to {who!r}: not in the pinned manifest's triggerShapes"
                                                     f" at DSL {dsl}")
        return eff
    return None


def build_watcher_enters(m: re.Match, manifest: dict | None = None, dsl: str | None = None) -> dict | Refused | None:
    """A REGEX match -> the triggered ability, a `Refused`, or None when any word is unread."""
    head, np, verb = m.group("head").lower(), m.group("np"), m.group("verb").lower()
    many = head.startswith("one or more")
    if many != (verb == "enter"):                       # "a creature enter", "one or more creatures enters"
        return None
    other = head == "another" or head.endswith(" other")
    sel = parse_source(np, many, other, manifest)
    if sel is None:
        return None
    effect = build_effect(m.group("body"), manifest)
    if effect is None:
        return None
    refusal = source_refusal(sel, many, manifest, dsl=dsl)
    if refusal is not None:
        return refusal
    if isinstance(effect, Refused):
        return effect
    trigger: dict = {"on": "entersBattlefield", "source": sel}
    if many:
        trigger["oneOrMore"] = True
    return {"kind": "triggered", "trigger": trigger, "effects": [effect]}
