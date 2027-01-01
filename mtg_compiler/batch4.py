"""Card batch 4: damage, combat and casting rules (ruling COMPILER-2026-12-18-batch4; engine 0.3.42, DSL v0.28;
COMPILER_README "Engine 0.3.42").

Every word is read from the pinned manifest (C3): `insteadNodes` / `insteadPairings` / `insteadTargets`, `amountSource`,
the `controls` / `firstCombatPhase` / `step` condition kinds, the trigger field `amountAtLeast`, `staticNodes` and the
static fields (`cost`, `defender`, `players`, `moreThan`), `manaPatternPhyrexian`, `playerAffected`, `combatTarget`,
`activatedTargets`, `abilityKinds.*.effectsSince`, `triggerShapes` / `triggerEffectSequences`, `triggerTarget.graveyardCard`,
`attachThenReflexive`, `grantedKeywordAbility`, `grantAffected`, `grantedManaAbility`, the effect slots, and the
`constraints` (with `exceptSince` / `except`). A phrase the manifest cannot say leaves the sentence unread (None ->
residue) or is refused by name (`Refused`), never emitted in part (C4).

Like `batch3.py`, `read` is tried only after every older reader leaves a sentence unread, so every older output is
unchanged; and only at DSL 0.28 or later (I13).

Sentence readers (`read`):
  P087  If a|an [<colour>] source you control would deal damage to an opponent or a permanent an opponent controls,
        it deals that much damage plus N instead.        -> replacement damage, `source`, instead `addDamage` eachOpponent
        If you control a|an <noun>, damage that would reduce your life total to less than N reduces it to N instead.
                                                          -> replacement damage scope you, instead `lifeFloor`, `while`
  P088  Whenever a source [you control] deals N or more [combat ]damage to a player|an opponent, <effect>.
                                                          -> trigger dealsDamage, source of any, `amountAtLeast` N
  P089  Creatures can't attack you[ or planeswalkers you control] unless their controller pays <mana> for each creature
        they control that's attacking you | for each of those creatures.   -> static `attackCost` (`{W/P}` allowed)
  P090  Each player can't cast more than <N> spell[s] each turn.          -> static `cantCast` eachPlayer, moreThan N
        Your opponents can't cast spells this turn.                          -> spell `cantCast` opponents, this turn
  P091  You have no maximum hand size.                                       -> static `noMaximumHandSize`
  P092  <costs>: ~|It|This <type> deals N damage to target attacking|blocking|attacking or blocking creature.
                                                          -> activated damage, `combatTarget` selector
  P093  <costs>: The next time a source of your choice would deal damage this turn, that damage is dealt to ~ instead.
        <costs>: Prevent the next N damage that would be dealt to ~ this turn.   -> `chooseSource` / `preventDamage` self
  P094  Whenever <head>, [you may have ]target creature block[s] it this turn if able.        -> `mustBlock`
        Whenever <head>, [if it's the first combat phase of the turn, ]untap it. After this phase, there is an
        additional combat phase.  (joined, `join`)          -> `untap` + `additionalCombatPhase`[, `firstCombatPhase`]
        Whenever <head>, you may cast target <noun> card from your graveyard this turn.        -> `castFromGraveyard`
  P095  When <head>, attach any number of|up to N target <noun> you control to target creature you control. When one or
        more <noun> become attached to that creature this way, that creature deals damage equal to its power to up to
        one target creature.  (joined, `join`)              -> `attach` then `reflexive` (`attachThenReflexive`)
  P096  <subject> has|have myriad.                         -> `grantAbility` of the keyword (`grantedKeywordAbility`)
        <plural subtype> you control have "<costs>: Add ...".  -> `grantAbility` (`grantAffected`, `grantedManaAbility`)
        <costs>: Add <N> mana of any one color.            -> `addMana` any colour, `amount` N
  P097  Whenever ~|this creature attacks or becomes the target of a spell, <effect>.
                                                          -> trigger attacks, `orOn` becomesTarget, `by` a spell
A restriction bound to the activated ability before it on its line (`follow`, after `batch3.follow`):
  "Activate only during the end of combat step."          -> `activateIf` {"condition":"step","step":"endOfCombat"}

Refused by name (C4): `damage_source_quality` (a source word `amountSource` cannot say, such as a colour),
`damage_replacement` / `life_floor` (an instead node, pairing or target the manifest lacks), `damage_amount_trigger`,
`attack_cost`, `cant_cast`, `hand_size`, `combat_target`, `choose_source`, `prevent_next`, `must_block`, `extra_combat`,
`cast_from_graveyard`, `attach_reflexive`, `granted_keyword_ability`, `granted_mana_ability`, `activate_step`,
`targeted_by_spell`, and `amount_that_many` ("that many" after damage: an amount computed from the event, engine batch E5;
The Reaver Cleaver). Lorehold Archivist // Restore Relic keeps its layout refusal (`layout 'prepare'`; batch E8).

Patterns that fit one deck card only are said so in their description (C8 audit, `patterns.PATTERNS`).
"""

from __future__ import annotations

import re

from . import batch2, batch3, events
from .oracle_v06 import _holds
from .pattern_words import NUMBER
from .search import Refused
from .version import dsl_at_least

