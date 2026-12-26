"""Round-trip for DSL v0.6 cards (docs/V06_INTAKE.md §4).

Two outputs per card:
- an English rendering, one phrase per DSL field, for the reviewer's sample;
- a *qualifier inventory* (another, controller, target, types, numbers, ...)
  built from the DSL fields and, independently, from the oracle text.

A qualifier present on one side only is a **hard** mismatch: "another target
creature" without `other: true` fails, and so does `other: true` on "target
creature". Content words missing from the rendering are **soft** (a review note).

The phrase tables below are keyed by manifest vocabulary (selector fields,
effect nodes, cost kinds, condition kinds, static nodes). A name with no row is
*unrenderable*, which is a hard mismatch, so a new manifest entry can never
render as blank; ``tests/test_intake_v06.py`` checks every manifest name has a row.
"""

from __future__ import annotations

import json
import re

from . import plurals
from .normalize import strip_reminder_text, substitute_tilde


class Unrenderable(Exception):
    pass


# ------------------------------------------------------------------ number words

_NUMBER_WORDS = {w: str(i) for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}


def _numbers(text: str) -> set[str]:
    words = re.findall(r"[a-z]+|\d+", text.lower())
    return {_NUMBER_WORDS.get(w, w) for w in words if w.isdigit() or w in _NUMBER_WORDS} - {"0"}


# ------------------------------------------------------------------ selectors

SELECTOR_FIELDS = ("self", "ref", "relation", "definition", "of", "mode", "quantity", "other", "supertypes",
                   "state", "notTypes", "notSubtypes", "subtypes", "types", "controller", "stats", "zone", "token",
                   "anyTypes", "anySubtypes", "name", "colors", "anyColors", "attacking",
                   "keywords", "notSupertypes", "commander",              # 0.25 (engine 0.3.36)
                   "attachedBy", "anyOf",                                 # 0.26 (engine 0.3.37)
                   "anyKeywords", "notKeywords", "attackedThisTurn",      # 0.27 (engine 0.3.38)
                   "historic",                                            # 0.40 (engine 0.3.57)
                   "sharesTypeWith",                                      # 0.43 (engine 0.3.65)
                   "sharesWithHost",                                      # 0.45 (engine 0.3.69)
                   "kind", "withTargets",                                 # 0.48 (engine 0.3.79)
                   "colorless")                                           # 0.46 (engine 0.3.76)
_COLOR_WORD = {"W": "white", "U": "blue", "B": "black", "R": "red", "G": "green"}
_STAT_WORD = {"power": "power", "toughness": "toughness", "manaValue": "mana value"}
_OP_WORD = {"<=": "or less", ">=": "or greater", "=": ""}
_QTY = {"one": "one", "all": "all", "upTo": "up to", "exactly": "exactly"}


def _types_words(xs):
    return " or ".join(x.lower() for x in xs)


def _plural_noun(s: dict, of: str) -> str:
    """Plural noun phrase for "one or more ..." triggers. A subtype plural comes from the table in `plurals` (subtype
    alone, no `types`); a subtype the table cannot spell, or an irregular type, is unrenderable, never guessed."""
    if s.get("notSubtypes"):
        raise Unrenderable("plural with notSubtypes")
    if s.get("subtypes") and not s.get("types"):
        out = []
        for st in s["subtypes"]:
            p = plurals.plural_of(st)
            if p is None:
                raise Unrenderable(f"plural of subtype {st!r}")
            out.append(p)
        return " or ".join(out)
    nouns = [x.lower() for x in s["types"]] if s.get("types") else [{"permanent": "permanent"}.get(of, "")]
    if not nouns[0] or any(n.endswith("y") for n in nouns):
        raise Unrenderable("plural of this noun")
    return " or ".join(n + "s" for n in nouns)


def _chosen_word(x) -> str:
    """0.27: a `{"chosen": kind}` list entry reads back the choice made as the permanent entered."""
    if isinstance(x, dict):
        return {"creatureType": "<of the chosen creature type>", "color": "<of the chosen color>"}.get(
            x.get("chosen"), f"<chosen {x.get('chosen')}>")
    return x


def render_selector(s: dict, plural: bool = False) -> str:
    for f in s:
        if f not in SELECTOR_FIELDS:
            raise Unrenderable(f"selector field {f!r}")
    if s.get("self"):
        return "~"
    if "ref" in s:
        return {"createdByPreviousEffect": "the created token",
                "movedByPreviousEffect": "the moved card",
                "triggerObject": "that creature", "chosenTarget": "that creature",
                "triggerPlayer": "that player"}.get(s["ref"], f"<ref {s['ref']}>")   # 0.26: triggerPlayer
    if "anyOf" in s:                                                 # 0.26: "creature or Vehicle"
        return " or ".join(render_selector(x, plural) for x in s["anyOf"])
    if "attachedBy" in s:                                            # 0.26: "equipped or enchanted creature"
        rest = {k: v for k, v in s.items() if k != "attachedBy"}
        return f"{render_selector(rest, plural)} attached by {render_selector(s['attachedBy'])}"
    if s.get("relation") == "host":
        noun = _types_words(s["types"]) if s.get("types") else "permanent"
        return f"enchanted or equipped {noun}"
    if "definition" in s:
        return f"a {s['definition']} (definition)"
    of = s.get("of", "any")
    mode = s.get("mode")
    if of in ("ability", "spellOrAbility"):                            # 0.48: an object on the stack
        words = ["target"] if mode == "target" else []
        if of == "ability":
            words += ([s["kind"]] if "kind" in s else []) + ["ability"] + (["you control"] if s.get("controller") == "you" else [])
        else:
            words.append("spell or ability" + (" with one or more targets" if s.get("withTargets") else ""))
        return " ".join(words)
    if of == "player":
        ctl = s.get("controller")
        who = {"you": "you", "opponent": "opponent"}.get(ctl, "player")
        if mode == "each":
            return "each opponent" if who == "opponent" else ("each player" if who == "player" else "you")
        if mode == "target":
            return f"target {who}"
        return who if who == "you" else f"a chosen {who}" if mode == "chosen" else f"an {who}" if who == "opponent" else f"a {who}"
    if of == "any" and mode == "target":
        return "any target"
    words = []
    if mode:
        words.append({"target": "target", "each": "each", "chosen": "chosen", "random": "a random"}[mode])
    q = s.get("quantity")
    if q:
        words.append(_QTY.get(q.get("kind"), q.get("kind")) + (f" {q['n']}" if "n" in q else ""))
    if s.get("other"):
        words.append("another" if mode != "each" and not q and not plural else "other")
    if "token" in s:
        words.append("token" if s["token"] else "nontoken")
    words += [x.lower() for x in s.get("supertypes", [])]
    if s.get("historic"):                                            # 0.40: "historic permanents"
        words.append("historic")
    if s.get("sharesTypeWith"):                                      # 0.43
        words.append(f"sharing a type with your {s['sharesTypeWith']}")
    words += [f"non{x.lower()}" for x in s.get("notSupertypes", [])]  # 0.25: "nonbasic"
    words += [x for x in s.get("state", [])]
    if s.get("attacking"):                                           # 0.17, effectCount position
        words.append("attacking")
    if s.get("colorless"):                                           # 0.46: "colorless spell"
        words.append("colorless")
    words += [f"non{x.lower()}" for x in s.get("notTypes", [])]
    words += [f"non-{x}" for x in s.get("notSubtypes", [])]
    if s.get("colors") or s.get("anyColors"):                        # 0.16, costAffected position: "white spells"
        if s.get("colors") and s.get("anyColors"):
            raise Unrenderable("colors with anyColors")
        words.append(" and ".join(_COLOR_WORD[c] for c in s["colors"]) if s.get("colors")
                     else " or ".join(_COLOR_WORD[c] for c in s["anyColors"]))
    if not (plural and s.get("subtypes") and not s.get("types")):    # a lone subtype plural is the noun itself
        words += [_chosen_word(x) for x in s.get("subtypes", [])]
    if s.get("anySubtypes"):                                         # 0.15, search position: "a Mountain or Plains card"
        if plural or s.get("subtypes"):
            raise Unrenderable("anySubtypes with subtypes, or as a plural")
        words.append(" or ".join(s["anySubtypes"]))
    if s.get("anyTypes") and (s.get("types") or plural):
        raise Unrenderable("anyTypes with types, or as a plural")
    kinds = s.get("types") or s.get("anyTypes")        # anyTypes (0.14): at least one of them
    noun = _types_words(kinds) if kinds else {"permanent": "permanent", "card": "card",
                                               "spell": "spell", "any": "object"}[of]
    if plural:
        noun = _plural_noun(s, of)
    if s.get("types") and of in ("spell", "card"):
        noun += f" {of}"
    words.append(noun)
    ctl = s.get("controller")
    if ctl == "you":
        words.append("you control")
    elif ctl == "opponent":
        words.append("an opponent controls")
    for st in s.get("stats", []):
        words.append(f"with {_STAT_WORD[st['stat']]} {st['value']} {_OP_WORD[st['op']]}".rstrip())
    if "zone" in s:
        words.append(f"in a {s['zone']}")
    if "name" in s:                                                  # 0.15, search position: "a card named X"
        words.append(f"named {s['name']}")
    if s.get("commander"):                                           # 0.25: "a commander"
        words.append("that is a commander")
    if s.get("keywords"):                                            # 0.25, triggerPartner: "with deathtouch"
        words.append("with " + " and ".join(str(k).replace("_", " ") for k in s["keywords"]))
    if s.get("anyKeywords"):                                         # 0.27: "with flying or vigilance"
        words.append("with " + " or ".join(str(k).replace("_", " ") for k in s["anyKeywords"]))
    if s.get("notKeywords"):                                         # 0.27: "without first strike or haste"
        words.append("without " + " or ".join(str(k).replace("_", " ") for k in s["notKeywords"]))
    if s.get("attackedThisTurn"):                                    # 0.27: "that attacked this turn"
        words.append("that attacked this turn")
    if s.get("sharesWithHost"):                                      # 0.45
        words.append({"color": "that shares a color", "creatureType": "that shares a creature type"}[s["sharesWithHost"]]
                     + " with equipped creature")
    return " ".join(words)


