"""Card batch 5: computed amounts, effect lists and watcher shapes (ruling COMPILER-2026-12-18-batch5; engine 0.3.46,
DSL v0.30; COMPILER_README "Engine 0.3.44" to "Engine 0.3.46").

Every word is read from the pinned manifest (C3): `staticAmountNodes`, `amount.kinds` (`count.implementedPositionsSince`,
`keywordValue`, `statOf.params.of.implementedSince`, `eventAmount`), `filteredAffected`, `effectLists`, `optionalEffects`
(`kindsSince`, `flagsSince`), `playerOrPlaneswalker`, `triggerShapes`, the selector field `anyKeywords`, and the effect slots.
A phrase the manifest cannot say leaves the sentence unread (None -> residue) or is refused by name (`Refused`), never
emitted in part (C4). Everything here is read only at DSL 0.29 or later (statics) or 0.30 or later (effect lists, trigger
shapes), so every older output is unchanged (I13).

Sentence readers (`read`; tried after `batch4.read` leaves a sentence unread):
  P098  Equipped creature gets +N/+M for each <permanent noun> you control.      -> `modifyPT` static, `count` amounts
        Each [other] <Subtype> creature you control gets +N/+M for each point of bushido it has.
                                                  -> `modifyPT` on a filtered group, `keywordValue` amounts (D80)
  P099  Exile target creature. Its controller gains life equal to its power.  (joined by `join`)
                                                  -> a two-effect spell (`effectLists`): the move, then `gainLife` to
                                                     `targetController` by `statOf` power of the target (last known)

Trigger pieces read inside `batch2`'s trigger reader (this module supplies them; `batch2.parse_head` / `parse_effect` call
in, only at DSL 0.30 or later):
  P100  "... a|an|another <noun> you control [with <keyword>] enters"       -> `anyKeywords` on the trigger source
        "... this creature or another <noun> you control enters"            -> the same selector; the card's own noun is
                                                     checked after parsing (`resolve_self_or_another`): a card that is not
                                                     itself that noun never compiles (C4)
        "it deals damage equal to its power to <target>"                    -> `damage` by `statOf` power of `triggerObject`
        "it deals X damage to <target>, where X is the number of <nouns> you control"  -> `damage` by a `count`
  P101  "... deals combat damage to a player or planeswalker"               -> `recipient` the manifest's
                                                     `playerOrPlaneswalker.selector`
        "create that many <Predefined> tokens" after a damage trigger       -> `createToken` `count` `eventAmount`

Each wording fits one or two deck cards today (Blackblade Reforged; Takeno; Swords to Plowshares; Scourge of Valkas, Dragon
Tempest, Warstorm Surge, The Reaver Cleaver); the readers are general over the manifest's vocabulary (C8 audit).
"""

from __future__ import annotations

import json

import re

from . import amounts, batch2, batch3, batch4, grants
from .pattern_words import NUMBER
from .search import Refused
from .version import dsl_at_least

SINCE = "0.29"           # the static amount objects and the filtered group (engine 0.3.45, schema v0.29)
SINCE_LISTS = "0.30"     # effect lists, `statOf` of the trigger object, the player-or-planeswalker recipient (0.3.46)
STATIC_ID = "P098_static_for_each"
SWORDS_ID = "P099_exile_then_gain_life"
IDS = (STATIC_ID, SWORDS_ID)
KEYWORD_FILTER_EVENTS = frozenset({"attacks", "entersBattlefield"})

SELF_OR_ANOTHER = "_selfOrAnother"   # a private marker on a trigger, resolved against the card's own types (see below)

_N = NUMBER
FOR_EACH_REGEX = (rf"^Equipped creature gets \+(?P<p>\d+)/\+(?P<t>\d+) for each (?P<np>[A-Za-z' ]+? you control)\.?$")
KEYWORD_VALUE_REGEX = (rf"^Each (?P<other>other )?(?P<sub>[A-Z][a-z]+) creature you control gets \+(?P<p>\d+)/\+(?P<t>\d+)"
                       r" for each point of (?P<kw>[a-z]+) it has\.?$")