SINCE = "0.28"
DAMAGE_REPLACEMENT_ID = "P087_damage_replacements"
AMOUNT_TRIGGER_ID = "P088_damage_amount_trigger"
ATTACK_COST_ID = "P089_attack_cost"
CANT_CAST_ID = "P090_cant_cast"
HAND_SIZE_ID = "P091_no_maximum_hand_size"
COMBAT_TARGET_ID = "P092_combat_target_damage"
CHOOSE_SOURCE_ID = "P093_choose_source_prevent_next"
COMBAT_TRIGGER_ID = "P094_combat_trigger_effects"
REFLEXIVE_ID = "P095_attach_then_reflexive"
GRANTS_ID = "P096_granted_myriad_and_mana"
TARGETED_BY_SPELL_ID = "P097_attacks_or_targeted_by_spell"
IDS = (DAMAGE_REPLACEMENT_ID, AMOUNT_TRIGGER_ID, ATTACK_COST_ID, CANT_CAST_ID, HAND_SIZE_ID, COMBAT_TARGET_ID,
       CHOOSE_SOURCE_ID, COMBAT_TRIGGER_ID, REFLEXIVE_ID, GRANTS_ID, TARGETED_BY_SPELL_ID)

_N = NUMBER
_COSTS = r"(?P<costs>[^:\"]+)"
_SELF = r"(?:~|[Tt]his [a-z]+|It)"
_YOU = {"controller": "you", "of": "player"}
_COLOURS = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}
_NEVER = batch2._NEVER

ADD_DAMAGE_REGEX = (r"^If (?:a|an) (?:(?P<colour>white|blue|black|red|green|colorless|[a-z]+) )?source you control would"
                    r" deal damage to an opponent or a permanent an opponent controls, it deals that much damage plus"
                    rf" (?P<n>{_N}) instead\.?$")
LIFE_FLOOR_REGEX = (r"^If you control (?:a|an) (?P<np>[A-Za-z' ]+?), damage that would reduce your life total to less"
                    rf" than (?P<n>{_N}) reduces it to (?P<n2>{_N}) instead\.?$")
AMOUNT_TRIGGER_REGEX = (r"^Whenever a source(?P<ctl> you control)? deals (?P<n>\d+|[a-z]+) or more (?P<combat>combat )?"
                        r"damage to (?P<rec>a player|an opponent), (?P<body>.+?)\.?$")
ATTACK_COST_REGEX = (r"^Creatures can't attack you(?P<pw> or planeswalkers you control)? unless their controller pays"
                     r" (?P<cost>(?:\{[^}]+\})+) for each (?:creature they control that's attacking you|of those"
                     r" creatures)\.?$")
CANT_CAST_STATIC_REGEX = rf"^Each player can't cast more than (?P<n>{_N}) spells? each turn\.?$"
CANT_CAST_SPELL_REGEX = r"^Your opponents can't cast spells this turn\.?$"
HAND_SIZE_REGEX = r"^You have no maximum hand size\.?$"
COMBAT_TARGET_REGEX = (rf"^{_COSTS}: {_SELF} deals (?P<n>{_N}) damage to target (?P<st>attacking or blocking|attacking"
                       r"|blocking) creature\.?$")
CHOOSE_SOURCE_REGEX = (rf"^{_COSTS}: The next time a source of your choice would deal damage this turn, that damage is"
                       r" dealt to (?:~|this creature) instead\.?$")
PREVENT_NEXT_REGEX = (rf"^{_COSTS}: Prevent the next (?P<n>{_N}) damage that would be dealt to (?:~|this creature) this"
                      r" turn\.?$")
MUST_BLOCK_REGEX = (r"^(?P<head>Whenever [^,]+), (?P<may>you may have )?target creature blocks? it this turn if"
                    r" able\.?$")
UNTAP_REGEX = (r"^(?P<head>Whenever [^,]+), (?P<first>if it's the first combat phase of the turn, )?untap it\. After"
               r" this phase, there is an additional combat phase\.?$")
GRAVEYARD_CAST_REGEX = (r"^(?P<head>Whenever [^,]+), you may cast target (?P<noun>[A-Za-z]+) card from your graveyard"
                        r" this turn\.?$")
REFLEXIVE_REGEX = (r"^(?P<head>When [^,]+), attach (?:any number of|up to (?P<n>[a-z]+|\d+)) target (?P<noun>[A-Z][a-z]+)"
                   r" you control to target creature you control\. When one or more (?P<noun2>[A-Z][a-z]+) become"
                   r" attached to that creature this way, that creature deals damage equal to its power to up to one"
                   r" target creature\.?$")
MYRIAD_REGEX = r"^(?P<subj>Equipped creature|Creatures you control|Other creatures you control) (?:has|have) myriad\.?$"
GRANT_MANA_REGEX = r'^(?P<np>[A-Z][a-z]+s) you control have "(?P<ab>[^"]+)"\.?$'
ANY_ONE_COLOR_REGEX = rf"^{_COSTS}: Add (?P<n>{_N}) mana of any one color\.?$"
TARGETED_BY_SPELL_REGEX = (r"^Whenever (?P<subj>~|this creature) attacks or becomes the target of a spell, (?P<body>.+?)"
                           r"\.?$")