def selector_keys(s: dict) -> set[str]:
    keys: set[str] = set()
    if not isinstance(s, dict):
        return keys
    of = s.get("of")
    if s.get("other"):
        keys.add("another")
    ctl = s.get("controller")
    if of == "player":
        if ctl == "opponent":
            keys.add("opponent")
    elif ctl == "you":
        keys.add("ctl:you")
    elif ctl == "opponent":
        keys.add("ctl:opp")
    if s.get("mode") == "target":
        keys.add("target")
        if of == "any":
            keys.add("anytarget")
    for t in s.get("types", []) + s.get("anyTypes", []):
        keys.add(f"type:{t.lower()}")
    for t in s.get("subtypes", []) + s.get("anySubtypes", []):
        keys.add(f"sub:{t}")
    for t in s.get("notTypes", []) + s.get("notSubtypes", []):
        keys.add(f"non:{t.lower()}")
    for t in s.get("supertypes", []):
        keys.add(f"super:{t.lower()}")
    for st in s.get("state", []):
        if st in ("tapped", "untapped"):
            keys.add(st)
    if s.get("attacking"):
        keys.add("attacking")
    if (s.get("quantity") or {}).get("kind") == "upTo":
        keys.add("upto")
    for st in s.get("stats", []):
        keys.add(f"stat:{st['stat']}{st['op']}{st['value']}")
    if s.get("relation") == "host":
        keys.add("host")
    if s.get("token") is False:
        keys.add("non:token")                # "nontoken"; `token: true` has no oracle key
    if s.get("zone") in ("graveyard", "hand", "library", "exile"):
        keys.add(f"zone:{s['zone']}")
    return keys


# ------------------------------------------------------------------ amounts, costs, conditions

def render_amount(a) -> str:
    if isinstance(a, int) and not isinstance(a, bool):
        return str(a)
    if isinstance(a, dict):
        k = a.get("kind")
        if k == "fixed":
            return str(a.get("n"))
        if k == "x":
            return "X"
        if k == "stillExiled":                                       # 0.43
            return f"{a.get('times', 1)} for each card still exiled, that much"
        if k == "count":
            times = a.get("times")
            return (f"{times} times " if times not in (None, 1) else "") + \
                f"the number of {render_selector(a.get('of', {}), plural=True)}"
        if k in ("greatest", "total"):
            stat = _STAT_WORD.get(a.get("stat"), a.get("stat", "stat"))
            of = render_selector(a.get("of", {}), plural=True)
            return f"the greatest {stat} among {of}" if k == "greatest" else f"the total {stat} of {of}"
        if k == "destroyedThisWay":                                  # 0.41: "for each permanent destroyed this way"
            return "the number of permanents destroyed this way"
        if k == "diceResult":                                        # 0.35 (engine 0.3.51): "X is the result"
            return "the result"
        if k == "eventAmount":                                       # 0.26: the damage actually dealt
            return "that much"
        if k == "keywordValue":                                      # 0.29: the sum of the affected creature's bushido
            return f"the {a.get('keyword', 'keyword')} value of each affected creature"
        if k == "countersOn":                                        # 0.37: named counters on the source
            who = {"source": "~", "affected": "the affected permanent"}.get(a.get("of"))
            if who is None:
                raise Unrenderable(f"countersOn of {a.get('of')!r}")
            return f"the number of {a.get('counter')} counters on {who}"
        if k == "attachedTo":                                        # 0.37: permanents attached to the affected one
            to = {"affected": "the affected permanent", "source": "~"}.get(a.get("to"))
            if to is None:
                raise Unrenderable(f"attachedTo to {a.get('to')!r}")
            return f"the number of {render_selector(a.get('of', {}))} permanents attached to {to}"
        if k == "sharesType":                                        # 0.37: the engine leaves that creature out
            who = {"affected": "the affected creature", "source": "~"}.get(a.get("with"))
            if who is None:
                raise Unrenderable(f"sharesType with {a.get('with')!r}")
            return f"the number of other {render_selector(a.get('of', {}), plural=True)} that share a type with {who}"
        if k == "opponentsWhoControl":                               # 0.49
            return f"the number of opponents who control a {render_selector(a.get('of', {}))}"
        if k == "statOf":
            of = a.get("of")
            who = {"source": "~'s", "target": "that creature's", "triggerObject": "the triggering object's"}.get(of)
            if who is None:
                raise Unrenderable(f"statOf of {of!r}")
            return f"{who} {_STAT_WORD.get(a.get('stat'), a.get('stat', 'stat'))}"
        raise Unrenderable(f"amount kind {k!r}")
    raise Unrenderable(f"amount {a!r}")


