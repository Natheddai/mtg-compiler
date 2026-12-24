"""Cost modifiers (ruling COMPILER-2026-11-29-fb9e670 item 2, engine 0.3.21, DSL 0.16; part two below).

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

Part two (ruling f2076dc, engine 0.3.22, DSL 0.17):

    counted:   ... cost[s] <mana> (more|less) to cast for each <permanent>.          amount {mana, per}
               ... cost[s] {X} less to cast, where X is the total mana value of <permanents>.  {totalManaValue}
    <permanent>: [other] [attacking | non<type> | non-<subtype> | supertype | type | subtype]... <noun>
               (<noun>: a type, a subtype, "permanent", or "token" -- the `token` field, ruling 563b1c0)
               ( you control | your opponents control | an opponent controls | on the battlefield ); the ending
               may be left off only for attackers. Fields: the manifest's `countFields` at `effectCount`.
    This ability costs <mana> less to activate[ for each <permanent>].     the ability's own `costModifier`
    [Activated | Equip ]abilities you activate[ that target ~ | a <permanent>] cost <mana> less to activate.
    <A> spells and <B> spells ...          read as "<A> and <B> spells" (never for non<type>s: that is either one)

"This ability" is the activated ability before the sentence on its oracle line (`patterns._bind_ability_costs`).

Every word is read or nothing is built: an unread word ("Colorless", "Historic", "from your graveyard", "that
target ~" on a spell, "of the chosen type") leaves the sentence as residue, so the card is refused (C4). A
sentence read in full that the manifest cannot say is refused by name (`Refused`), never emitted with a part
dropped:
  * `cost_modifier_counted` -- a count that is not the above ("for each card in your graveyard", "historic",
    which is `notExpressible`). M01 still claims every other bare X first, as `variable_x`;
  * `cost_modifier_activated` -- any other "to activate" wording (another keyword's abilities, "abilities of
    <permanents>", "more", a condition, or no activated ability on the line);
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

from . import plurals
from .search import Refused
from .version import ENGINE_VERSION, dsl_at_least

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


_WHO = {" you control": "you", " your opponents control": "opponent", " an opponent controls": "opponent",
        " on the battlefield": None}
_PERMANENTS = re.compile(rf"(?P<body>.+?)(?P<who>{'|'.join(_WHO)})?", re.IGNORECASE)


def _noun(word: str, types: dict, subs: set, plural: bool) -> tuple[str, str] | tuple[()] | None:
    """The head noun -> (field, value), () for "permanent(s)", or None when unread."""
    wl = word.lower()
    if wl == ("permanents" if plural else "permanent"):
        return ()
    if plural:
        if wl.endswith("s") and wl[:-1] in types:
            return "types", types[wl[:-1]]
        sub = plurals.singular_of(word, plurals.build_table(subs))
        return ("subtypes", sub) if sub else None
    if wl in types:
        return "types", types[wl]
    return ("subtypes", word) if word in subs else None


def parse_permanents(phrase: str, manifest: dict, *, plural: bool) -> tuple[dict, bool] | None:
    """"[other] [adjectives] <noun>[ you control | your opponents control | on the battlefield]" ->
    (selector, whether that ending was there), or None when any word is unread. All words apply together."""
    types, supers, subs = _vocab(manifest)
    m = _PERMANENTS.fullmatch(phrase)
    words = m.group("body").split(" ")
    sel: dict = {"of": "permanent"}
    if m.group("who") and _WHO[m.group("who").lower()]:
        sel["controller"] = _WHO[m.group("who").lower()]
    if words[0].lower() == "other":
        sel["other"], words = True, words[1:]
    if not words:
        return None
    if words[-1].lower() == ("tokens" if plural else "token"):  # "creature token": the noun is the `token` field
        sel["token"], noun = True, ()
    else:
        noun = _noun(words[-1], types, subs, plural)
    if noun is None:
        return None
    for w in words[:-1]:
        if w.lower() == "attacking":
            read = ("attacking", True)
        elif w.lower() in ("token", "nontoken"):
            read = ("token", w.lower() == "token")
        else:
            read = _word(w, types, supers, subs)
        if read is None:
            return None
        field, value = read
        if isinstance(value, bool):
            if field in sel:
                return None
            sel[field] = value
        elif value in sel.get(field, []):
            return None
        else:
            sel.setdefault(field, []).append(value)
    if noun:
        if noun[1] in sel.get(noun[0], []):
            return None
        sel.setdefault(noun[0], []).append(noun[1])
    return sel, bool(m.group("who"))


def _field_ok(field: str, position: str, allowed: set, manifest: dict, dsl: str) -> bool:
    spec = manifest["v06"]["selector"]["fields"].get(field, {})
    return (field in allowed and position in spec.get("positions", [])
            and ("since" not in spec or dsl_at_least(dsl, spec["since"])))


_COUNT_FOR_EACH = re.compile(r" for each (?P<np>.+)", re.IGNORECASE)
_COUNT_TOTAL = re.compile(r", where x is the total mana value of (?P<np>.+)", re.IGNORECASE)


def _counted_amount(tail: str, amount: str, manifest: dict, dsl: str) -> dict | Refused:
    """The counted tail -> {"mana", "per"} or {"totalManaValue"}, or a `cost_modifier_counted` refusal."""
    def no(why: str) -> Refused:
        return Refused("cost_modifier_counted", why)

    each, total = _COUNT_FOR_EACH.fullmatch(tail), _COUNT_TOTAL.fullmatch(tail)
    if (each is None) == (total is None) or ("X" in amount) != bool(total) or (total and amount != "{X}"):
        return no("not 'for each <permanent>' or '{X} ..., where X is the total mana value of <permanents>'")
    phrase = (each or total).group("np")
    kind = "per" if each else "totalManaValue"
    sel = _count_selector(phrase, kind, manifest, dsl, plural=bool(total))
    if isinstance(sel, Refused):
        return sel
    return {"mana": amount, "per": sel} if each else {"totalManaValue": sel}


def _count_selector(phrase: str, kind: str, manifest: dict, dsl: str, *, plural: bool) -> dict | Refused:
    """The permanents a cost modifier counts -> the `per` / `totalManaValue` selector, or a `cost_modifier_counted`
    refusal. Shared by the counted tail above and by affinity (`build_affinity`)."""
    def no(why: str) -> Refused:
        return Refused("cost_modifier_counted", why)

    spec = manifest["v06"].get("costModifier", {})
    historic = bool(re.search(r"\bhistoric\b", phrase, re.IGNORECASE))
    if historic:                                   # 700.6; engine 0.3.57: only `true`, only in `totalManaValue`
        rule = spec.get("historic")
        if not rule or not dsl_at_least(dsl, rule["since"]) or kind != rule["at"]:
            return no("historic is read only in a total mana value (700.6)")
        phrase = re.sub(r"\bhistoric ", "", phrase, flags=re.IGNORECASE)
    if kind not in manifest["costModifiers"].get("amountKinds", []) or "countFields" not in spec:
        return no(f"the pinned manifest does not count amount {kind}")
    read = parse_permanents(phrase, manifest, plural=plural)
    if read is None:
        return no(f"unread count: {phrase}")
    sel, zoned = read
    if not zoned and not sel.get("attacking"):          # only an attacker is surely on the battlefield
        return no(f"the count names no controller or the battlefield: {phrase}")
    if sel["of"] != spec.get("countOf"):
        return no("the manifest counts another kind of object")
    for field in sorted(sel):
        if not _field_ok(field, "effectCount", set(spec["countFields"]), manifest, dsl):
            return no(f"{field}: not a count field in the pinned manifest")
    return {**sel, "historic": True} if historic else sel


AFFINITY_REGEX = r"^Affinity for (?!(?:[A-Za-z' -]* )?(?:you|your|opponents?|controls?|battlefield)\b)(?P<np>[A-Za-z' -]+)\.$"


def build_affinity(m: re.Match, manifest: dict | None = None, dsl: str | None = None) -> dict | Refused | None:
    """"Affinity for <permanents>." (CR 702.41) -> {"self": body}: the card's own `costModifier`, reduce by {1} for each
    <permanent> you control (702.41a: "This spell costs {1} less to cast for each <permanent> you control"). The same
    count as P053's "for each", so every gate is the one `_count_selector` applies, plus the card position
    (`v06.selfCostModifier`). `<permanents>` is a plural noun phrase: "enchantments", "artifacts", "basic lands",
    "Equipment". "Affinity for <permanents>" always counts the caster's own permanents, so the phrase is read as
    "<permanents> you control" and anything that already names a controller is left unread (None)."""
    man = manifest or _manifest()
    dsl = dsl or man["dsl"]
    phrase = m.group("np").strip()
    if re.search(r"\b(?:you|opponents?|battlefield)\b", phrase, re.IGNORECASE):
        return None
    refusal = _shape_refusal(man, True, "reduce", None)
    if refusal is not None:
        return refusal
    sel = _count_selector(f"{phrase} you control", "per", man, dsl, plural=True)
    if isinstance(sel, Refused):
        return sel
    return {"self": {"direction": "reduce", "amount": {"mana": "{1}", "per": sel}}}


_YOU_ACTIVATE = re.compile(r"(?:(?P<word>[a-z-]+) )?abilities you activate(?: that target (?P<target>.+))?",
                           re.IGNORECASE)
_SELF_TARGET = re.compile(r"~|this (?:creature|artifact|enchantment|land|permanent|equipment)", re.IGNORECASE)


def _targeting(phrase: str, manifest: dict, dsl: str) -> dict | None:
    if _SELF_TARGET.fullmatch(phrase):
        sel = {"self": True}
    else:
        m = re.fullmatch(r"an? (?P<np>.+)", phrase, re.IGNORECASE)
        read = parse_permanents(m.group("np"), manifest, plural=False) if m else None
        if read is None or "on the battlefield" in phrase.lower():
            return None
        sel = read[0]
    allowed = set(manifest["v06"]["selector"]["fields"])
    return sel if all(_field_ok(f, "costTargets", allowed, manifest, dsl) for f in sel) else None


def _activated(m: re.Match, subj: str, amount: str, direction: str, manifest: dict, dsl: str) -> dict | Refused:
    """The two "to activate" forms (ruling f2076dc item 4); anything else is `cost_modifier_activated`."""
    def no(why: str) -> Refused:
        return Refused("cost_modifier_activated", why)

    v06 = manifest["v06"]
    if direction != "reduce" or m.group("pre"):
        return no("only an unconditional 'cost {N} less to activate' is read")
    if not re.fullmatch(v06["manaPattern"], amount):
        return no("only a fixed mana amount, or this ability's own count, is read")
    if manifest.get("costModifiers", {}).get("reductionGenericOnly") and re.search(r"\{[WUBRGC]\}", amount):
        return Refused("cost_modifier_colored_reduction", "a reduction by coloured or {C} mana is not implemented")
    body: dict = {"direction": direction, "amount": {"mana": amount}}
    if subj.lower() == "this ability":
        spec = v06.get("costModifier", {})
        own = v06.get("abilityKinds", {}).get("activated", {}).get("fields", {}).get("costModifier")
        if own is None or "abilitySelfSince" not in spec or not dsl_at_least(dsl, spec["abilitySelfSince"]):
            return no("the pinned manifest has no activated ability costModifier field")
        if m.group("verb").lower() != "costs":
            return no("number agreement")
        if m.group("tail"):
            if not _COUNT_FOR_EACH.fullmatch(m.group("tail")):
                return no(f"unread condition: {m.group('tail').strip()}")
            counted = _counted_amount(m.group("tail"), amount, manifest, dsl)
            if isinstance(counted, Refused):
                return counted
            body["amount"] = counted
        return {"abilityCost": body}
    read = _YOU_ACTIVATE.fullmatch(subj)
    if read is None or m.group("tail") or m.group("verb").lower() != "cost":
        return no("only '<abilities> you activate[ that target ...] cost {N} less to activate' is read")
    kind = v06.get("abilityKinds", {}).get("costModifier", {})
    fields = kind.get("fields", {})
    applies = fields.get("appliesTo", {})
    if not kind.get("supported") or "activated" not in applies.get("implemented", []) \
            or "activated" not in manifest.get("costModifiers", {}).get("appliesTo", []):
        return no("appliesTo activated is not implemented in the pinned manifest")

    def declared(name: str) -> bool:
        return name in fields and ("since" not in fields[name] or dsl_at_least(dsl, fields[name]["since"]))

    ability: dict = {"kind": "costModifier", "appliesTo": "activated", **body,
                     "affected": {"of": "permanent", "controller": "you"}}
    word = (read.group("word") or "").lower()
    if word not in ("", "activated"):
        if not declared("keywordAbility") or word not in fields["keywordAbility"]["values"]:
            return no(f"{word} abilities: not a keywordAbility in the pinned manifest")
        ability["keywordAbility"] = word
    if read.group("target"):
        sel = _targeting(read.group("target"), manifest, dsl) if declared("targeting") else None
        if sel is None:
            return no(f"unread target: {read.group('target')}")
        ability["targeting"] = sel
    refusal = _affected_refusal(ability["affected"], manifest)
    return refusal if refusal is not None else {"ability": ability}


def _spell_pair(subj: str) -> tuple[str, bool]:
    """"Kithkin spells and Soldier spells ..." -> ("Kithkin and Soldier spells ...", True)."""
    m = re.fullmatch(r"(?P<a>\S+) spells and (?P<b>\S+) (?P<rest>spells\b.*)", subj, re.IGNORECASE)
    return (f"{m.group('a')} and {m.group('b')} {m.group('rest')}", True) if m else (subj, False)


def parse_subject(subj: str, verb: str, manifest: dict) -> dict | None:
    """The subject -> a `costAffected` selector, or None when any word is unread (or the verb disagrees)."""
    subj, paired = _spell_pair(subj)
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
    if paired and any(f.startswith("not") for f in sel):
        return None                                     # "noncreature spells and nonland spells" is either one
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
        if re.match(r" (?:if|as long as|unless)\b", t):
            return Refused("cost_modifier_condition", f"{tail.strip()}: the turn field cannot say it")
        if t not in _TURN_TAIL or turn[0] is not None:
            return None
        turn = _TURN_TAIL[t]
    return turn


def _graveyard_count(subj: str, amount: str, tail: str, manifest: dict, dsl: str) -> dict | None:
    """"This spell costs {1} less to cast for each creature card in your graveyard." (manifest graveyardCount)."""
    spec = manifest["v06"].get("costModifier", {}).get("graveyardCount")
    m = re.fullmatch(r" for each (?:(?P<type>artifact|creature|enchantment|land|instant|sorcery) )?card in your "
                     r"graveyard\.?", tail, re.IGNORECASE)
    if not m or not spec or not dsl_at_least(dsl, spec["since"]) or subj.lower() != "this spell" or "X" in amount:
        return None
    per = {"of": spec["of"], "zone": spec["zone"], "controller": spec["controller"]}
    if m.group("type"):
        per["types"] = [m.group("type").capitalize()]
    return {"mana": amount, "per": per}


def build_cost_modifier(m: re.Match, manifest: dict | None = None,
                        dsl: str | None = None) -> dict | Refused | None:
    """A REGEX match -> {"ability": ...}, {"self": ...} (the card field) or {"abilityCost": ...} (an activated
    ability's own field), a `Refused`, or None when unread."""
    man = manifest or _manifest()
    dsl = dsl or man["dsl"]
    if m.group("floor") is not None:
        return Refused("cost_modifier_floor", "a floor on a cost reduction has no shape in the pinned manifest")
    if m.group("set") is not None:
        return Refused("cost_modifier_set_cost", "a spell that costs a set amount has no shape in the pinned manifest")
    subj = re.sub(r"^(?![IVX]+\b)[A-Za-z][A-Za-z'-]*(?: [A-Za-z][A-Za-z'-]*)* — ", "",
                  m.group("subj"))   # an ability word of any case ("Strive — ", "Unearthly Power — "); not a chapter "II — "
    amount, direction = m.group("amt").upper(), {"more": "increase", "less": "reduce"}[m.group("dir").lower()]
    if m.group("what").lower() == "activate" or re.match(r"this ability\b", subj, re.IGNORECASE):
        if m.group("what").lower() != "activate":
            return Refused("cost_modifier_activated", "'this ability' with 'to cast' is not read")
        return _activated(m, subj, amount, direction, man, dsl)
    tail = m.group("tail")
    counted = bool(re.match(r" for each\b|, where x is\b", tail, re.IGNORECASE))
    turn = _turn(m.group("pre"), "" if counted else tail)
    if turn is None or isinstance(turn, Refused):
        return turn
    graveyard = _graveyard_count(subj, amount, tail, man, dsl) if counted else None
    if graveyard is not None:
        amount_body = graveyard
    elif counted:
        amount_body = _counted_amount(tail, amount, man, dsl)
        if isinstance(amount_body, Refused):
            return amount_body
        if "totalManaValue" in amount_body and direction != "reduce":
            return Refused("cost_modifier_counted", "only 'costs {X} less ..., where X is' is read")
    elif "X" in amount:
        return Refused("cost_modifier_counted", "a bare {X} amount with no readable count")
    else:
        amount_body = {"mana": amount}
    if "totalManaValue" not in amount_body and not re.fullmatch(man["v06"]["manaPattern"], amount):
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
    body: dict = {"direction": direction, "amount": amount_body}
    if turn[0] is not None:
        body["turn"] = turn[0]
    if self_position:
        return {"self": body}
    refusal = _affected_refusal(sel, man)
    if refusal is not None:
        return refusal
    return {"ability": {"kind": "costModifier", "appliesTo": "spell", **body, "affected": sel}}