THAT_MANY_REGEX = r"deals (?:combat )?damage to [^\"]*?, create that many\b"
ACTIVATE_STEP = re.compile(r"^Activate only during the end of combat step\.$")

# The joined wordings (`join`): the second sentence of each pair.
_UNTAP_FIRST = re.compile(r"^Whenever [^,]+, (?:if it's the first combat phase of the turn, )?untap it\.$")
_UNTAP_SECOND = re.compile(r"^After this phase, there is an additional combat phase\.$")
_ATTACH_FIRST = re.compile(r"^When [^,]+, attach (?:any number of|up to [a-z0-9]+) target [A-Z][a-z]+ you control to"
                           r" target creature you control\.$")
_ATTACH_SECOND = re.compile(r"^When one or more [A-Z][a-z]+ become attached to that creature this way, that creature"
                            r" deals damage equal to its power to up to one target creature\.$")


def _num(tok: str) -> int | None:
    return batch2._num(tok)


def _since(dsl: str, since) -> bool:
    return batch3._since(dsl, since)


def _v(man: dict) -> dict:
    return man["v06"]


def _spec_ok(spec, dsl: str) -> bool:
    return bool(spec) and _since(dsl, spec.get("since", _NEVER))


def _effect_ok(man: dict, node: str, kind: str, dsl: str) -> bool:
    """`node` is an effect the manifest defines at this stamp and implements for ability kind `kind`."""
    eff = _v(man)["effects"].get(node)
    ak = _v(man)["abilityKinds"].get(kind, {})
    implemented = ak.get("effectsImplemented")
    return bool(eff) and _since(dsl, eff.get("since")) \
        and (implemented is None or node in implemented) \
        and _since(dsl, ak.get("effectsSince", {}).get(node))


def _constraint_refusal(ability: dict, man: dict, dsl: str, construct: str) -> Refused | None:
    """`batch2._constraint_refusal` with the 0.3.42 `exceptSince` / `except` matches honoured."""
    for c in _v(man).get("constraints", []):
        if c.get("scope") != "ability":
            continue
        every = all(_holds(x, ability) for x in c.get("if", []))
        bad = every if c.get("kind") == "forbids" else every and not all(_holds(x, ability) for x in c.get("then", []))
        if bad and "exceptSince" in c and _since(dsl, c["exceptSince"]) \
                and all(_holds(x, ability) for x in c.get("except", [])):
            bad = False
        if bad:
            return Refused(construct, f"the ability breaks the manifest constraint {c.get('id')}")
    return None


def _missing(ref: Refused, sentence: str) -> dict:
    return batch3._missing(ref, sentence)


# ------------------------------------------------------------------------------------------------- P087
def _instead_ok(man: dict, node: str, target: str) -> bool:
    return node in man.get("insteadNodes", []) and node not in man.get("insteadNodesDefinedNotImplemented", []) \
        and "damage" in man.get("insteadPairings", {}).get(node, {}) and "damage" in man.get("replacesEvents", []) \
        and target in man.get("insteadTargets", [])