COSTS = {
    "mana": lambda c: c.get("amount", ""),
    "tap": lambda c: "{T}",
    "untap": lambda c: "{Q}",
    "exert": lambda c: "exert ~",
    "sacrifice": lambda c: (f"sacrifice {c['count']} " if c.get("count", 1) != 1 else "sacrifice ")
                           + render_selector(c.get("selector", {}), plural=c.get("count", 1) != 1),
    "discard": lambda c: f"discard {c.get('count', 1)} card" + ("s" if c.get("count", 1) != 1 else ""),
    "payLife": lambda c: f"pay {c.get('amount')} life",
    "exile": lambda c: "exile " + render_selector(c.get("selector", {})),                  # 0.46
    "loyalty": lambda c: ("+" if c["amount"] > 0 else "\u2212" if c["amount"] < 0 else "") + str(abs(c["amount"])),  # 0.46
    "removeCounters": lambda c: f"remove {c.get('count')} +1/+1 counter" + ("s" if c.get("count") != 1 else "") + " from ~",
}

CONDITIONS = {
    "controls": lambda c: (f"you control at least {c['atLeast']} " if "atLeast" in c else "you control ")
                          + render_selector(c.get("selector", {})),
    "controlsCommander": lambda c: "you control your commander",
    "host": lambda c: "equipped creature is " + render_selector(c.get("selector", {})),     # 0.25
    "is": lambda c: "~ is " + render_selector(c.get("selector", {})),                        # 0.26
    "opponents": lambda c: f"you have at least {c.get('atLeast')} opponents",
    "selfState": lambda c: f"~ is {' and '.join(c.get('state', []))}",
    "turn": lambda c: f"it's {c.get('whose')} turn",
    "firstCombatPhase": lambda c: "it's the first combat phase of the turn",                 # 0.28
    "step": lambda c: f"during the {'end of combat' if c.get('step') == 'endOfCombat' else c.get('step')} step",  # 0.28
    "enduringStory": lambda c: "you have an enduring story",                                # 0.38
    "noMonarch": lambda c: "there is no monarch",                                           # 0.47
    "graveyardCount": lambda c: f"there are {c.get('atLeast')} or more {render_selector(c.get('selector', {}))} "  # 0.49
                                "in your graveyard",
    "enteredThisTurn": lambda c: "~ entered this turn",                                     # 0.46
    "not": lambda c: f"not ({render_condition(c.get('of', {}))})",
    "all": lambda c: " and ".join(render_condition(x) for x in c.get("of", [])),
    "any": lambda c: " or ".join(render_condition(x) for x in c.get("of", [])),
}


def render_condition(c: dict) -> str:
    k = c.get("condition")
    if k not in CONDITIONS:
        raise Unrenderable(f"condition {k!r}")
    return CONDITIONS[k](c)


def _condition_selectors(c) -> list[dict]:
    if not isinstance(c, dict):
        return []
    out = [c["selector"]] if isinstance(c.get("selector"), dict) else []
    of = c.get("of")
    for x in (of if isinstance(of, list) else [of] if isinstance(of, dict) else []):
        out += _condition_selectors(x)
    return out


# ------------------------------------------------------------------ effects

def _cnt(n, noun):
    n = render_amount(n)
    return f"a {noun}" if n == "1" else f"{n} {noun}s"


EFFECTS = {
    "draw": lambda e: f"{render_selector(e['target'])} draws {_cnt(e.get('count', 1), 'card')}",
    "destroy": lambda e: f"destroy {render_selector(e['target'])}",
    "transform": lambda e: f"transform {render_selector(e['target'])}",                      # 0.27
    "tap": lambda e: f"tap {render_selector(e['target'])}",                                  # 0.25
    "destroyAll": lambda e: f"destroy all {render_selector(e['target'])}",
    "damage": lambda e: f"~ deals {render_amount(e['amount'])} damage to {render_selector(e['target'])}",
    "additionalLand": lambda e: f"{render_selector(e['target'])} may play {e.get('count')} additional land(s) this turn",  # 0.38
    "gainLife": lambda e: f"{render_selector(e['target'])} gains {render_amount(e['amount'])} life",
    "loseLife": lambda e: f"{render_selector(e['target'])} loses {render_amount(e['amount'])} life",
    "counter": lambda e: f"counter {render_selector(e['target'])}",
    "lookTop": lambda e: f"look at the top {_cnt(e.get('count', 1), 'card')} of your library, you may take up to "  # 0.39
                         f"{e['take']['upTo']} {render_selector(e['take']['filter'])} into your hand, the rest: {e.get('rest')}",
    "pay": lambda e: f"pay {e.get('mana')}",                                                 # 0.39
    "choose": lambda e: f"choose a {'creature type' if e.get('choice') == 'creatureType' else e.get('choice')}",  # 0.39
    "proliferate": lambda e: "proliferate",                                                  # 0.41
    "addMana": lambda e: _render_add_mana(e),
    "createToken": lambda e: _render_create_token(e),
    "addCounters": lambda e: f"put {render_amount(e['count'])} {'+1/+1' if e.get('kind') == 'p1p1' else e.get('kind')} "
                             f"counter(s) on {render_selector(e['target'])}",
    "moveZone": lambda e: f"put {render_selector(e['target'])} into {e.get('destination')}",
    "preventDamage": lambda e: f"prevent the next {render_amount(e['amount'])} damage to {render_selector(e['target'])}",
    "copyPermanent": lambda e: f"~ enters as a copy of {render_selector(e['target'])}",
    "copySpell": lambda e: f"copy {render_selector(e['target'])}"
                           + (" and you may choose new targets" if e.get("newTargets") == "choose" else ""),
    "chooseNewTargets": lambda e: f"you may choose new targets for {render_selector(e['target'])}",   # 0.48
    "attach": lambda e: f"attach {render_selector(e['attachment'])} to {render_selector(e['to'])}",
    "unattach": lambda e: f"unattach {render_selector(e['attachment'])}",
    "enterTapped": lambda e: "~ enters tapped",
    "enterWithCounters": lambda e: f"~ enters with {render_amount(e['count'])} +1/+1 counter(s)",
    "skip": lambda e: "skip that event",
    # since 0.7 (engine 0.3.2): resolution-created effects; duration defaults to untilEndOfTurn
    # since 0.20 (engine 0.3.27): "sacrifice it" in a triggered ability
    "sacrifice": lambda e: f"sacrifice {render_selector(e['target'])}",
    "pump": lambda e: f"{render_selector(e['target'])} gets {_signed(e.get('power'))}/{_signed(e.get('toughness'))}"
                      + _effect_duration(e),
    "grantKeyword": lambda e: f"{render_selector(e['target'])} gains "
                              + " and ".join(k.replace('_', ' ') for k in _granted(e))
                              + _effect_duration(e),
    "removeKeyword": lambda e: f"{render_selector(e['target'], plural=True)} lose "
                               + " and ".join(k.replace('_', ' ') for k in _granted(e))
                               + _effect_duration(e),
    "gainControl": lambda e: f"gain control of {render_selector(e['target'])}" + _effect_duration(e),
    # since 0.12 (engine 0.3.11, D1): commander-identity mana, activated abilities only.
    "addManaIdentity": lambda e: f"{render_selector(e['target'])} adds one mana of any color "
                                  f"in {'their' if e['target'].get('controller') == 'you' else 'its'} "
                                  f"commander's color identity",
    # since 0.15 (engine 0.3.16): a library search
    "search": lambda e: _render_search(e),
    # since 0.23 (engine 0.3.30): "roll a d20", "roll two d6" (706); only `you` rolls
    "rollDice": lambda e: _render_roll_dice(e),
    # since 0.49 (engine 0.3.80)
    "cantAttack": lambda e: f"{render_selector(e['target'])} can't attack {e.get('players')} or their planeswalkers this combat",
    # since 0.28 (engine 0.3.42, card batch 4)
    "untap": lambda e: f"untap {render_selector(e['target'])}",
    "becomePrepared": lambda e: f"{render_selector(e['target'])} becomes prepared",            # 0.49
    "attackCost": lambda e: f"until your next turn, creatures can't attack {render_selector(e['target'])} unless their "
                            f"controller pays {e.get('cost')} for each",                      # 0.49
    # since 0.32 / 0.34 (engine 0.3.48, 0.3.50, batch 6a): discard and scry
    "discard": lambda e: f"{render_selector(e['target'])} discards {_cnt(e.get('count', 1), 'card')}",
    "scry": lambda e: f"{render_selector(e['target'])} scries {render_amount(e.get('count', 1))}",
    "additionalCombatPhase": lambda e: "after this phase, there is an additional combat phase",
    "mustBlock": lambda e: f"{render_selector(e['target'])} blocks {render_selector(e['attacker'])} this turn if able",
    "castFromGraveyard": lambda e: f"you may cast {render_selector(e['target'])} this turn",
    "becomeMonarch": lambda e: f"{render_selector(e['target'])} becomes the monarch",       # 0.47
    "chooseSource": lambda e: "the next time a source of your choice would deal damage this turn, that damage is "
                              f"dealt to {render_selector(e['target'])} instead",
    "cantCast": lambda e: f"{e.get('players')} can't cast spells this turn",
    "castFree": lambda e: "you may cast " + (render_selector(e["filter"]) if e.get("filter") else "a spell")   # 0.44
                          + (f" with mana value {e.get('compare')} {render_amount(e['manaValue'])}" if "manaValue" in e else "")
                          + " from your hand without paying its mana cost",
    "exileTop": lambda e: f"exile the top {render_amount(e.get('count', 1))} of your library, you may play it "   # 0.43
                          f"({e.get('play')})",
    "delayed": lambda e: f"at {e.get('at')}: " + ", ".join(render_effect(x) for x in e['ability']['effects']),    # 0.43
    "attackingCopies": lambda e: "for each opponent other than defending player, create a token copy that's tapped "
                                 "and attacking that player" + (". exile the tokens at end of combat"
                                                                if e.get("exileAtEndOfCombat") else ""),
    "reflexive": lambda e: "when you do, " + ", then ".join(render_effect(x) for x in
                                                           (e.get("ability") or {}).get("effects", [])),
}