_SWORDS_FIRST = re.compile(r"^Exile target creature\.$")
_SWORDS_SECOND = re.compile(r"^Its controller gains life equal to its power\.$")
SWORDS_REGEX = (r"^(?P<verb>Exile) target creature\. Its controller gains life equal to its power\.?$")


def _v(man: dict) -> dict:
    return man["v06"]


def _since(dsl: str, since) -> bool:
    return batch3._since(dsl, since)


def _missing(ref: Refused, sentence: str) -> dict:
    return batch3._missing(ref, sentence)


def alternatives(*regexes: str) -> str:
    return batch4.alternatives(*regexes)


# ------------------------------------------------------------------------------------------------- amounts
def _amount_kind(man: dict, name: str, dsl: str, position: str | None = None) -> dict | None:
    """The manifest's amount kind `name` when it is supported at this stamp (and, for a position that joined later,
    implemented there), else None."""
    spec = _v(man).get("amount", {}).get("kinds", {}).get(name)
    if not spec or "supportedSince" not in spec or not _since(dsl, spec["supportedSince"]) \
            or not _since(dsl, spec.get("since")):
        return None
    if position is not None:
        later = spec.get("implementedPositionsSince", {}).get(position)
        listed = spec.get("implementedPositions", spec.get("positions", []))   # a kind with no list is wherever it is placed
        if position not in listed and (later is None or not _since(dsl, later)):
            return None
    return spec


def _static_amounts_ok(man: dict, dsl: str, node: str) -> Refused | None:
    san = _v(man).get("staticAmountNodes")
    sf = _v(man)["abilityKinds"]["static"]["fields"]
    if not san or not _since(dsl, san.get("since")) or node not in san.get("nodes", []):
        return Refused("static_amount", f"the pinned manifest has no amount object on a {node} static at this stamp")
    for field in ("power", "toughness"):
        if not _since(dsl, sf.get(field, {}).get("amountObjectSince", "0.99")):
            return Refused("static_amount", f"{node}.{field} takes no amount object at this stamp")
    return None


def _static_ok(man: dict, node: str, dsl: str) -> bool:
    sn = _v(man).get("staticNodes", {}).get(node)
    spec = _v(man)["abilityKinds"]["static"]["fields"]["static"]
    return sn is not None and node in spec.get("implemented", []) and _since(dsl, spec.get("valuesSince", {}).get(node))


