"""Cost modifiers (ruling COMPILER-2026-11-29-fb9e670 item 2, engine 0.3.21, DSL 0.16).

"White spells you cast cost {1} less to cast." and its siblings -> a `costModifier` ability (position static);
"This spell costs {2} less to cast." -> the card field `costModifier` (position self). Pattern P053
(`patterns.py`) is the one regex; this module reads its parts. Only what the pinned manifest's `costModifiers`
declares is built (C3): spells only, increase or reduce, a fixed mana amount (a reduction generic only), turn
`casterTurn` / `notCasterTurn`, and the `costAffected` selector fields. The grammar is the general wording:

    [During your turn, | During turns other than yours, ]<subject> cost[s] <mana> (more|less) to cast[<turn>].
    This spell costs <mana> (more|less) to cast[<turn>].

    subject: [Each ]<filter> spell[s][ you cast | your opponents cast][ that's <colour>[ or <colour>]...]
             [ with <power|toughness|mana value> N or (less|greater)]
    filter:  nothing ("Spells", "Each spell"), or [<colour>] then words that are each a card type, non<type>,
             a subtype or non-<subtype> (all of them), or one list joined by "and"/"or" of card types, of
             subtypes or of colours (any of them: "Instant and sorcery spells", "Aura and Equipment spells"),
             or of non<type>s / non-<subtype>s (none of them: "Noncreature, nonland spells")
    turn:    " except during its controller's turn" (notCasterTurn), " during your turn" (casterTurn),
             " during turns other than yours" / " during an opponent's turn" (notCasterTurn)

"your turn" is the modifier's controller's turn; the manifest's `turn` is the caster's. They are the same only
for "spells you cast" and for the card's own spell, so a "your turn" condition on any other subject is refused.

Every word is read or nothing is built: an unread word ("Colorless", "Historic", "from your graveyard", "that
target ~", "of the chosen type") leaves the sentence as residue, so the card is refused (C4). A sentence read in
full that the manifest cannot say is refused by name (`Refused`), never emitted with a part dropped:
  * `cost_modifier_counted` -- "for each ..." or "{X} ... where X is" (amount `per` / `totalManaValue`: defined,
    not implemented). A sentence with a bare X never reaches this module: the missing-construct detector M01
    claims it first, as `variable_x`;
  * `cost_modifier_activated` -- "to activate" (`appliesTo: activated`: defined, not implemented);
  * `cost_modifier_floor` -- "This effect can't reduce the mana ... to less than ..." (no shape);
  * `cost_modifier_set_cost` -- "costs three mana to cast" (Trinisphere: no shape);
  * `cost_modifier_colored_reduction` -- a reduction by coloured or {C} mana (`reductionGenericOnly`);
  * `cost_modifier_condition` -- a condition the `turn` field cannot say ("if ...", "as long as ...", another
    "During ...," clause, "your turn" on a subject that is not "spells you cast");
  * `cost_modifier_affected` -- a selector field that is not a `costAffected` field of the pinned manifest
    (a supertype, `stats` for "with mana value 6 or greater");
  * `cost_modifier_shape` -- the pinned manifest has no `costModifier` kind, no `selfCostModifier`, or lacks the
    direction, the turn or `appliesTo: spell`.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from .search import Refused
from .version import ENGINE_VERSION

_ROOT = Path(__file__).resolve().parents[1]

# The one regex P053 uses, so a sentence it does not read never reaches the builder (the C8 audit). Three
# alternatives: the modifier sentence itself, the "can't reduce ... to less than" floor, the "costs N mana" effect.
_MANA = r"(?:\{[^{}\s]+\})+"
REGEX = (r"^(?:"
         rf"(?P<pre>(?:(?:During|If|As long as) [^,]+, )?)(?P<subj>[^.]*?) (?P<verb>costs|cost) (?P<amt>{_MANA})"
         r" (?P<dir>more|less) to (?P<what>cast|activate)(?P<tail>[^.]*)"
         r"|(?P<floor>This effect can't reduce the (?:mana|amount of mana) [^.]*)"
         r"|(?P<set>[^.]*\bcosts (?:one|two|three|four|five|\d+) mana to cast\b[^.]*)"
         r")\.$")

_COLOUR = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}
_STAT = {"power": "power", "toughness": "toughness", "mana value": "manaValue"}
_CONJ = re.compile(r",? (?:and|or) |, ")
_TURN_TAIL = {
    " except during its controller's turn": ("notCasterTurn", False),
    " during your turn": ("casterTurn", True),
    " during turns other than yours": ("notCasterTurn", True),
    " during an opponent's turn": ("notCasterTurn", True),
}
_TURN_PRE = {"during your turn, ": ("casterTurn", True), "during turns other than yours, ": ("notCasterTurn", True)}


@lru_cache(maxsize=1)
def _manifest() -> dict:
    return json.loads((_ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))


def _vocab(manifest: dict) -> tuple[dict[str, str], dict[str, str], set[str]]:
    fields = manifest["v06"]["selector"]["fields"]
    return ({t.lower(): t for t in fields["types"]["values"]},
            {t.lower(): t for t in fields["supertypes"]["values"]},
            set(manifest["v06"]["subtypes"]))


def _word(w: str, types: dict, supers: dict, subs: set) -> tuple[str, str] | None:
    """One filter word -> (selector field, value), or None when unread."""
    wl = w.lower()
    if wl in _COLOUR:
        return "colors", _COLOUR[wl]
    if wl in types:
        return "types", types[wl]
    if wl.startswith("non-") and w[4:] in subs:
        return "notSubtypes", w[4:]
    if wl.startswith("non") and wl[3:] in types:
        return "notTypes", types[wl[3:]]
    if w in subs:
        return "subtypes", w
    if wl in supers:
        return "supertypes", supers[wl]
    return None


def parse_filter(words: str, manifest: dict) -> dict | None:
    """The words before "spell(s)" -> selector fields, or None when any word is unread."""
    types, supers, subs = _vocab(manifest)
    words = words.strip()
    if not words:
        return {}
    items = _CONJ.split(words)
    if len(items) > 1:                                  # one list: any of them
        if " " in "".join(items) or len(set(items)) != len(items):
            return None
        read = [_word(w, types, supers, subs) for w in items]
        if any(r is None for r in read) or len({f for f, _ in read}) != 1:
            return None
        field = read[0][0]
        if field in ("notTypes", "notSubtypes"):         # "Noncreature, nonland": none of them
            return {field: [v for _, v in read]}
        anyf = {"types": "anyTypes", "subtypes": "anySubtypes", "colors": "anyColors"}.get(field)
        return {anyf: [v for _, v in read]} if anyf else None
    sel: dict = {}
    for i, w in enumerate(words.split(" ")):           # a sequence: all of them
        r = _word(w, types, supers, subs)
        if r is None or (r[0] == "colors" and i != 0):
            return None
        if r[1] in sel.get(r[0], []):
            return None
        sel.setdefault(r[0], []).append(r[1])
    return sel


def parse_subject(subj: str, verb: str, manifest: dict) -> dict | None:
    """The subject -> a `costAffected` selector, or None when any word is unread (or the verb disagrees)."""
    m = re.fullmatch(r"(?P<each>Each )?(?P<filter>.*?)(?P<noun>spells|spell)(?P<who> you cast| your opponents cast)?"
                     r"(?: that's (?P<colours>[a-z]+(?:(?:,? (?:and|or) |, )[a-z]+)*))?"
                     r"(?: with (?P<stat>power|toughness|mana value) (?P<n>\d+) or (?P<op>less|greater))?",
                     subj, re.IGNORECASE)
    if not m:
        return None
    singular = m.group("noun").lower() == "spell"
    if singular != bool(m.group("each")) or singular != (verb.lower() == "costs"):
        return None                                     # "Each spells", "White spell you cast cost", ...
    flt = m.group("filter")
    if flt and not flt.endswith(" "):
        return None
    sel = parse_filter(flt, manifest)
    if sel is None:
        return None
    if m.group("colours"):
        if "colors" in sel or "anyColors" in sel:
            return None
        items = _CONJ.split(m.group("colours").lower())
        if any(c not in _COLOUR for c in items) or len(set(items)) != len(items):
            return None
        if len(items) > 1 and " or " not in m.group("colours").lower():
            return None                                 # "that's red and green" is all of them, not this wording
        sel["anyColors" if len(items) > 1 else "colors"] = [_COLOUR[c] for c in items]
    out: dict = {"of": "spell"}
    who = (m.group("who") or "").strip().lower()
    if who:
        out["controller"] = "you" if who == "you cast" else "opponent"
    out.update(sel)
    if m.group("stat"):
        out["stats"] = [{"stat": _STAT[m.group("stat").lower()], "op": "<=" if m.group("op").lower() == "less" else ">=",
                         "value": int(m.group("n"))}]
    return out


def _shape_refusal(manifest: dict, self_position: bool, direction: str, turn: str | None) -> Refused | None:
    v06 = manifest["v06"]
    spec = manifest.get("costModifiers")
    if not spec:
        return Refused("cost_modifier_shape", "the pinned manifest declares no costModifiers")
    position = "self" if self_position else "static"
    if position not in spec.get("positions", []):
        return Refused("cost_modifier_shape", f"position {position!r} is not in the pinned manifest's costModifiers")
    if self_position and "selfCostModifier" not in v06:
        return Refused("cost_modifier_shape", "the pinned manifest has no v06.selfCostModifier")
    if not self_position:
        kind = v06.get("abilityKinds", {}).get("costModifier")
        if not kind or not kind.get("supported"):
            return Refused("cost_modifier_shape", "the pinned manifest has no supported costModifier ability kind")
        applies = kind["fields"].get("appliesTo", {})
        if "spell" not in applies.get("implemented", applies.get("values", [])) or "spell" not in spec.get("appliesTo", []):
            return Refused("cost_modifier_shape", "appliesTo spell is not implemented in the pinned manifest")
    if direction not in spec.get("directions", []):
        return Refused("cost_modifier_shape", f"direction {direction!r} is not in the pinned manifest's costModifiers")
    if "mana" not in spec.get("amountKinds", []):
        return Refused("cost_modifier_shape", "a mana amount is not in the pinned manifest's costModifiers")
    if turn is not None and turn not in spec.get("turn", []):
        return Refused("cost_modifier_shape", f"turn {turn!r} is not in the pinned manifest's costModifiers")
    return None


def _affected_refusal(sel: dict, manifest: dict) -> Refused | None:
    allowed = set(manifest["costModifiers"].get("affected", []))
    fields = manifest["v06"]["selector"]["fields"]
    for f in sorted(sel):
        if f not in allowed or "costAffected" not in fields.get(f, {}).get("positions", []):
            return Refused("cost_modifier_affected", f"{f}: not a costAffected field in the pinned manifest")
    return None


def _turn(pre: str, tail: str) -> tuple[str | None, bool] | Refused | None:
    """(turn, needs "you") from the leading clause and the tail; a `Refused`; or None when unread."""
    turn: tuple[str | None, bool] = (None, False)
    p = pre.lower()
    if p:
        if p in _TURN_PRE:
            turn = _TURN_PRE[p]
        else:
            return Refused("cost_modifier_condition", f"{pre.strip(', ')}: the turn field cannot say it")
    t = tail.lower()
    if t:
        if re.match(r" for each\b|, where x is\b", t):
            return Refused("cost_modifier_counted", "a counted amount (per / totalManaValue) is not implemented")
        if re.match(r" (?:if|as long as|unless)\b", t):
            return Refused("cost_modifier_condition", f"{tail.strip()}: the turn field cannot say it")
        if t not in _TURN_TAIL or turn[0] is not None:
            return None
        turn = _TURN_TAIL[t]
    return turn


def build_cost_modifier(m: re.Match, manifest: dict | None = None) -> dict | Refused | None:
    """A REGEX match -> {"ability": ...} or {"self": ...} (the card field), a `Refused`, or None when unread."""
    man = manifest or _manifest()
    if m.group("floor") is not None:
        return Refused("cost_modifier_floor", "a floor on a cost reduction has no shape in the pinned manifest")
    if m.group("set") is not None:
        return Refused("cost_modifier_set_cost", "a spell that costs a set amount has no shape in the pinned manifest")
    subj = re.sub(r"^[A-Z][a-z]+(?: [a-z]+)* — ", "", m.group("subj"))     # an ability word: "Strive — "
    amount, direction = m.group("amt").upper(), {"more": "increase", "less": "reduce"}[m.group("dir").lower()]
    if m.group("what").lower() == "activate" or re.match(r"this ability\b", subj, re.IGNORECASE):
        return Refused("cost_modifier_activated", "appliesTo activated is not implemented in the pinned manifest")
    turn = _turn(m.group("pre"), m.group("tail"))
    if turn is None or isinstance(turn, Refused):
        return turn
    if "X" in amount:
        return Refused("cost_modifier_counted", "an {X} amount (totalManaValue) is not implemented")
    if not re.fullmatch(man["v06"]["manaPattern"], amount):
        return None
    self_position = subj.lower() == "this spell"
    if self_position:
        if m.group("verb").lower() != "costs":
            return None
        sel = None
    else:
        sel = parse_subject(subj, m.group("verb"), man)
        if sel is None:
            return None
        if turn[1] and sel.get("controller") != "you":
            return Refused("cost_modifier_condition", "'your turn' is the caster's turn only for spells you cast")
    refusal = _shape_refusal(man, self_position, direction, turn[0])
    if refusal is not None:
        return refusal
    if direction == "reduce" and man.get("costModifiers", {}).get("reductionGenericOnly") \
            and re.search(r"\{[WUBRGC]\}", amount):
        return Refused("cost_modifier_colored_reduction", "a reduction by coloured or {C} mana is not implemented")
    body: dict = {"direction": direction, "amount": {"mana": amount}}
    if turn[0] is not None:
        body["turn"] = turn[0]
    if self_position:
        return {"self": body}
    refusal = _affected_refusal(sel, man)
    if refusal is not None:
        return refusal
    return {"ability": {"kind": "costModifier", "appliesTo": "spell", **body, "affected": sel}}