def _render_roll_dice(e: dict) -> str:
    if e.get("target") == {"mode": "each", "of": "player"}:            # 0.49
        return f"each player rolls a d{e.get('sides')}"
    if e.get("target") != {"controller": "you", "of": "player"}:
        raise Unrenderable("rollDice by a player other than you")
    n = render_amount(e.get("count", 1))
    text = f"roll {'a' if n == '1' else n} d{e.get('sides')}"
    if "plus" in e:                                                    # 0.48: a number added to the roll, and its rows
        text += f" and add {render_amount(e['plus'])}"
        for row in e.get("results", []):
            span = f"{row['min']}-{row['max']}" if "max" in row else f"{row['min']}+"
            text += f". {span}: " + ", then ".join(render_effect(x) for x in row["effects"])
    return text

_SEARCH_DEST = {"battlefield": "onto the battlefield", "battlefieldTapped": "onto the battlefield tapped",
                "hand": "into your hand", "graveyard": "into your graveyard", "exile": "exile",
                "libraryTop": "on top of your library"}


def _render_search(e: dict) -> str:
    """"search your library for up to two basic land cards, reveal them, put one onto the battlefield tapped and
    the other into your hand, then shuffle". Only the engine's own slots are read; an unknown destination or a
    library other than yours is unrenderable, never guessed."""
    f = e.get("filter")
    if not isinstance(f, dict) or e.get("library", "you") != "you":
        raise Unrenderable("search without a filter, or of another library")
    n = render_amount(e.get("count", 1))
    many = bool(e.get("anyNumber")) or n != "1"
    qty = "any number of" if e.get("anyNumber") else (f"up to {n}" if e.get("upTo") else ("a" if n == "1" else n))
    what = render_selector(f)
    what = re.sub(r"\bcard\b", "cards", what, count=1) if many else what
    dests = e.get("destinations") or [e.get("destination")]
    if not all(d in _SEARCH_DEST for d in dests):
        raise Unrenderable(f"search destination {dests!r}")
    put = " and ".join(_SEARCH_DEST[d] for d in dests)
    shuffle = e.get("shuffle")
    if shuffle not in ("after", "beforePlacing", "none"):
        raise Unrenderable(f"search shuffle {shuffle!r}")
    text = f"search your library for {qty} {what}" + (", reveal them" if e.get("reveal") else "")
    if shuffle == "beforePlacing":
        return text + f", then shuffle and put them {put}"
    return text + f", put them {put}" + (", then shuffle" if shuffle == "after" else "")


def _granted(e: dict) -> list[str]:
    """The keywords a resolution grantKeyword gives: `keywords` (0.14, spell position) or the one `keyword`."""
    return list(e.get("keywords") or [str(e.get("keyword", ""))])


def _render_create_token(e: dict) -> str:
    # since 0.12 (engine 0.3.11, D2): a predefined token (e.g. Treasure) carries no name/P/T/types/
    # subtypes/keywords of its own -- those fields are excused (requiredUnless: predefined).
    if e.get("predefined"):
        return f"{render_selector(e['target'])} creates {_cnt(e.get('count', 1), e['predefined'])}"
    return (f"{render_selector(e['target'])} creates "
            f"{_cnt(e.get('count', 1), '')}".rstrip()
            + f" {e.get('power')}/{e.get('toughness')} "
            + (" " + "/".join(e["colors"]) if e.get("colors") else "")
            + " " + " ".join(list(e.get("subtypes", [])) + [t.lower() for t in e.get("types", [])])
            + f" token named {e.get('name')}"
            + (" with " + " and ".join(k.replace('_', ' ') for k in e["keywords"])
               if e.get("keywords") else "")
            # since 0.20 (engine 0.3.27): the token's own abilities, rendered as a card's
            + ("".join(f' with "{render_ability(a)}"' for a in e["abilities"]) if e.get("abilities") else ""))


def _effect_duration(e: dict) -> str:
    return "" if e.get("duration") == "indefinite" else " until end of turn"


def _render_add_mana(e: dict) -> str:
    colors = [e.get("color")] + list(e.get("orColors", []))
    n = e.get("amount", 1)
    if len(colors) == 1:
        return "add " + f"{{{colors[0]}}}" * (n if isinstance(n, int) and n > 0 else 1)
    choice = " or ".join(f"{{{c}}}" for c in colors)
    return f"add {choice}" if n == 1 else f"add {n} mana, each {choice}"

_DEST_ZONE = {"graveyard": "graveyard", "hand": "hand", "exile": "exile", "libraryTop": "library",
              "libraryBottom": "library"}


def render_effect(e: dict) -> str:
    n = e.get("node")
    if n not in EFFECTS:
        raise Unrenderable(f"effect node {n!r}")
    text = EFFECTS[n](e)
    if e.get("optional") is True:                      # since 0.22 (engine 0.3.29): "you may" / "if you do"
        text = "you may " + text
    if e.get("ifYouDid") is True:
        text = "if you do, " + text
    if e.get("ifYouDidNot") is True:                   # since 0.30 (engine 0.3.46)
        text = "if you don't, " + text
    return text


# ------------------------------------------------------------------ abilities