def build_add_damage(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    n = _num(m.group("n"))
    if n is None:
        return None
    # 0.3.45: a damage replacement's `replaces.source` is read from `replacementSource` (colours, controller, types); the
    # dealsDamage watcher's `amountSource` stays controller-only (COMPILER_README "Engine 0.3.45").
    src = _v(man).get("replacementSource")
    if not _spec_ok(src, dsl) or src.get("event") != "damage" or src.get("position") != "replaces.source":
        return Refused("damage_replacement", "the pinned manifest has no damage replacement source at this stamp")
    source = {"of": src.get("of"), "controller": "you"}
    if m.group("colour") is not None:
        # "a red source": a colour is read only when the manifest's replacement source lists `colors` (C3).
        if "colors" not in src.get("fields", []):
            return Refused("damage_source_quality", f"a {m.group('colour')} source: the pinned manifest's damage"
                                                    " replacement source has no colour")
        colour = _COLOURS.get(m.group("colour"))
        if colour is None:
            return None
        source["colors"] = [colour]
    if any(f not in src.get("fields", []) for f in source):
        return Refused("damage_source_quality", "a damage source field is not in the pinned manifest")
    if not _instead_ok(man, "addDamage", "eachOpponent"):
        return Refused("damage_replacement", "instead addDamage on damage to each opponent is not in the pinned manifest")
    return {"kind": "replacement", "replaces": {"event": "damage", "scope": "each", "source": source},
            "instead": {"node": "addDamage", "amount": n, "target": "eachOpponent"}, "duration": "indefinite"}


def build_life_floor(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    n, n2 = _num(m.group("n")), _num(m.group("n2"))
    one = batch2._one_noun(m.group("np"), man) if " " not in m.group("np").strip() else None
    if n is None or n != n2 or one is None:
        return None
    if not _instead_ok(man, "lifeFloor", "you"):
        return Refused("life_floor", "instead lifeFloor is not in the pinned manifest")
    sel = {"of": "permanent", one[0]: [one[1]]}
    ctl = _v(man)["conditions"]["kinds"].get("controls", {})
    if "while" not in ctl.get("positions", []) or not _since(dsl, ctl.get("anySelectorSince", {}).get("while")):
        return Refused("life_floor", "the pinned manifest's controls condition has no while position at this stamp")
    bad = batch3._sel_refusal(sel, "conditionObject", None, man, dsl, "life_floor")
    if bad is not None:
        return bad
    return {"kind": "replacement", "replaces": {"event": "damage", "scope": "you"},
            "instead": {"node": "lifeFloor", "amount": n, "target": "you"}, "duration": "asLongAs",
            "while": {"condition": "controls", "selector": sel}}


# ------------------------------------------------------------------------------------------------- P088
def build_amount_trigger(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    n = _num(m.group("n"))
    if n is None:
        return None
    tf = _v(man)["abilityKinds"]["triggered"]["fields"]["trigger"]["fields"]
    at = tf.get("amountAtLeast")
    src = _v(man).get("amountSource")
    if at is None or not _since(dsl, at.get("since")) or n < at.get("min", 1) or not _spec_ok(src, dsl):
        return Refused("damage_amount_trigger", "the pinned manifest's trigger has no amountAtLeast at this stamp")
    source = {"of": src["of"], **({"controller": "you"} if m.group("ctl") else {})}
    if any(f not in src.get("fields", []) for f in source):
        return Refused("damage_amount_trigger", "a damage source field is not in the pinned manifest")
    recipient = {"of": "player", **({"controller": "opponent"} if m.group("rec") == "an opponent" else {})}
    bad = batch3._sel_refusal(recipient, "damageRecipient", None, man, dsl, "damage_amount_trigger")
    if bad is not None:
        return bad
    trigger = {"on": src["event"], "source": source, "recipient": recipient, "amountAtLeast": n}
    if m.group("combat"):
        trigger["combat"] = True
    eff = batch2.parse_effect(m.group("body"), {"self": False, "it": None}, man, dsl)
    if eff is None or isinstance(eff, Refused):
        return eff
    ability = {"kind": "triggered", "trigger": trigger, "effects": [eff]}
    return _constraint_refusal(ability, man, dsl, "damage_amount_trigger") or ability


# ------------------------------------------------------------------------------------------------- P089 - P091
def _static_ok(man: dict, node: str, dsl: str, fields: dict) -> bool:
    sf = _v(man)["abilityKinds"]["static"]["fields"]
    spec = sf["static"]
    sn = _v(man).get("staticNodes", {}).get(node)
    if node not in spec.get("implemented", []) or not _since(dsl, spec.get("valuesSince", {}).get(node)) or sn is None:
        return False
    if set(sn.get("required", [])) - set(fields) or set(fields) - set(sn.get("allowed", [])):
        return False
    for f, val in fields.items():
        fs = sf.get(f)
        if fs is None or not _since(dsl, fs.get("since")) or (fs.get("values") is not None and val not in fs["values"]):
            return False
    return True


def _rule_duration(man: dict) -> str | None:
    """A rule static lasts while its source is on the battlefield; the static duration's name for it."""
    values = _v(man)["abilityKinds"]["static"]["fields"]["duration"]
    return "whileSourceRemains" if "whileSourceRemains" in values.get("implemented", values.get("values", [])) else None


def _mana_ok(cost: str, man: dict, dsl: str, where: str) -> bool:
    if re.fullmatch(r"(?:\{(?:[0-9]+|[WUBRGC])\})+", cost):
        return True
    ph = _v(man).get("manaPatternPhyrexian") or {}
    return bool(ph) and _since(dsl, ph.get("since")) and where in ph.get("where", []) \
        and re.fullmatch(ph["pattern"], cost) is not None


def attack_defender(names_planeswalkers: bool, man: dict, dsl: str) -> str:
    """"you", or from the manifest's planeswalkers (DSL 0.46) its word for "you or planeswalkers you control". Before
    them no planeswalker can be on the battlefield, so "you" is the same thing."""
    pw = _v(man).get("planeswalkers")
    if names_planeswalkers and pw and _since(dsl, pw.get("since")):
        return pw["attackCostDefender"]
    return "you"


def build_attack_cost(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    cost = m.group("cost")
    defender = attack_defender(bool(m.group("pw")), man, dsl)
    if not _mana_ok(cost, man, dsl, "attackCost.cost"):
        return Refused("attack_cost", f"the mana {cost} is not an attack cost in the pinned manifest at this stamp")
    fields = {"cost": cost, "defender": defender}
    duration = _rule_duration(man)
    if not _static_ok(man, "attackCost", dsl, fields) or duration is None:
        return Refused("attack_cost", "the pinned manifest has no attackCost static at this stamp")
    return {"kind": "static", "static": "attackCost", **fields,
            "affected": {"of": "permanent", "mode": "each", "types": ["Creature"]}, "duration": duration}


def build_cant_cast_static(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    n = _num(m.group("n"))
    if n is None:
        return None
    fields = {"players": "eachPlayer", "moreThan": n}
    duration = _rule_duration(man)
    if not _static_ok(man, "cantCast", dsl, fields) or duration is None:
        return Refused("cant_cast", "the pinned manifest has no cantCast static at this stamp")
    return {"kind": "static", "static": "cantCast", **fields, "duration": duration}


def build_cant_cast_spell(_m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    eff = {"node": "cantCast", "players": "opponents", "duration": "untilEndOfTurn"}
    slots = _v(man)["effects"].get("cantCast", {}).get("slots", {})
    if not _effect_ok(man, "cantCast", "spell", dsl) \
            or any(v not in slots.get(k, {}).get("values", []) for k, v in eff.items() if k != "node"):
        return Refused("cant_cast", "a cantCast spell effect is not in the pinned manifest at this stamp")
    return {"targets": "none", "effects": [eff]}


def build_hand_size(_m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    pa = _v(man).get("playerAffected")
    duration = _rule_duration(man)
    if not _spec_ok(pa, dsl) or "noMaximumHandSize" not in pa.get("nodes", []) \
            or not _static_ok(man, "noMaximumHandSize", dsl, {}) or duration is None:
        return Refused("hand_size", "the pinned manifest has no noMaximumHandSize static at this stamp")
    return {"kind": "static", "static": "noMaximumHandSize", "affected": {"of": pa["of"], "controller": pa["controller"]},
            "duration": duration}


# ------------------------------------------------------------------------------------------------- P092 / P093
def build_combat_target(m: re.Match, man: dict, dsl: str, parse_one) -> dict | Refused | None:
    costs = batch3.parse_costs(m.group("costs"), man, dsl, parse_one)
    n = _num(m.group("n"))
    if costs is None or n is None:
        return None
    ct = _v(man).get("combatTarget")
    states = m.group("st").split(" or ")
    if not _spec_ok(ct, dsl) or "activated" not in ct.get("nodes", {}).get("damage", []) \
            or any(s not in ct.get("states", []) for s in states) or not _effect_ok(man, "damage", "activated", dsl):
        return Refused("combat_target", "an attacking or blocking target is not in the pinned manifest at this stamp")
    target = {"of": ct["of"], "mode": ct["mode"], "types": list(ct["types"])}
    if len(states) == 1:
        target["state"] = states
    else:
        target["anyOf"] = [{"state": [s]} for s in states]
    return {"kind": "activated", "costs": costs, "effects": [{"node": "damage", "amount": n, "target": target}]}


def build_choose_source(m: re.Match, man: dict, dsl: str, parse_one) -> dict | Refused | None:
    costs = batch3.parse_costs(m.group("costs"), man, dsl, parse_one)
    if costs is None:
        return None
    if not _effect_ok(man, "chooseSource", "activated", dsl) \
            or "self" not in _v(man).get("activatedTargets", {}).get("chooseSource", []):
        return Refused("choose_source", "chooseSource onto the card itself is not in the pinned manifest at this stamp")
    return {"kind": "activated", "costs": costs, "effects": [{"node": "chooseSource", "target": {"self": True}}]}


def build_prevent_next(m: re.Match, man: dict, dsl: str, parse_one) -> dict | Refused | None:
    costs = batch3.parse_costs(m.group("costs"), man, dsl, parse_one)
    n = _num(m.group("n"))
    if costs is None or n is None:
        return None
    if not _effect_ok(man, "preventDamage", "activated", dsl) \
            or "self" not in _v(man).get("activatedTargets", {}).get("preventDamage", []):
        return Refused("prevent_next", "an activated preventDamage on the card itself is not in the pinned manifest")
    return {"kind": "activated", "costs": costs,
            "effects": [{"node": "preventDamage", "amount": n, "target": {"self": True}}]}


# ------------------------------------------------------------------------------------------------- P094
def _shape_ok(man: dict, node: str, word: str, dsl: str) -> bool:
    return word in _v(man).get("triggerShapes", {}).get(node, []) \
        and _since(dsl, _v(man).get("triggerShapesSince", {}).get(f"{node}.{word}")) \
        and _effect_ok(man, node, "triggered", dsl)


def _head(text: str, man: dict, dsl: str) -> tuple[dict, dict] | Refused | None:
    """A trigger head whose "it" is the triggering creature (`triggerObject`): an equipped / enchanted creature's or a
    watched permanent's event. A self trigger's "it" is the card itself, not read here."""
    parsed = batch2.parse_head(text, man, dsl)
    if parsed is None or isinstance(parsed, Refused):
        return parsed
    trigger, ctx = parsed
    if ctx["self"]:
        return None
    return trigger, ctx


def build_must_block(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    head = _head(m.group("head"), man, dsl)
    if head is None or isinstance(head, Refused):
        return head
    if bool(m.group("may")) == m.group(0).split(" target creature ", 1)[1].startswith("blocks"):
        return None                                   # "you may have target creature block" / "target creature blocks"
    if not _shape_ok(man, "mustBlock", "targetCreature", dsl):
        return Refused("must_block", "mustBlock on a chosen creature is not a trigger shape in the pinned manifest")
    eff = {"node": "mustBlock", "target": {"mode": "target", "of": "permanent", "types": ["Creature"]},
           "attacker": {"of": "permanent", "ref": "triggerObject"}, "duration": "untilEndOfTurn"}
    if m.group("may"):
        eff["optional"] = True
    ability = {"kind": "triggered", "trigger": head[0], "effects": [eff]}
    return _constraint_refusal(ability, man, dsl, "must_block") or ability


def build_untap_extra_combat(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    head = _head(m.group("head"), man, dsl)
    if head is None or isinstance(head, Refused):
        return head
    seqs = [s for s in _v(man).get("triggerEffectSequences", [])
            if s.get("effects") == ["untap", "additionalCombatPhase"] and _since(dsl, s.get("since"))]
    if not seqs or not _shape_ok(man, "untap", "triggerObject", dsl) \
            or not _effect_ok(man, "additionalCombatPhase", "triggered", dsl):
        return Refused("extra_combat", "untap then an additional combat phase is not in the pinned manifest")
    ability: dict = {"kind": "triggered", "trigger": head[0],
                     "effects": [{"node": "untap", "target": {"of": "permanent", "ref": "triggerObject"}},
                                 {"node": "additionalCombatPhase"}]}
    if m.group("first"):
        fc = _v(man)["conditions"]["kinds"].get("firstCombatPhase", {})
        if not fc.get("supported") or "interveningIf" not in fc.get("positions", []) or not _since(dsl, fc.get("since")):
            return Refused("extra_combat", "the first-combat-phase condition is not in the pinned manifest")
        ability["interveningIf"] = {"condition": "firstCombatPhase"}
    return _constraint_refusal(ability, man, dsl, "extra_combat") or ability


def build_graveyard_cast(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    parsed = batch2.parse_head(m.group("head"), man, dsl)
    one = batch2._one_noun(m.group("noun"), man)
    if parsed is None or isinstance(parsed, Refused) or one is None:
        return parsed if isinstance(parsed, Refused) else None
    g = _v(man)["triggerTarget"].get("graveyardCard")
    target = {"of": "card", "mode": "target", "controller": "you", "zone": "graveyard", one[0]: [one[1]]}
    if not _spec_ok(g, dsl) or "castFromGraveyard" not in g.get("nodes", []) or one[0] not in g.get("fields", []) \
            or not _effect_ok(man, "castFromGraveyard", "triggered", dsl) \
            or any(g.get(k) != target[k] for k in ("of", "mode", "controller", "zone")):
        return Refused("cast_from_graveyard", "casting a chosen card from your graveyard is not in the pinned manifest")
    ability = {"kind": "triggered", "trigger": parsed[0],
               "effects": [{"node": "castFromGraveyard", "target": target, "duration": "untilEndOfTurn"}]}
    return _constraint_refusal(ability, man, dsl, "cast_from_graveyard") or ability


# ------------------------------------------------------------------------------------------------- P095
def build_reflexive(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    parsed = batch2.parse_head(m.group("head"), man, dsl)
    one = batch2._one_noun(m.group("noun"), man)
    if parsed is None or isinstance(parsed, Refused) or one is None or m.group("noun2") != m.group("noun"):
        return parsed if isinstance(parsed, Refused) else None
    spec = _v(man).get("attachThenReflexive")
    if not _spec_ok(spec, dsl) or "triggered" not in spec.get("kinds", []) \
            or not _since(dsl, (_v(man)["effects"].get("reflexive") or {}).get("since", _NEVER)) \
            or not _effect_ok(man, "attach", "triggered", dsl):
        return Refused("attach_reflexive", "attach then a reflexive trigger is not in the pinned manifest at this stamp")
    a = spec["attachment"]
    quantity = {"kind": "upTo"}
    if m.group("n") is not None:
        n = _num(m.group("n"))
        if n is None:
            return None
        quantity["n"] = n
    if "upTo" not in a.get("quantity", []) or one[0] not in a.get("fields", []):
        return Refused("attach_reflexive", "that attachment is not in the pinned manifest's attachThenReflexive")
    tt = _v(man)["triggerTarget"]
    to = {"of": tt["of"], "mode": tt["mode"], "controller": tt["controller"], "types": ["Creature"]}
    d = spec["damage"]
    target = {"of": d["target"]["of"], "mode": d["target"]["mode"], "types": ["Creature"],
              "quantity": dict(d["target"]["quantity"])}
    if "attachedThisWay" not in spec.get("when", []) or target["quantity"] != {"kind": "upTo", "n": 1}:
        return Refused("attach_reflexive", "the reflexive part is not in the pinned manifest's attachThenReflexive")
    return {"kind": "triggered", "trigger": parsed[0], "effects": [
        {"node": "attach", "attachment": {"of": a["of"], "mode": a["mode"], "controller": a["controller"],
                                          one[0]: [one[1]], "quantity": quantity}, "to": to},
        {"node": "reflexive", "when": {"attachedThisWay": {"atLeast": spec["atLeast"]}},
         "ability": {"effects": [{"node": "damage", "source": dict(d["source"]), "amount": dict(d["amount"]),
                                  "target": target}]}}]}


# ------------------------------------------------------------------------------------------------- P096
def _grant_ability_ok(man: dict, dsl: str) -> bool:
    sf = _v(man)["abilityKinds"]["static"]["fields"]
    return "grantAbility" in sf["static"].get("implemented", []) and _since(dsl, sf.get("ability", {}).get("since"))


def build_myriad(m: re.Match, man: dict, dsl: str) -> list[dict] | Refused | None:
    from .grants import _affected
    affected = _affected(m.group("subj"), man)
    if affected is None:
        return None
    gk = _v(man).get("grantedKeywordAbility")
    kw = _v(man)["abilityKinds"]["keyword"]["fields"]["keyword"]
    if not _spec_ok(gk, dsl) or "myriad" not in gk.get("keywords", []) or not _grant_ability_ok(man, dsl) \
            or "myriad" not in kw.get("implemented", []) or not _since(dsl, kw.get("valuesSince", {}).get("myriad")):
        return Refused("granted_keyword_ability", "a granted myriad is not in the pinned manifest at this stamp")
    return {"kind": "static", "static": "grantAbility", "affected": affected, "duration": "indefinite",
            "ability": {"kind": "keyword", "keyword": "myriad"}}


def build_grant_mana(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    from .grants import inner_ability
    from .cost_modifiers import parse_permanents
    parsed = parse_permanents(m.group("np"), man, plural=True)
    if parsed is None or parsed[1] or set(parsed[0]) != {"of", "subtypes"}:
        return None
    ab = inner_ability(m.group("ab"), man, dsl)
    if ab is None or isinstance(ab, Refused) or ab.get("kind") != "activated":
        return ab if isinstance(ab, Refused) else None
    if not all(e.get("node") == "addMana" for e in ab["effects"]):
        return None
    ga, gm = _v(man).get("grantAffected"), _v(man).get("grantedManaAbility")
    affected = {"of": "permanent", "mode": "each", "controller": "you", "subtypes": list(parsed[0]["subtypes"])}
    if not _spec_ok(ga, dsl) or not _spec_ok(gm, dsl) or "grantAbility" not in ga.get("nodes", []) \
            or not _grant_ability_ok(man, dsl) or any(f not in ga.get("fields", []) for f in affected) \
            or any(affected.get(k) != ga.get(k) for k in ("of", "mode", "controller")):
        return Refused("granted_mana_ability", "a granted mana ability is not in the pinned manifest at this stamp")
    return {"kind": "static", "static": "grantAbility", "affected": affected, "duration": "indefinite", "ability": ab}


def build_any_one_color(m: re.Match, man: dict, dsl: str, parse_one) -> dict | Refused | None:
    costs = batch3.parse_costs(m.group("costs"), man, dsl, parse_one)
    n = _num(m.group("n"))
    if costs is None or n is None or n < 1:
        return None
    slots = _v(man)["effects"]["addMana"]["slots"]
    colours = ["W", "U", "B", "R", "G"]
    if any(c not in slots["color"].get("values", []) for c in colours) or not _since(dsl, slots.get("amount", {}).get(
            "since", _NEVER)) or not _since(dsl, slots.get("orColors", {}).get("since", _NEVER)):
        return None
    return {"kind": "activated", "costs": costs, "effects": [
        {"node": "addMana", "color": colours[0], "orColors": colours[1:], "amount": n, "target": dict(_YOU)}]}


# ------------------------------------------------------------------------------------------------- P097
def build_targeted_by_spell(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    tf = _v(man)["abilityKinds"]["triggered"]["fields"]["trigger"]["fields"]
    orOn = tf.get("orOn", {})
    if "becomesTarget" not in orOn.get("values", []) or not _since(dsl, orOn.get("valuesSince", {}).get("becomesTarget")) \
            or not _since(dsl, tf.get("by", {}).get("since", _NEVER)):
        return Refused("targeted_by_spell", "becoming the target of a spell is not in the pinned manifest at this stamp")
    trigger = {"on": "attacks", "orOn": ["becomesTarget"], "source": {"self": True}, "by": {"of": "spell"}}
    bad = batch3._sel_refusal(trigger["by"], "triggerBy", None, man, dsl, "targeted_by_spell")
    if bad is not None:
        return bad
    eff = batch2.parse_effect(m.group("body"), {"self": True, "it": "self"}, man, dsl)
    if eff is None or isinstance(eff, Refused):
        return eff
    ability = {"kind": "triggered", "trigger": trigger, "effects": [eff]}
    return _constraint_refusal(ability, man, dsl, "targeted_by_spell") or ability


def alternatives(*regexes: str) -> str:
    """Several wordings of one pattern as one regex for the pattern table (named groups dropped, since two wordings may
    name the same group); `read` matches each wording on its own."""
    return "|".join("(?:" + re.sub(r"\(\?P<\w+>", "(?:", rx) + ")" for rx in regexes)


# ------------------------------------------------------------------------------------------------- joins / follow
def join(marked: list[tuple[str, bool]], dsl: str) -> list[tuple[str, bool]]:
    """P094 / P095: the two-sentence wordings read as one sentence (only at DSL 0.28 or later)."""
    if not dsl_at_least(dsl, SINCE):
        return marked
    out: list[tuple[str, bool]] = []
    i = 0
    while i < len(marked):
        s, bound = marked[i]
        if i + 1 < len(marked) and not bound and not marked[i + 1][1]:
            nxt = marked[i + 1][0].strip()
            if (_UNTAP_FIRST.match(s.strip()) and _UNTAP_SECOND.match(nxt)) \
                    or (_ATTACH_FIRST.match(s.strip()) and _ATTACH_SECOND.match(nxt)):
                out.append((s.strip() + " " + nxt, False))
                i += 2
                continue
        out.append((s, bound))
        i += 1
    return out


def follow(sentence: str, host: dict, dsl: str) -> dict | Refused | None:
    """"Activate only during the end of combat step." bound to the activated ability before it on its line ->
    {"activateIf": {"condition": "step", "step": "endOfCombat"}}, a `Refused`, or None when unread."""
    if not dsl_at_least(dsl, SINCE) or not ACTIVATE_STEP.match(sentence.strip()):
        return None
    man = events._manifest()
    step = _v(man)["conditions"]["kinds"].get("step", {})
    if "activateIf" in host:
        return Refused("activate_step", "the ability already has an activateIf")
    if not step.get("supported") or "activateIf" not in step.get("positions", []) or not _since(dsl, step.get("since")) \
            or "endOfCombat" not in step.get("params", {}).get("step", {}).get("values", []):
        return Refused("activate_step", "the end of combat step condition is not in the pinned manifest at this stamp")
    return {"activateIf": {"condition": "step", "step": "endOfCombat"}}


# ------------------------------------------------------------------------------------------------- dispatch
def read_joined(sentence: str, dsl: str, parse_one) -> tuple[str, dict] | None:
    """The attach-then-reflexive pair as `join` made it, read before the older trigger readers (which would refuse the
    joined text as an 'any number of targets' trigger). The joined text exists only at DSL 0.28 or later, so no older
    output changes."""
    if not dsl_at_least(dsl, SINCE) or not re.match(REFLEXIVE_REGEX, sentence.strip()):
        return None
    return read(sentence, dsl, parse_one)


def read(sentence: str, dsl: str, parse_one) -> tuple[str, dict] | None:
    """A sentence no older pattern read -> (pattern id, fragment), or None. Only at DSL 0.28 or later. `parse_one` is
    `patterns.parse_activation_costs`."""
    if not dsl_at_least(dsl, SINCE):
        return None
    man = events._manifest()
    s = sentence.strip()
    if not s.endswith("."):
        s += "."
    plain = ((DAMAGE_REPLACEMENT_ID, ADD_DAMAGE_REGEX, build_add_damage),
             (DAMAGE_REPLACEMENT_ID, LIFE_FLOOR_REGEX, build_life_floor),
             (AMOUNT_TRIGGER_ID, AMOUNT_TRIGGER_REGEX, build_amount_trigger),
             (ATTACK_COST_ID, ATTACK_COST_REGEX, build_attack_cost),
             (CANT_CAST_ID, CANT_CAST_STATIC_REGEX, build_cant_cast_static),
             (HAND_SIZE_ID, HAND_SIZE_REGEX, build_hand_size),
             (COMBAT_TRIGGER_ID, MUST_BLOCK_REGEX, build_must_block),
             (COMBAT_TRIGGER_ID, UNTAP_REGEX, build_untap_extra_combat),
             (COMBAT_TRIGGER_ID, GRAVEYARD_CAST_REGEX, build_graveyard_cast),
             (REFLEXIVE_ID, REFLEXIVE_REGEX, build_reflexive),
             (GRANTS_ID, MYRIAD_REGEX, build_myriad),
             (GRANTS_ID, GRANT_MANA_REGEX, build_grant_mana),
             (TARGETED_BY_SPELL_ID, TARGETED_BY_SPELL_REGEX, build_targeted_by_spell))
    for pid, regex, build in plain:
        m = re.match(regex, s)
        if m is None:
            continue
        built = build(m, man, dsl)
        if built is None:
            continue
        return pid, (_missing(built, s) if isinstance(built, Refused) else {"ability": built})
    m = re.match(CANT_CAST_SPELL_REGEX, s)
    if m:
        built = build_cant_cast_spell(m, man, dsl)
        return CANT_CAST_ID, (_missing(built, s) if isinstance(built, Refused) else {"spell": built})
    costed = ((COMBAT_TARGET_ID, COMBAT_TARGET_REGEX, build_combat_target),
              (CHOOSE_SOURCE_ID, CHOOSE_SOURCE_REGEX, build_choose_source),
              (CHOOSE_SOURCE_ID, PREVENT_NEXT_REGEX, build_prevent_next),
              (GRANTS_ID, ANY_ONE_COLOR_REGEX, build_any_one_color))
    for pid, regex, build in costed:
        m = re.match(regex, s)
        if m is None:
            continue
        built = build(m, man, dsl, parse_one)
        if built is None:
            continue
        return pid, (_missing(built, s) if isinstance(built, Refused) else {"ability": built})
    if '"' in s and re.search(THAT_MANY_REGEX, s):
        ref = Refused("amount_that_many", "an amount equal to the damage dealt ('that many') is computed from the event:"
                                          " no amount kind in the pinned manifest says it (engine batch E5)")
        return GRANTS_ID, _missing(ref, s)
    return None
