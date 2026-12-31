"""Round-trip text, one part: amounts, costs, conditions, effects and abilities as English."""

from __future__ import annotations

import json
import re

from .roundtrip_selectors import Unrenderable, _STAT_WORD, render_selector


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


def render_spell(sp: dict) -> str:
    text = ", then ".join(render_effect(e) for e in sp.get("effects", []))
    if sp.get("overload"):                                             # 0.44
        text += f". overload {sp['overload']}"
    if "flashback" in sp:
        cost = sp["flashback"]
        text += ". flashback " + (cost.get("mana") or "tap an untapped " + render_selector(cost["tap"]))
    return text