STATICS = {
    "modifyPT": lambda a: f"{_signed(a.get('power'))}/{_signed(a.get('toughness'))}",
    "setPT": lambda a: f"base power and toughness {a.get('power')}/{a.get('toughness')}",
    "definePT": lambda a: f"power {a.get('power')} and toughness {a.get('toughness')}",
    "grantKeyword": lambda a: f"has {str(a.get('keyword', '')).replace('_', ' ')}",
    "removeKeyword": lambda a: f"loses {str(a.get('keyword', '')).replace('_', ' ')}",
    "removeAllAbilities": lambda a: "loses all abilities",
    "castForManaValue": lambda a: "you may pay {X} rather than pay the mana cost for "            # 0.44
                                  f"{render_selector(a['spells'])} you cast, X being its mana value",
    "freeFirstEquip": lambda a: "you may pay {0} for the first equip ability you activate each turn",   # 0.40
    "equipAtInstantSpeed": lambda a: "you may activate equip abilities as an instant",                  # 0.40
    "grantAbility": lambda a: "has an ability (" + str((a.get("ability") or {}).get("kind")) + ")",   # 0.25
    "changeTypes": lambda a: "is " + " ".join(list(a.get("addSubtypes", [])) + [t.lower() for t in a.get("addTypes", [])])
                             + (" and loses " + " ".join([t.lower() for t in a.get("removeTypes", [])]
                                                         + list(a.get("removeSubtypes", [])))
                                if a.get("removeTypes") or a.get("removeSubtypes") else ""),
    "changeColors": lambda a: "is " + "/".join(a.get("colors", [])),
    "setController": lambda a: f"{a.get('player', 'you')} control(s) it",
    # since 0.28 (engine 0.3.42): rule statics
    "attackCost": lambda a: f"can't attack {a.get('defender')} unless their controller pays {a.get('cost')} for each",
    "cantCast": lambda a: f"{a.get('players')} can't cast more than {a.get('moreThan')} spell each turn",
    "noMaximumHandSize": lambda a: "has no maximum hand size",
    # since 0.38 (engine 0.3.55)
    "castAsThoughFlash": lambda a: f"{a.get('players')} may cast {render_selector(a.get('spells', {}))} as though they had flash",
    "extraTrigger": lambda a: "has triggered abilities that trigger an additional time",
    # since 0.47 (engine 0.3.78)
    "castFromGraveyard": lambda a: f"{a.get('players')} may cast {render_selector(a.get('spells', {}))} from the graveyard "
                                   f"({a.get('during')}), with a {a.get('withCounter')} counter",
    # since 0.46 (engine 0.3.76)
    "attackLimit": lambda a: f"no more than {a.get('moreThan')} creature can attack each combat",
    "cantBeCountered": lambda a: f"{a.get('players')}: {render_selector(a.get('spells', {}))} can't be countered",
    "castFromTop": lambda a: f"{a.get('players')} may cast {render_selector(a.get('spells', {}))} from the top of the library",
    "extraDice": lambda a: f"{a.get('players')} roll {a.get('extra')} extra die and ignore the lowest",
    "loyaltyAtInstantSpeed": lambda a: "you may activate loyalty abilities any time you could cast an instant",
    "noLegendRule": lambda a: "the legend rule doesn't apply",
    "attacksIfAble": lambda a: "attacks each combat if able",
    "seeTopCard": lambda a: f"{a.get('players')} may look at the top card of the library any time",
}

_DURATION = {"untilEndOfTurn": " until end of turn", "indefinite": "", "whileSourceRemains": "",
             "asLongAs": " for as long as"}
_TRIGGERS = {"attacks": "attacks", "dealsDamage": "deals damage", "dies": "dies", "draw": "draws a card",
             "endStep": "end step", "entersBattlefield": "enters", "leavesBattlefield": "leaves the battlefield",
             "upkeep": "upkeep", "firstMainPhase": "first main phase",
             "blocks": "blocks", "becomesBlocked": "becomes blocked", "isDealtDamage": "is dealt damage",
             "rollsDice": "rolls one or more dice",   # since 0.23 (engine 0.3.30): once per roll instruction
             "gainsLife": "gains life",               # 0.39
             "leavesGraveyard": "leaves your graveyard",   # 0.41
             "becomesTapped": "becomes tapped", "becomesTarget": "becomes the target of a spell or ability",
             "castSpell": "is cast",                   # since 0.26 (engine 0.3.37)
             "attacksUnblocked": "attacks and isn't blocked",    # 0.46
             "beginningOfCombat": "beginning of combat"}         # 0.45


_ONE_OR_MORE_VERB = {"dies": "die", "entersBattlefield": "enter", "leavesBattlefield": "leave the battlefield",
                     "attacks": "attack", "dealsDamage": "deal damage"}


def _event_phrase(t: dict, plural: bool) -> str:
    """The verb phrase of a trigger: "attacks", "deals combat damage to an opponent", "die" (one or more)."""
    on = t.get("on")
    if on == "dealsDamage":                     # engine 0.3.8: `combat` and `recipient`
        phrase = ("deal" if plural else "deals") + (" combat damage" if t.get("combat") else " damage")
        rec = t.get("recipient")
        return phrase + (f" to {render_selector(rec)}" if isinstance(rec, dict) else "")
    if plural:
        return _ONE_OR_MORE_VERB[on]
    # 0.3.26 (v0.19): `orOn` is the other events of one "X or Y" trigger, in order ("enters or attacks").
    others = [x for x in (t.get("orOn") or []) if x in _TRIGGERS]
    return " or ".join([_TRIGGERS[on]] + [_TRIGGERS[x] for x in others])


def _signed(n):
    if isinstance(n, dict):                                          # 0.29: an amount object in a modifyPT static
        return "+" + render_amount(n)
    return f"+{n}" if isinstance(n, int) and n >= 0 else str(n)


def render_ability(a: dict) -> str:
    k = a.get("kind")
    if k == "chapter":                                                                        # 0.49
        numbers = ", ".join("I II III IV V VI VII VIII IX X".split()[n - 1] for n in a.get("chapters", []))
        return numbers + " — " + ", ".join(render_effect(x) for x in a.get("effects", []))
    if k == "costModifier":
        return _render_cost_ability(a)
    if k == "keyword":
        kw = str(a.get("keyword", "")).replace("_", " ")
        return f"{kw} {a['n']}" if isinstance(a.get("n"), int) and not isinstance(a.get("n"), bool) else kw
    if k == "ward":
        return "ward " + ", ".join(COSTS[c["cost"]](c) if c.get("cost") in COSTS else "?" for c in a.get("costs", []))
    if k == "replacement":
        return "replacement: " + json.dumps({x: a[x] for x in sorted(a) if x != "kind"}, sort_keys=True)
    if k == "static":
        node = a.get("static")
        if node not in STATICS:
            raise Unrenderable(f"static node {node!r}")
        text = STATICS[node](a) + _DURATION.get(a.get('duration'), '')
        if "affected" in a:                                          # rule statics have none
            text = f"{render_selector(a['affected'])} {text}"
        if "while" in a:
            text += f" {render_condition(a['while'])}" if a.get("duration") == "asLongAs" else f" while {render_condition(a['while'])}"
        return text
    if k == "triggered":
        t = a.get("trigger", {})
        on = t.get("on")
        if on not in _TRIGGERS:
            raise Unrenderable(f"trigger {on!r}")
        if on == "firstMainPhase":                 # 0.14: always "your" first main phase (source: you)
            body = ", then ".join(render_effect(e) for e in a.get("effects", []))
            return f"at the beginning of your {_TRIGGERS[on]}, {body}"
        if t.get("oneOrMore"):
            if on not in _ONE_OR_MORE_VERB or set(t.get("source", {})) & {"self", "relation", "ref", "definition"}:
                raise Unrenderable(f"one or more with trigger {on!r}")
            src = "one or more " + render_selector(t.get("source", {}), plural=True)
        else:
            src = render_selector(t.get("source", {}))
        head = (f"at the beginning of {'each' if src in ('object',) else 'your' if src == 'you' else 'the'} {_TRIGGERS[on]}"
                if on in ("upkeep", "endStep", "beginningOfCombat") else f"whenever {src} {_event_phrase(t, bool(t.get('oneOrMore')))}")
        if "interveningIf" in a:
            head += f", if {render_condition(a['interveningIf'])}"
        body = ", then ".join(render_effect(e) for e in a.get("effects", []))
        return f"{head}, {body}"
    if k == "activated":
        costs = []
        for c in a.get("costs", []):
            if c.get("cost") not in COSTS:
                raise Unrenderable(f"cost {c.get('cost')!r}")
            costs.append(COSTS[c["cost"]](c))
        tail = []
        if a.get("timing") == "sorcery":
            tail.append("activate only as a sorcery")
        if a.get("limit") == "oncePerTurn":
            tail.append("activate only once each turn")
        if a.get("zone") == "hand":
            tail.append("activate only from your hand")
        if "activateIf" in a:
            tail.append(f"activate only if {render_condition(a['activateIf'])}")
        text = ", ".join(costs) + ": " + ", then ".join(render_effect(e) for e in a.get("effects", []))
        if "costModifier" in a:
            tail.insert(0, render_cost_modifier("this ability", a["costModifier"], "activate"))
        return text + ("" if not tail else ". " + ". ".join(tail))
    if k == "spell":
        return render_spell(a)
    raise Unrenderable(f"ability kind {k!r}")


