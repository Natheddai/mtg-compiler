"""Tokens and "sacrifice it" from triggers (ruling COMPILER-2026-12-03-28d0a7a item 2; engine 0.3.27, DSL v0.20).

Engine 0.3.27 runs a triggered `createToken` (target `you`), lets `createToken` carry `colors` and its own `abilities`
(111.3: judged like a card's), and runs `sacrifice` on `self` in a triggered ability. Two effect clauses, read here and
used by the trigger patterns (`events.py`: P058 and P059; `amounts.py`: P054/P055 for "... for each"):

  create a|an|one|two|...|N <P>/<T> [<colours>] <Subtype>... creature token[s] [with <keywords>] [with "<ability>"]
      -> {"node":"createToken", "name": "<Subtypes>", "power", "toughness", "types":["Creature"], "subtypes",
          ["colors"], ["keywords"], ["count"], ["abilities"], "target": "you"}
  create ... token[s] ... for each <permanents>            -> `count` is a computed amount (`amounts.parse_amount`)
  sacrifice ~ | sacrifice it                               -> {"node":"sacrifice","target":"self"}

The quoted ability is read by the same sentence reader a card's text goes through (`patterns.parse_text`, with "this
token" read as the card-itself word `~`), and must come out as exactly one ability with nothing left over. A token
ability that reader cannot read leaves the whole sentence unread (C4); one the manifest rejects is refused by name.
"sacrifice it" is read only after a self trigger: after a watcher "it" is the watched creature, so only "sacrifice ~"
is read there.

Refused by name (never emitted with a part dropped): `token_effect` (the manifest has no triggered `createToken` in
this DSL, or not for the target `you`), `token_type` (a type the engine does not implement), `token_colors`,
`token_abilities` (the manifest has no `abilities` slot), `trigger_sacrifice` (no `sacrifice` on `self`).
Not read: "you may", a count of X, a token with a cost-bearing keyword (ward), a predefined token other than via its
own pattern (Treasure is P035), tokens that are copies, "tapped and attacking", "attached to".
"""

from __future__ import annotations

import re

from .search import Refused
from .version import dsl_at_least

COUNT_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
               "eight": 8, "nine": 9, "ten": 10}
COLOURS = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}
_N = "(?:" + "|".join(sorted(COUNT_WORDS, key=len, reverse=True)) + r"|\d+)"

# The whole clause. `tail` is what follows "token(s)": with-keywords, a quoted ability, "for each <np>".
_TOKEN = re.compile(rf"create (?P<n>{_N}) (?P<p>\d+)/(?P<t>\d+) (?P<desc>[^\"]+?) tokens?(?P<tail>.*)\Z", re.I | re.S)
_TAIL = re.compile(r'(?: with (?P<kw>[a-z][a-z ,]*?))?(?: (?:with|and) "(?P<ab>[^"]+?)")?(?: for each (?P<np>[^"]+))?\Z')
_TAIL_KW_SEP = re.compile(r", and |, | and ")


def dsl_minor(dsl: str) -> int:
    return int(str(dsl).split(".")[1])


def mentions_token(body: str) -> bool:
    return bool(re.match(r"create \S+ \d+/\d+ ", body, re.I))


def _since_ok(manifest: dict, kind: str, node: str, dsl: str) -> bool:
    """`effectsImplementedSince` (0.3.27): a node implemented only from a later minor is not emitted before it."""
    since = manifest["v06"]["abilityKinds"][kind].get("effectsImplementedSince", {}).get(node)
    return since is None or dsl_minor(dsl) >= dsl_minor(since)


def sacrifice_self(body: str, manifest: dict, dsl: str, *, it_ok: bool) -> dict | Refused | None:
    """"sacrifice ~" (and "sacrifice it" after a self trigger) -> a sacrifice on self, or None when the clause is another."""
    if body.lower() not in (("sacrifice ~", "sacrifice it") if it_ok else ("sacrifice ~",)):
        return None
    tr = manifest["v06"]["abilityKinds"]["triggered"]
    if "sacrifice" not in tr.get("effectsImplemented", []) or "self" not in manifest["v06"].get("triggerShapes", {}).get(
            "sacrifice", []) or not _since_ok(manifest, "triggered", "sacrifice", dsl):
        return Refused("trigger_sacrifice", "the pinned manifest has no triggered `sacrifice` on `self`")
    return {"node": "sacrifice", "target": "self"}