def build_for_each(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    """P098: "Equipped creature gets +N/+M for each <noun> you control." -> a modifyPT static whose power and toughness
    are `count` amounts (a zero stays the integer 0; N greater than one is the count's `times`)."""
    bad = _static_amounts_ok(man, dsl, "modifyPT")
    if bad is not None:
        return bad
    if not _static_ok(man, "modifyPT", dsl):
        return Refused("static_amount", "the pinned manifest does not implement modifyPT")
    spec = _amount_kind(man, "count", dsl, "static")
    if spec is None:
        return Refused("static_amount", "the pinned manifest's count amount is not implemented in a static at this stamp")
    sel = amounts._count_selector(m.group("np"), spec, man, dsl, plural=False)
    if sel is None or isinstance(sel, Refused):
        return sel
    out: dict = {}
    for key, tok in (("power", m.group("p")), ("toughness", m.group("t"))):
        n = int(tok)
        if n == 0:
            out[key] = 0
        else:
            out[key] = {"kind": "count", "of": dict(sel), **({"times": n} if n != 1 else {})}
    if out["power"] == 0 and out["toughness"] == 0:
        return None
    affected = grants._affected("Equipped creature", man)
    if affected is None:
        return None
    return {"kind": "static", "static": "modifyPT", "affected": dict(affected), "duration": "indefinite", **out}


def build_keyword_value(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    """P098: "Each other <Subtype> creature you control gets +N/+M for each point of bushido it has." -> a modifyPT
    static on a filtered group, with `keywordValue` amounts (the sum of every instance of the keyword, D80)."""
    bad = _static_amounts_ok(man, dsl, "modifyPT")
    if bad is not None:
        return bad
    fa = _v(man).get("filteredAffected")
    spec = _amount_kind(man, "keywordValue", dsl, "static")
    if not fa or not _since(dsl, fa.get("since")) or "modifyPT" not in fa.get("nodes", []):
        return Refused("filtered_affected", "the pinned manifest has no filtered affected group for modifyPT")
    if spec is None or not _static_ok(man, "modifyPT", dsl):
        return Refused("static_amount", "the pinned manifest has no keywordValue amount in a static at this stamp")
    kw, sub = m.group("kw"), m.group("sub")
    if kw not in spec.get("params", {}).get("keyword", {}).get("values", []):
        return Refused("keyword_value", f"keywordValue does not count {kw!r} in the pinned manifest")
    if "affected" not in spec.get("params", {}).get("of", {}).get("values", []) or sub not in _v(man)["subtypes"]:
        return None
    affected = {"of": fa["of"], "mode": fa["mode"], "controller": "you", "types": ["Creature"], "subtypes": [sub]}
    if m.group("other"):
        affected["other"] = True
    if any(f not in fa.get("fields", []) for f in affected) \
            or not any(r in affected for r in fa.get("requiredOneOf", [])):
        return Refused("filtered_affected", "a group field is not in the pinned manifest's filteredAffected")
    amount = {"kind": "keywordValue", "keyword": kw, "of": "affected"}
    out: dict = {}
    for key, tok in (("power", m.group("p")), ("toughness", m.group("t"))):
        n = int(tok)
        out[key] = 0 if n == 0 else dict(amount) if n == 1 else None
        if out[key] is None:
            return None                      # "+2 for each point": no `times` on keywordValue (unread, C4)
    if out["power"] == 0 and out["toughness"] == 0:
        return None
    return {"kind": "static", "static": "modifyPT", "affected": affected, "duration": "indefinite", **out}


# ------------------------------------------------------------------------------------------------- P099: the effect list
def build_swords(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    """P099: "Exile target creature. Its controller gains life equal to its power." -> a spell with two effects
    in order (the manifest's `effectLists`; 608.2c) and the creature's last-known power (INT-48)."""
    el = _v(man).get("effectLists")
    if not el or not _since(dsl, el.get("since")):
        return Refused("effect_list", "the pinned manifest has no effect lists at this stamp")
    first = {"Exile": ("moveZone", {"node": "moveZone", "target": "targetCreature", "destination": "exile"})}[m.group("verb")]
    shapes = el.get("shapes", {}).get("spell", [])
    need = el.get("spellTargets", {})
    keys = [f"{first[0]}.targetCreature", "gainLife.targetController"]
    if len(keys) > el.get("maxEffects", 0) or any(k not in shapes or need.get(k) != "targetCreature" for k in keys):
        return Refused("effect_list", "the pinned manifest's effect lists do not carry this pair of effects")
    stat = _amount_kind(man, "statOf", dsl)
    if stat is None or "target" not in stat.get("params", {}).get("of", {}).get("implemented", []):
        return Refused("effect_list", "the pinned manifest has no statOf amount of the target at this stamp")
    gain = {"node": "gainLife", "target": {"of": "player", "ref": "targetController"},
            "amount": {"kind": "statOf", "stat": "power", "of": "target"}}
    return {"spell": {"targets": "targetCreature", "effects": [first[1], gain]}}


def join(marked: list[tuple[str, bool]], dsl: str) -> list[tuple[str, bool]]:
    """P099: the two sentences read as one (only at DSL 0.30 or later)."""
    if not dsl_at_least(dsl, SINCE_LISTS):
        return marked
    out: list[tuple[str, bool]] = []
    i = 0
    while i < len(marked):
        s, bound = marked[i]
        if i + 1 < len(marked) and not bound and not marked[i + 1][1] and _SWORDS_FIRST.match(s.strip()) \
                and _SWORDS_SECOND.match(marked[i + 1][0].strip()):
            out.append((s.strip() + " " + marked[i + 1][0].strip(), False))
            i += 2
            continue
        out.append((s, bound))
        i += 1
    return out


def read_joined(sentence: str, dsl: str) -> tuple[str, dict] | None:
    """The joined pair, read before the older readers (it is a sentence only `join` makes)."""
    if not dsl_at_least(dsl, SINCE_LISTS):
        return None
    m = re.match(SWORDS_REGEX, sentence.strip())
    if m is None:
        return None
    from . import events
    built = build_swords(m, events._manifest(), dsl)
    if built is None:
        return None
    return SWORDS_ID, (_missing(built, sentence) if isinstance(built, Refused) else built)


# ------------------------------------------------------------------------------------------------- dispatch (sentences)
def read(sentence: str, dsl: str, parse_one=None) -> tuple[str, dict] | None:
    """A sentence no older pattern read -> (pattern id, fragment), or None. Only at DSL 0.29 or later."""
    if not dsl_at_least(dsl, SINCE):
        return None
    from . import events
    man = events._manifest()
    s = sentence.strip()
    if not s.endswith("."):
        s += "."
    for regex, build in ((FOR_EACH_REGEX, build_for_each), (KEYWORD_VALUE_REGEX, build_keyword_value)):
        m = re.match(regex, s)
        if m is None:
            continue
        built = build(m, man, dsl)
        if built is None:
            continue
        return STATIC_ID, (_missing(built, s) if isinstance(built, Refused) else {"ability": built})
    return read_joined(s, dsl)


# ------------------------------------------------------------------------------------------------- trigger pieces
def np_with_keyword(np: str, man: dict, dsl: str) -> dict | Refused | None:
    """"creature you control with flying" -> the noun phrase's selector with `anyKeywords` [flying] (the manifest's
    `anyKeywords` at `triggerSource`, from its `since`), or None when any word is unread."""
    if not dsl_at_least(dsl, SINCE_LISTS):
        return None
    m = re.fullmatch(r"(?P<base>.+?) with (?P<kw>[a-z]+)", np)
    if not m:
        return None
    spec = _v(man)["selector"]["fields"].get("anyKeywords")
    kw = m.group("kw")
    if not spec or "triggerSource" not in spec.get("positions", []) or not _since(dsl, spec.get("since")) \
            or kw not in spec.get("values", []) or not _since(dsl, spec.get("valuesSince", {}).get(kw)):
        return None
    base = batch2.parse_np(m.group("base"), man)
    if base is None:
        return None
    return {**base, "anyKeywords": [kw]}


def self_or_another(subj: str, man: dict, dsl: str) -> tuple[dict, dict] | Refused | None:
    """"this creature or another <noun> you control" -> (the selector of "a <noun> you control", the marker). The marker
    holds [field, value] of the noun and, where manifest `v06.selfOrAnother` can say it, the "another" selector.
    `resolve_self_or_another` then picks the shape from the card and the event (C4)."""
    if not dsl_at_least(dsl, SINCE_LISTS):
        return None
    m = re.fullmatch(r"(?:this creature|~) or another (?P<np>.+)", subj)
    if not m:
        return None
    sel = batch2.parse_np(m.group("np"), man) or np_with_keyword(m.group("np"), man, dsl)
    if sel is None or isinstance(sel, Refused):
        return sel
    nouns = [(f, v) for f in ("types", "subtypes") for v in sel.get(f, [])]
    if len(nouns) != 1 or sel.get("anyKeywords") or sel.get("other") or sel.get("controller") != "you":
        return None
    marker: dict = {"noun": list(nouns[0])}
    soa = _v(man).get("selfOrAnother")
    another = {**sel, "other": True}
    if soa and _since(dsl, soa.get("since")) and set(another) <= set(soa["fields"]):
        marker["another"], marker["events"] = another, list(soa["events"])
    return sel, marker


def resolve_self_or_another(abilities: list[dict], types: list[str], subtypes: list[str],
                            supertypes: list[str] = ()) -> tuple[list[dict], list[str]]:
    """After parsing: strip the private marker from each trigger and choose its source. Where the card is itself the noun
    and nothing else narrows the selector (a supertype the card has does not), "a <noun> you control" already takes the card in and stays. Otherwise (a
    "nontoken" filter, a supertype the card lacks, or a card that is not the noun) the source is {anyOf: [{self}, another]}. Where
    that shape cannot be used, a card that is the noun keeps the one selector (O-31) and any other card leaves the
    sentence unread -> (abilities, the phrases to report)."""
    out: list[dict] = []
    phrases: list[str] = []
    for ab in abilities:
        trig = ab.get("trigger") if isinstance(ab, dict) else None
        marker = trig.get(SELF_OR_ANOTHER) if isinstance(trig, dict) else None
        if marker is None:
            out.append(ab)
            continue
        field, value = marker["noun"]
        is_noun = value in (subtypes if field == "subtypes" else types)
        trig = {k: v for k, v in trig.items() if k != SELF_OR_ANOTHER}
        matches_self = (is_noun and set(trig["source"]) <= {"of", "controller", "types", "subtypes", "supertypes"}
                        and set(trig["source"].get("supertypes", [])) <= set(supertypes))
        # 0.3.58 (ruling 2009-05-01, Mycoid Shepherd): the card's own power, toughness, keywords or supertype never
        # matter for "this creature or another X", and `dies` has no two-part source yet: refused (C4).
        if trig.get("on") == "dies" and {"stats", "anyKeywords", "supertypes"} & set(trig["source"]):
            phrases.append(f"this creature or another {value} (the card itself needs no filter; dies has no two-part source)")
        # 603.2: the card's own entry counts whether or not it still is the noun, so the two-part source wherever the
        # manifest has it. A card can stop having the subtype it is named for (C11, Balin), so it gets it too, unless
        # its trigger is targeted: the checker cannot drive that one (O-31).
        elif (trig.get("on") in marker.get("events", []) and "orOn" not in trig
              and (not matches_self or (field == "subtypes" and '"mode": "target"' not in json.dumps(ab.get("effects", []))))):
            out.append({**ab, "trigger": {**trig, "source": {"anyOf": [{"self": True}, marker["another"]]}}})
        elif is_noun:
            out.append({**ab, "trigger": trig})
        else:
            phrases.append(f"this creature or another {value} (the card is not itself a {value})")
    return out, phrases


def has_marker(ability: dict) -> bool:
    trig = ability.get("trigger") if isinstance(ability, dict) else None
    return isinstance(trig, dict) and SELF_OR_ANOTHER in trig


_DAMAGE = re.compile(r"(?P<src>it|that creature) deals (?P<amt>damage equal to its power|X damage) to (?P<to>.+?)"
                     r"(?:, where X is (?P<x>the number of .+))?")
_THAT_MANY = re.compile(r"create that many (?P<name>[A-Z][a-z]+) tokens")


def damage_effect(body: str, ctx: dict, man: dict, dsl: str) -> dict | Refused | None:
    """P100: "it deals damage equal to its power to <target>" / "it deals X damage to <target>, where X is the number of
    <nouns> you control", where "it" is the object the trigger watched. None when the body is not this shape."""
    if not dsl_at_least(dsl, SINCE_LISTS):
        return None
    m = _DAMAGE.fullmatch(body)
    if m is None or ctx.get("it") != "triggerObject":
        return None
    power = m.group("amt").startswith("damage")
    if power == (m.group("x") is not None):
        return None
    if power:
        spec = _amount_kind(man, "statOf", dsl)
        of = spec.get("params", {}).get("of", {}) if spec else {}
        if spec is None or "triggerObject" not in of.get("values", []) \
                or not _since(dsl, of.get("implementedSince", {}).get("triggerObject", "0.99")):
            return Refused("trigger_amount", "the pinned manifest has no statOf of the trigger object at this stamp")
        amount: dict | Refused | None = {"kind": "statOf", "stat": "power", "of": "triggerObject"}
    else:
        amount = amounts.parse_amount(m.group("x"), "damage", "triggered", man, dsl)
    if amount is None or isinstance(amount, Refused):
        return amount
    if "damage" not in _v(man).get("amount", {}).get("computedSlots", {}) \
            or "amount" not in _v(man)["amount"]["computedSlots"]["damage"] \
            or "triggered" not in _v(man)["amount"].get("computedOwners", []):
        return Refused("trigger_amount", "a triggered damage takes no computed amount in the pinned manifest")
    target = batch2.effect_target(m.group("to"), "damage", ctx, man, dsl)
    if target is None or isinstance(target, Refused):
        return target
    if "triggered" not in _v(man).get("effectSlotKinds", {}).get("damage", {}).get("source", []) \
            or not batch2._field_at("ref", "effectSource", man, dsl):
        return Refused("trigger_target", "the pinned manifest has no damage `source` in a triggered ability")
    return {"node": "damage", "amount": amount, "target": target, "source": {"of": "permanent", "ref": "triggerObject"}}


def that_many_effect(body: str, ctx: dict, man: dict, dsl: str) -> dict | Refused | None:
    """P101: "create that many <Predefined> tokens" after a combat damage trigger -> createToken `count` `eventAmount`."""
    if not dsl_at_least(dsl, SINCE_LISTS):
        return None
    m = _THAT_MANY.fullmatch(body)
    if m is None or ctx.get("events") != ["dealsDamage"]:
        return None
    spec = _v(man)["effects"]["createToken"]["slots"].get("predefined", {})
    amount = _amount_kind(man, "eventAmount", dsl, "effect")
    if m.group("name") not in spec.get("values", []) or not _since(dsl, spec.get("since")):
        return Refused("token_effect", f"{m.group('name')} is not a predefined token of the pinned manifest")
    if amount is None or "count" not in _v(man)["amount"].get("computedSlots", {}).get("createToken", []) \
            or "triggered" not in _v(man)["amount"].get("computedOwners", []):
        return Refused("amount_that_many", "the pinned manifest has no eventAmount count on a triggered createToken")
    if not batch2._shape_ok("createToken", "you", man, dsl):
        return Refused("token_effect", "the pinned manifest has no triggered createToken for the target `you`")
    return {"node": "createToken", "predefined": m.group("name"), "target": {"controller": "you", "of": "player"},
            "count": {"kind": "eventAmount"}}


def player_or_planeswalker(man: dict, dsl: str) -> dict | Refused:
    """The manifest's `playerOrPlaneswalker` recipient selector, or a refusal when it is not there at this stamp."""
    pp = _v(man).get("playerOrPlaneswalker")
    if not pp or not _since(dsl, pp.get("since")) or pp.get("position") != "damageRecipient":
        return Refused("trigger_recipient", "the pinned manifest has no 'player or planeswalker' recipient at this stamp")
    return dict(pp["selector"])


# ------------------------------------------------------------------------------------------------- a planeswalker condition
_PW_CONDITION_SENTENCE = re.compile(r"\b(?:as long as|unless) you control\b.*\bplaneswalker", re.I)


def _has_pw_condition(o) -> bool:
    if isinstance(o, dict):
        if o.get("condition") == "controls" and "Planeswalker" in (o.get("selector") or {}).get("types", []):
            return True
        return any(_has_pw_condition(v) for v in o.values())
    if isinstance(o, list):
        return any(_has_pw_condition(v) for v in o)
    return False


def drop_unsatisfiable_planeswalker_conditions(abilities: list[dict], sentences: list[str], residue: list[str],
                                               missing: list[dict], man: dict) -> list[dict]:
    """Declared approximation (O-31): the manifest's selector `types` lists Planeswalker from DSL 0.30, but its `cardTypes`
    does not, so a condition that needs a planeswalker on the battlefield ("as long as you control a Jace planeswalker",
    "enters tapped unless you control a planeswalker") can never be met, and the 0.3.46 checker rejects it ("type
    'Planeswalker' unknown"). Such an ability is left unread, with its sentence as residue (C4), until `cardTypes` has it."""
    if "Planeswalker" in man.get("cardTypes", []):
        return abilities
    bad = [a for a in abilities if _has_pw_condition(a)]
    if not bad:
        return abilities
    # Every dropped ability leaves residue (C4). An "Activate only ..." sentence was already taken out of the ability by
    # `patterns._bind_activation_restriction`, so the ability's own sentence, the one before it, is reported.
    reported = []
    for i, s in enumerate(sentences):
        if s.startswith("Activate only") and "planeswalker" in s.lower() and i:
            reported.append(sentences[i - 1])
        elif _PW_CONDITION_SENTENCE.search(s):
            reported.append(s)
    for s in reported or ["an ability with a planeswalker condition"]:
        if s not in residue:
            residue.append(s)
        missing.append({"construct": "planeswalker_condition", "oraclePhrase": s.strip(),
                        "proposedNodeShape": {"note": "a condition on a planeswalker; the manifest has no Planeswalker card type"}})
    return [a for a in abilities if a not in bad]