_TURN_WORDS = {None: "", "any": "", "casterTurn": " during the caster's turn",
               "notCasterTurn": " except during the caster's turn"}


def render_cost_modifier(subject: str, m: dict, what: str, verb: str = "costs") -> str:
    """One row for all three places a cost modifier lives: the ability kind, the card field `costModifier`
    and an activated ability's own field."""
    for f in m:
        if f not in ("kind", "appliesTo", "direction", "amount", "turn", "affected", "keywordAbility", "targeting"):
            raise Unrenderable(f"cost modifier field {f!r}")
    amount, direction, turn = m.get("amount", {}), m.get("direction"), m.get("turn")
    if direction not in ("increase", "reduce") or turn not in _TURN_WORDS:
        raise Unrenderable(f"cost modifier {direction!r} {turn!r}")
    word = "more" if direction == "increase" else "less"
    if "totalManaValue" in amount:
        mana, count = "{X}", f", where X is the total mana value of {render_selector(amount['totalManaValue'])}"
    else:
        mana = amount.get("mana", "")
        count = f" for each {render_selector(amount['per'])}" if "per" in amount else ""
    return f"{subject} {verb} {mana} {word} to {what}{_TURN_WORDS[turn]}{count}"


def _render_cost_ability(a: dict) -> str:
    affected = dict(a.get("affected", {}))
    who = affected.pop("controller", None)
    if a.get("appliesTo") == "activated":
        if affected != {"of": "permanent"} or who != "you":
            raise Unrenderable("activated cost modifier on another source")
        subject = (f"{a['keywordAbility']} " if "keywordAbility" in a else "") + "abilities you activate"
        if "targeting" in a:
            subject += f" that target {render_selector(a['targeting'])}"
        return render_cost_modifier(subject, a, "activate", "cost")
    if a.get("appliesTo") != "spell" or "targeting" in a or "keywordAbility" in a:
        raise Unrenderable("cost modifier appliesTo")
    words = render_selector(affected)
    if who:
        words += " you cast" if who == "you" else " your opponents cast"
    return render_cost_modifier(words, a, "cast", "cost")


def _cost_keys(m: dict) -> set[str]:
    """What a modifier says that the general selector inventory cannot: direction, mana, count, colours,
    turn, whose spells or abilities."""
    amount = m.get("amount", {})
    keys = {f"cost:{m.get('direction')}"}
    keys.add("cost:total" if "totalManaValue" in amount else f"cost:{amount.get('mana')}")
    if "per" in amount:
        keys.add("cost:per")
    if m.get("turn") in ("casterTurn", "notCasterTurn"):
        keys.add(f"cost:{m['turn']}")
    affected = m.get("affected") or {}
    keys |= {f"cost:colour:{c}" for c in affected.get("colors", []) + affected.get("anyColors", [])}
    if "affected" in m and affected.get("controller"):
        keys.add(f"cost:by:{affected['controller']}")
    if "keywordAbility" in m:
        keys.add(f"kw:{m['keywordAbility']}")
    if "targeting" in m:
        keys.add("target")
    return keys


_COST_SENTENCE = re.compile(r"[^.:]*?\bcosts? ((?:\{[^}]+\})+) (more|less) to (?:cast|activate)\b[^.]*")


def _oracle_cost_keys(low: str) -> tuple[set[str], str]:
    """(cost keys, the text with "you cast" / "you activate" / "your opponents cast" of cost sentences taken
    out, so the general inventory does not read them again)."""
    keys: set[str] = set()
    out = low
    for m in _COST_SENTENCE.finditer(low):
        sentence = m.group(0)
        mana, word = m.group(1).upper(), m.group(2)
        keys.add(f"cost:{'increase' if word == 'more' else 'reduce'}")
        keys.add("cost:total" if "total mana value of" in sentence else f"cost:{mana}")
        if " for each " in sentence:
            keys.add("cost:per")
        if re.search(r"except during (?:its controller|the caster)'s turn|during (?:turns other than yours|"
                     r"an opponent's turn)", sentence):
            keys.add("cost:notCasterTurn")
        elif re.search(r"during (?:your|the caster's) turn", sentence):
            keys.add("cost:casterTurn")
        subject = sentence[:m.start(1) - m.start()]
        keys |= {f"cost:colour:{c}" for c, w in _COLOR_WORD.items() if re.search(rf"\b{w}\b", subject)}
        if re.search(r"\bequip abilities\b", subject):
            keys.add("kw:equip")                  # `keywordAbility`; "equip" is not in the manifest's keywords
        cleaned = sentence
        for phrase, who in ((" your opponents cast", "opponent"), (" you cast", "you"), (" you activate", "you")):
            if phrase in subject:
                keys.add(f"cost:by:{who}")
                cleaned = cleaned.replace(phrase, " ")
        out = out.replace(sentence, cleaned)
    return keys, out


def render_spell(sp: dict) -> str:
    text = ", then ".join(render_effect(e) for e in sp.get("effects", []))
    if sp.get("overload"):                                             # 0.44
        text += f". overload {sp['overload']}"
    if "flashback" in sp:
        cost = sp["flashback"]
        text += ". flashback " + (cost.get("mana") or "tap an untapped " + render_selector(cost["tap"]))
    return text


# ------------------------------------------------------------------ DSL inventory