def _description(desc: str, slots: dict) -> tuple[list[str], list[str], list[str]] | Refused | None:
    """"red and green Dragon Spirit creature" -> (colors, subtypes, types), None when a word is not understood."""
    words = [w for w in re.split(r"[ ,]+", desc.strip()) if w]
    colors: list[str] = []
    while words:
        w = words[0].lower()
        if w in COLOURS:
            colors.append(COLOURS[w])
        elif w == "colorless" or (w == "and" and colors and len(words) > 1 and words[1].lower() in COLOURS):
            pass
        else:
            break
        words.pop(0)
    types: list[str] = []
    while words and words[-1].islower() and words[-1].capitalize() in slots["types"]["values"]:
        types.insert(0, words.pop().capitalize())
    subtypes = words
    if not types or not subtypes or not all(w[0].isupper() and w.isalpha() for w in subtypes):
        return None
    if len(set(colors)) != len(colors):
        return None
    return colors, subtypes, types


def read_token_ability(text: str, dsl: str) -> dict | Refused | None:
    """A token's quoted ability text -> one ability, read by the card sentence reader; None when it reads otherwise."""
    from .patterns import parse_text          # the card reader itself; imported late (patterns imports this module's users)
    src = re.sub(r"\bthis (?:token|creature)\b", "~", text.strip(), flags=re.I)
    abilities, spell, modes, residue, missing = parse_text(src, dsl)
    if residue or modes or spell or len(abilities) != 1:
        return None
    for m in missing:
        return Refused(m.get("construct", "token_abilities"), m.get("proposedNodeShape", {}).get("note", ""))
    return abilities[0]


def build_token(body: str, owner: str, manifest: dict, dsl: str, *, amounts_mod=None) -> tuple[dict, str] | Refused | None:
    """One "create ... token" clause -> (createToken effect, spell `targets` envelope), a `Refused`, or None.

    owner: "triggered" or "spell" (the amount gate of `amounts.parse_amount` is the manifest's `computedOwners`)."""
    m = _TOKEN.fullmatch(body.strip())
    if not m:
        return None
    if owner not in ("triggered", "spell"):
        return Refused("token_effect", f"a createToken in a {owner} ability is not read")
    v06 = manifest["v06"]
    slots = v06["effects"]["createToken"]["slots"]
    tail = _TAIL.fullmatch(m.group("tail"))
    if tail is None:
        return None
    n = COUNT_WORDS[m.group("n").lower()] if m.group("n").lower() in COUNT_WORDS else int(m.group("n"))
    if n < 1:
        return None
    parsed = _description(m.group("desc"), slots)
    if parsed is None:
        return None
    colors, subtypes, types = parsed
    # ---- manifest gates (C3)
    if owner == "triggered":
        tr = v06["abilityKinds"]["triggered"]
        ok = ("createToken" in tr.get("effectsImplemented", []) and "you" in manifest["v06"].get("triggerShapes", {}).get(
            "createToken", []) and _since_ok(manifest, "triggered", "createToken", dsl))
        envelope = "none"
    else:
        ok = any(t.get("node") == "createToken" and t.get("target") == "you" for t in manifest.get("spellTriples", []))
        envelope = next((t["targets"] for t in manifest.get("spellTriples", [])
                         if t.get("node") == "createToken" and t.get("target") == "you"), "none")
    if not ok:
        return Refused("token_effect", f"the pinned manifest has no {owner} createToken for the target `you`")
    if any(t not in slots["types"].get("implemented", slots["types"]["values"]) for t in types):
        return Refused("token_type", f"token type(s) {types} not implemented in the pinned manifest")
    if colors and (set(colors) - set(slots["colors"]["values"])):
        return Refused("token_colors", "a token colour is not in the pinned manifest")
    effect: dict = {"node": "createToken", "name": " ".join(subtypes), "power": int(m.group("p")),
                    "toughness": int(m.group("t")), "types": types, "subtypes": subtypes}
    if colors:
        effect["colors"] = colors
    if tail.group("kw"):
        kws = []
        for item in _TAIL_KW_SEP.split(tail.group("kw").strip()):
            kw = item.strip().replace(" ", "_")
            if kw not in slots["keywords"]["values"] or kw == "ward":
                return None
            kws.append(kw)
        effect["keywords"] = kws
    if tail.group("ab"):
        if "abilities" not in slots or not _since_ok(manifest, "triggered", "createToken", dsl) \
                or not dsl_at_least(dsl, slots["abilities"].get("since", "0.0")):
            return Refused("token_abilities", "the pinned manifest has no `abilities` slot on createToken here")
        ab = read_token_ability(tail.group("ab"), dsl)
        if ab is None or isinstance(ab, Refused):
            return ab
        effect["abilities"] = [ab]
    if tail.group("np"):
        from . import amounts
        amount = amounts.parse_amount(tail.group("np"), "createToken", owner, manifest, dsl, times=n, singular_np=True)
        if amount is None or isinstance(amount, Refused):
            return amount
        effect["count"] = amount
    elif n != 1:
        effect["count"] = n
    effect["target"] = "you"
    return effect, envelope