def _walk_keys(o, keys: set[str]) -> None:
    """Qualifiers carried anywhere in an ability/spell body."""
    if isinstance(o, dict):
        if "direction" in o and isinstance(o.get("amount"), dict):
            keys.update(_cost_keys(o))
            # `affected.controller` is "you cast" / "you activate", not "you control": keyed by _cost_keys
            for name in ("affected", "targeting"):
                sel = o.get(name)
                if isinstance(sel, dict):
                    keys.update(selector_keys({k: v for k, v in sel.items() if k != "controller" or name == "targeting"}))
            for sel in (o["amount"].get("per"), o["amount"].get("totalManaValue")):
                if isinstance(sel, dict):
                    keys.update(selector_keys(sel))
            return
        node = o.get("node")
        if o.get("oneOrMore") is True:
            keys.add("oneormore")
        if o.get("combat") is True and o.get("on") == "dealsDamage":
            keys.add("combat")                          # "deals combat damage" (engine 0.3.8, `trigger.combat`)
        if node == "moveZone" and o.get("destination") in _DEST_ZONE:
            keys.add(f"zone:{_DEST_ZONE[o['destination']]}")
        if node == "enterTapped":
            keys.add("tapped")
        if node == "createToken":
            keys.update(f"type:{t.lower()}" for t in o.get("types", []))
            keys.update(f"sub:{t}" for t in o.get("subtypes", []))
            keys.update(f"kw:{k}" for k in o.get("keywords", []))
        if (o.get("static") in ("grantKeyword", "removeKeyword") or node == "grantKeyword") and o.get("keyword"):
            keys.add(f"kw:{o['keyword']}")
        if node == "grantKeyword":
            keys.update(f"kw:{k}" for k in o.get("keywords", []))
        if o.get("static") == "changeTypes":
            for f in ("addTypes", "removeTypes"):
                keys.update(f"type:{t.lower()}" for t in o.get(f, []))
            for f in ("addSubtypes", "removeSubtypes"):
                keys.update(f"sub:{t}" for t in o.get(f, []))
        if o.get("zone") == "hand" and o.get("kind") == "activated":
            keys.add("zone:hand")
        if "except" in o and isinstance(o["except"], dict):
            keys.update(f"kw:{k}" for k in o["except"].get("keywords", []))
            keys.update(f"type:{t.lower()}" for t in o["except"].get("types", []))
        for name, v in o.items():
            if name in ("target", "source", "affected", "selector", "attachment", "to", "recipient") and isinstance(v, dict) \
                    and ("of" in v or "self" in v or "relation" in v or "ref" in v or "definition" in v):
                keys.update(selector_keys(v))
            _walk_keys(v, keys)
    elif isinstance(o, list):
        for x in o:
            _walk_keys(x, keys)


def unit_keys(body: dict) -> set[str]:
    keys: set[str] = set()
    _walk_keys(body, keys)
    return keys


# ------------------------------------------------------------------ oracle inventory

class Vocabulary:
    """Words the oracle-side extraction looks for, read from the manifest."""

    def __init__(self, manifest: dict):
        v = manifest["v06"]
        sel_types = v["selector"]["fields"]["types"].get("values") or []
        self.types = sorted({t.lower() for t in list(manifest["cardTypes"]) + list(sel_types)})
        self.subtypes = sorted(v["subtypes"])
        self.keywords = sorted(manifest["keywords"])
        self.normalize = dict(v.get("subtypeNormalize", {}))


_SELF_REF = re.compile(r"\b[Tt]his (creature|land|artifact|enchantment|permanent|spell|card|Equipment|Aura)\b")


def _legendary(type_line: str) -> bool:
    return "Legendary" in type_line.partition("—")[0].split()


def oracle_clean(text: str, name: str, normalize: dict | None = None, type_line: str = "") -> str:
    """Reminder text dropped, the card's own name and "this creature"-style
    self-references (current Oracle templating) replaced by ~."""
    t = _SELF_REF.sub("~", substitute_tilde(strip_reminder_text(text), name, _legendary(type_line)))
    for a, b in (normalize or {}).items():
        t = t.replace(a, b)
    return t


_HOST_PHRASE = re.compile(r"\b(?:enchanted|equipped) (?:creature|permanent|land)\b")


def host_only_types(text: str, vocab: Vocabulary) -> set[str]:
    """`type:` keys of types that the line names only inside "equipped creature" / "enchanted land" phrases. The
    engine's host selector (`{of: permanent, relation: host}`, shorthand `equippedCreature`) carries no `types`, so
    such a type is not a qualifier the DSL must repeat; any other mention of the type still is."""
    low = text.lower()
    rest = _HOST_PHRASE.sub(" ", low)
    return {f"type:{t}" for t in vocab.types
            if re.search(rf"\b{re.escape(t)}s?\b", low) and not re.search(rf"\b{re.escape(t)}s?\b", rest)}


_STAT_RE = re.compile(r"\b(power|toughness|mana value) (\d+) or (less|greater)\b")
_STAT_EQ_RE = re.compile(r"\bwith (power|toughness|mana value) (\d+)\b(?! or)")


def oracle_keys(text: str, vocab: Vocabulary) -> set[str]:
    """Qualifier inventory of already-cleaned oracle text (one line or the whole card)."""
    low = text.lower()
    keys, low = _oracle_cost_keys(low)
    if re.search(r"\b(another|other)\b", low):
        keys.add("another")
    if re.search(r"\byou control\b", low):
        keys.add("ctl:you")
    opp_ctl = re.compile(r"\b(an opponent|your opponents|opponents?) controls?\b")
    if opp_ctl.search(low):
        keys.add("ctl:opp")
    if re.search(r"\bopponents?\b", opp_ctl.sub("", low)):
        keys.add("opponent")
    if re.search(r"\btarget\b", low):
        keys.add("target")
    if "any target" in low:
        keys.add("anytarget")
    for t in vocab.types:
        if re.search(rf"\b{re.escape(t)}s?\b", low):
            keys.add(f"type:{t}")
    for s in vocab.subtypes:
        if re.search(rf"\b{re.escape(s)}(s|es)?\b", text):
            keys.add(f"sub:{s}")
    for m in re.finditer(r"\bnon-?([a-z]+)\b", low):
        keys.add(f"non:{m.group(1)}")
    for sup in ("legendary", "basic"):
        if re.search(rf"\b{sup}\b", low):
            keys.add(f"super:{sup}")
    for st in ("tapped", "untapped"):
        if re.search(rf"\b{st}\b", low):
            keys.add(st)
    if re.search(r"\battacking\b", low):
        keys.add("attacking")
    if "up to" in low:
        keys.add("upto")
    if re.search(r"\bwhenever one or more\b", low):
        keys.add("oneormore")                 # a trigger's "one or more", not the same words inside an effect
    if re.search(r"\b(?:when|whenever)\b[^,]*\bdeals? combat damage\b", low):
        keys.add("combat")                    # a trigger's "deals combat damage", not "prevent all combat damage"
    if re.search(r"\b(enchanted|equipped) (creature|permanent|land)\b", low):
        keys.add("host")
    for m in _STAT_RE.finditer(low):
        keys.add(f"stat:{m.group(1).replace('mana value', 'manaValue')}{'<=' if m.group(3) == 'less' else '>='}{m.group(2)}")
    for m in _STAT_EQ_RE.finditer(low):
        keys.add(f"stat:{m.group(1).replace('mana value', 'manaValue')}={m.group(2)}")
    for z, rx in (("graveyard", r"\bgraveyards?\b"), ("hand", r"\bhands?\b"), ("library", r"\blibrar(y|ies)\b"),
                  ("exile", r"\bexiled?\b|\bexiles\b")):
        if re.search(rx, low):
            keys.add(f"zone:{z}")
    for k in vocab.keywords:
        words = k.replace("cant_", "can't ").replace("_", " ")
        if re.search(rf"\b{re.escape(words)}\b", low):
            keys.add(f"kw:{k}")
    return keys


def _is_keyword_line(line: str, vocab: Vocabulary) -> bool:
    if re.search(r"\babilities\b", line.lower()):              # "Equip abilities you activate cost ..."
        return False
    parts = [p.strip().lower() for p in line.split(",") if p.strip()]
    words = [k.replace("cant_", "can't ").replace("_", " ") for k in vocab.keywords]
    return bool(parts) and all(any(p == w or p.startswith(w + " ") for w in words) for p in parts)


# ------------------------------------------------------------------ comparison

SOFT_WORDS = ("draw", "destroy", "counter", "life", "damage", "token", "add", "exile", "gain", "lose",
              "sacrifice", "discard", "return", "copy", "attach", "prevent", "create")


# Oracle phrases the DSL must carry or the card is wrong (ruling 2026-11-19, F7). A phrase is
# added only when a batch shows a real miss, each with a test and a negative. The renderer
# never emits these, so a card whose oracle text has one is a hard mismatch until the
# renderer learns the construct. {reason label: regex over the lower-cased oracle text}.
HARD_PHRASES = {
    "additional cost": r"\badditional costs?\b",
}


def roundtrip(card: dict, oracle_text: str, vocab: Vocabulary, type_line: str = "") -> dict:
    """{rendered, hard: [..], soft: [..], perCardFallback: bool}."""
    name = card.get("name", "~")
    text = oracle_clean(oracle_text, name, vocab.normalize, type_line)
    hard: list[str] = []
    units: list[tuple[str, dict, str]] = []  # (rendered, body, label)
    keyword_units: list[str] = [str(k) for k in card.get("keywords", [])]
    try:
        for i, a in enumerate(card.get("abilities", []) or []):
            if a.get("kind") in ("keyword", "ward"):
                keyword_units.append(render_ability(a))
                continue
            units.append((render_ability(a), a, f"ability {i}"))
        if isinstance(card.get("spell"), dict):
            units.append((render_spell(card["spell"]), card["spell"], "spell"))
    except Unrenderable as e:
        return {"rendered": "", "hard": [f"unrenderable {e}"], "soft": [], "perCardFallback": False}
    rendered = "\n".join([", ".join(keyword_units)] if keyword_units else []) \
        + ("\n" if keyword_units and units else "") + "\n".join(r for r, _, _ in units)

    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    kw_lines = [ln for ln in lines if _is_keyword_line(ln, vocab)]
    body_lines = [ln for ln in lines if ln not in kw_lines]

    # Keywords compare at card level.
    kw_dsl = {f"kw:{k.lower().replace('-', '_')}" for k in card.get("keywords", []) if isinstance(k, str)}
    kw_dsl |= {"kw:ward" for a in card.get("abilities", []) or [] if a.get("kind") == "ward"}
    kw_or = set().union(*(oracle_keys(ln, vocab) for ln in kw_lines)) if kw_lines else set()
    kw_or = {k for k in kw_or if k.startswith("kw:")}
    for k in sorted(kw_or - kw_dsl):
        hard.append(f"{k}: keyword line only")
    for k in sorted(kw_dsl - kw_or - _unit_kw(units)):
        hard.append(f"{k}: DSL keywords only")
    kw_nums = set().union(*(_numbers(ln) for ln in kw_lines)) if kw_lines else set()
    kw_render_nums = _numbers(", ".join(keyword_units))
    for n in sorted(kw_nums - kw_render_nums):
        hard.append(f"number {n}: keyword line only")

    if isinstance(card.get("costModifier"), dict):
        try:
            own = render_cost_modifier("this spell", card["costModifier"], "cast")
        except Unrenderable as e:
            return {"rendered": rendered, "hard": [f"unrenderable {e}"], "soft": [], "perCardFallback": False}
        at = next((i for i, ln in enumerate(body_lines) if "this spell cost" in ln.lower()), len(units))
        units.insert(min(at, len(units)), (own, card["costModifier"], "card costModifier"))
        rendered = "\n".join(([", ".join(keyword_units)] if keyword_units else []) + [r for r, _, _ in units])

    grouped = _group_units(body_lines, units)
    fallback = grouped is None or bool(card.get("spell") and card.get("abilities") and len(units) > 1)
    pairs = list(zip(body_lines, grouped)) if not fallback else [(" ".join(body_lines), ("\n".join(r for r, _, _ in units),
                                                                                       {"_": [b for _, b, _ in units]},
                                                                                       "card"))]
    hard += _enters_or_attacks(body_lines, units)
    for oline, (r, body, label) in pairs:
        o_keys = {k for k in oracle_keys(oline, vocab) if not k.startswith("kw:")}
        d_keys = {k for k in unit_keys(body) if not k.startswith("kw:")}
        o_kw = {k for k in oracle_keys(oline, vocab) if k.startswith("kw:")}
        d_kw = {k for k in unit_keys(body) if k.startswith("kw:")}
        where = "card" if fallback else label
        for k in sorted(o_keys - d_keys - host_only_types(oline, vocab)):
            hard.append(f"{k}: oracle only ({where})")
        for k in sorted(d_keys - o_keys):
            hard.append(f"{k}: DSL only ({where})")
        for k in sorted(o_kw - d_kw):
            hard.append(f"{k}: oracle only ({where})")
        for k in sorted(d_kw - o_kw):
            hard.append(f"{k}: DSL only ({where})")
        o_nums, r_nums = _numbers(oline), _numbers(r)
        for n in sorted(o_nums - r_nums):
            hard.append(f"number {n}: oracle only ({where})")
        for n in sorted(r_nums - o_nums - {"1"}):
            hard.append(f"number {n}: DSL only ({where})")
    for label, pat in HARD_PHRASES.items():
        if re.search(pat, " ".join(body_lines).lower()) and not re.search(pat, rendered.lower()):
            hard.append(f"phrase '{label}': oracle only")
    o_words = set(re.findall(r"[a-z]+", " ".join(body_lines).lower()))
    r_words = set(re.findall(r"[a-z]+", rendered.lower()))
    soft = []
    def has(words, w):
        return any(re.fullmatch(rf"{w}(s|es|ed|d|ing)?", x) for x in words)
    for w in SOFT_WORDS:
        if has(o_words, w) and not has(r_words, w):
            soft.append(f"'{w}' not rendered")
    return {"rendered": rendered, "hard": hard, "soft": soft, "perCardFallback": fallback}


_ENTERS_OR_ATTACKS = re.compile(r"(?:when|whenever) (?:~|this permanent) enters(?: the battlefield)? or attacks\b")


def _is_enters_or_attacks(line: str) -> bool:
    return bool(_ENTERS_OR_ATTACKS.match(line.strip().lower()))


def _group_units(body_lines: list[str], units: list) -> list | None:
    """One unit per oracle line, or None when the counts cannot be matched. "Whenever ~ enters or attacks" is one
    line and two abilities (engine COMPILER_README: one `entersBattlefield`, one `attacks`), so such a line takes the
    next two units, joined; every other line takes one."""
    out, j = [], 0
    for line in body_lines:
        n = 2 if _is_enters_or_attacks(line) else 1
        if j + n > len(units):
            return None
        chunk = units[j:j + n]
        j += n
        out.append(chunk[0] if n == 1 else ("\n".join(r for r, _, _ in chunk), {"_": [b for _, b, _ in chunk]},
                                            "+".join(lbl for _, _, lbl in chunk)))
    return out if j == len(units) else None


def _enters_or_attacks(body_lines: list[str], units: list) -> list[str]:
    """Hard mismatches for an "enters or attacks" line: the card must carry an `entersBattlefield` and an `attacks`
    ability, both about the card itself, with the same effects."""
    if not any(_is_enters_or_attacks(ln) for ln in body_lines):
        return []
    mine: dict[str, list] = {}
    for _, body, _ in units:
        t = body.get("trigger") if isinstance(body, dict) else None
        if isinstance(t, dict) and t.get("source") == {"self": True} and t.get("on") in ("entersBattlefield", "attacks"):
            mine.setdefault(t["on"], []).append(body.get("effects"))
    msg = "enters or attacks: needs two abilities, `entersBattlefield` and `attacks`, both with source self and the same effects"
    ok = all(mine.get(k) for k in ("entersBattlefield", "attacks")) and any(
        e == a for e in mine["entersBattlefield"] for a in mine["attacks"])
    return [] if ok else [msg]


def _unit_kw(units) -> set[str]:
    out: set[str] = set()
    for _, body, _ in units:
        out |= {k for k in unit_keys(body) if k.startswith("kw:")}
    return out
