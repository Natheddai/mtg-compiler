"""Card batch 3: lands and entering (ruling COMPILER-2026-12-17-batch3; engine 0.3.38, DSL v0.27; COMPILER_README
"Engine 0.3.38").

Every word is read from the pinned manifest (C3): `entryReplacements` (`nodes` / `nodesSince`, `scopes` / `scopesSince`,
`otherScopeNodes`, `affectedFields`, `copySourceFields`, `chooseKinds`, `unless.conditions` / `unlessConditionsSince`,
`optionalCost`), `v06.selector.chosen`, the selector fields and their positions (`positionsSince`, `since`,
`valuesSince`), `v06.effects.addMana.slots` (`spendOnly`, `rider`, `couldProduce`, `combinations`), `manaPatternHybrid`,
the `controls` / `opponents` condition kinds (`anySelectorSince`, `atLeastSince`, `supportedSince`), `eachTarget`,
`randomTarget`, `v06.dfc`, `triggerShapes` / `triggerShapesSince`, `watcherSource`, the trigger field `atLeast`, and
`v06.activatedTargets`. A phrase the manifest cannot say leaves the sentence unread (None -> residue) or is refused by name
(`Refused`), never emitted in part (C4).

Like `batch2.py` and `mana_timing.py`, `read` is tried only after every older reader leaves a sentence unread, so every
older output is unchanged; and only at DSL 0.27 or later (I13).

Sentence readers (`read`):
  P078  ~|This <type> enters [the battlefield] tapped unless you have <N> or more opponents.
                                     -> entry replacement, `unless` {"condition":"opponents","atLeast":N}
  P079  As ~|this <type> enters, you may reveal a|an <noun>[ or [a|an ]<noun>...] card from your hand. If you don't,
        ~|this <type>|it enters tapped.  (the two sentences are joined first, `join`)
                                     -> `enterTapped` with `optionalCost` {"kind":"reveal","from":"hand","card":{...}}
  P080  <plural noun phrase> enter [the battlefield] tapped.     (not the card itself)
                                     -> scope `other`, `affected` the noun phrase, `enterTapped`
  P081  [You may have ]~|this <type> enter[s] [the battlefield] as a copy of any|a|an <noun phrase> on the battlefield.
                                     -> `enterAsCopy` `of` the noun phrase (`optional` true with "You may have")
  P082  As ~|this <type> enters, choose a creature type|a color.   -> `instead` {"node":"choose","choose":...}
  P083  <a P053 cost-modifier sentence> with "of the chosen type|color" after its noun
                                     -> P053's ability with `subtypes|colors` [{"chosen":"creatureType|color"}]
  P084  <costs>: Add one mana of any color that <noun phrase> could produce.   -> `addMana` `couldProduce`
  P085  <costs>: Add {A}{B}, {C}{D}, or {E}{F}.  (any number of fixed lists) -> `addMana` `combinations`
  P086  When|Whenever ... , <~|it> deals N damage to each <noun phrase>[ that has|doesn't have <keyword list>].
        Whenever you attack with at least <N> <plural noun phrase>[ that have <keyword list>], transform ~.
        <costs>: ~ deals N damage to each opponent|each player.
        <costs>: Choose a|an <noun phrase> at random[ that attacked this turn]. Destroy that <noun>.  (joined, `join`)
                                     -> `mode` each damage (`eachTarget`), trigger `atLeast` + `transform` self,
                                        activated damage on a player group, `mode` random destroy (`randomTarget`)
Restrictions bound to the activated ability before them on their line (`follow`, called by
`patterns._bind_activation_restriction`):
  "Activate only if you control <N> or more <plural noun phrase>|a|an <noun>[ or a|an <noun>]."   -> `activateIf` controls
  "Activate only if you have <N> or more opponents."                                              -> `activateIf` opponents
  "Spend this mana only to cast <noun>[, <noun>,] and|or <noun> spells."                          -> `addMana` `spendOnly`
  "If that mana is spent on a|an <noun phrase> spell, it gains <keyword> until end of turn."      -> `addMana` `rider`
Hybrid mana (`{R/W}`, `{2/W}`) in activation costs: `parse_costs`, gated on `manaPatternHybrid`.

Refused by name (C4): `entry_opponents` / `entry_reveal` / `entry_other` / `entry_copy_source` / `entry_choose` (a node,
scope, condition, field or kind the manifest's `entryReplacements` lacks at this stamp), `token_entry_choice` (a token that
would need a choice as it enters: engine O-47, a token gets none), `chosen_selector`, `mana_could_produce`,
`mana_combinations`, `mana_spend_only`, `mana_rider`, `activate_if`, `each_target`, `random_target`, `attack_count_trigger`.
Lorehold Archivist // Restore Relic keeps its layout refusal (`layout 'prepare'`; batch 5).

Patterns that fit one deck card only are said so in their description (C8 audit, `patterns.PATTERNS`).
"""

from __future__ import annotations

import re

from . import batch2, cost_modifiers, events
from .search import Refused
from .version import dsl_at_least

SINCE = "0.27"
OPPONENTS_ID = "P078_enters_unless_opponents"
REVEAL_ID = "P079_reveal_or_tapped"
OTHER_ID = "P080_others_enter_tapped"
COPY_ID = "P081_enter_as_copy"
CHOOSE_ID = "P082_choose_as_enters"
CHOSEN_ID = "P083_chosen_cost_modifier"
COULD_ID = "P084_mana_could_produce"
COMBOS_ID = "P085_mana_combinations"
EACH_ID = "P086_each_random_transform"
IDS = (OPPONENTS_ID, REVEAL_ID, OTHER_ID, COPY_ID, CHOOSE_ID, CHOSEN_ID, COULD_ID, COMBOS_ID, EACH_ID)

_N = r"(?:\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten)"
_SELF = r"(?:~|[Tt]his [a-z]+|[Tt]his Equipment)"
_COST_PART = (r'(?:(?:\{(?:[0-9]+|[WUBRGCT]|[WUBRG]/[WUBRG]|2/[WUBRG])\})+|Sacrifice [^,:"]+|Pay [1-9][0-9]* life)')
COSTS = rf"({_COST_PART}(?:, {_COST_PART})*)"

# The audit regexes (C8).
OPPONENTS_REGEX = rf"^{_SELF} enters(?: the battlefield)? tapped unless you have (?P<n>{_N}) or more opponents\.$"
REVEAL_REGEX = (rf"^As (?P<self>{_SELF}) enters(?: the battlefield)?, you may reveal (?P<card>an? .+?) card from your hand\."
                rf" If you don't, (?:{_SELF}|it) enters(?: the battlefield)? tapped\.$")
OTHER_REGEX = r"^(?P<np>(?!~ |[Tt]his )[A-Z][A-Za-z' ]+?) enter(?: the battlefield)? tapped\.$"
COPY_REGEX = rf"^(?P<may>You may have )?(?P<self>{_SELF}) enters?(?: the battlefield)? as a copy of (?P<src>[^.]+)\.$"
COPY_SOURCE = re.compile(r"^(?:any|an?) (?P<np>[A-Za-z' ]+?) on the battlefield$")
CHOOSE_REGEX = rf"^As (?P<self>{_SELF}|this token) enters(?: the battlefield)?, choose a (?P<kind>creature type|color)\.$"
CHOSEN_REGEX = r"^(?P<pre>.*?) of the chosen (?P<kind>type|color)(?P<post> (?:[^.]* )?costs? \{[^.]*\.)$"
COULD_REGEX = rf"^{COSTS}: Add one mana of any color that (?P<np>an? [A-Za-z' ]+?) could produce\.$"
COMBOS_REGEX = rf"^{COSTS}: Add (?P<combos>(?:\{{[WUBRGC]\}})+(?:, (?:\{{[WUBRGC]\}})+)*,? or (?:\{{[WUBRGC]\}})+)\.$"
EACH_DAMAGE_REGEX = (rf"^(?P<head>When(?:ever)? [^,]+), (?:~|it) deals (?P<n>{_N}) damage to each (?P<np>[a-z][A-Za-z' ]+?)"
                     r"(?: that (?P<has>has|doesn't have) (?P<kws>[a-z ,/]+)| (?P<with>with|without) (?P<wkws>[a-z ,/]+))?\.$")
ATTACK_REGEX = (rf"^Whenever you attack with at least (?P<n>{_N}) (?P<np>[a-z][A-Za-z' ]+?)"
                rf"(?: that have (?P<kws>[a-z ,/]+)| with (?P<wkws>[a-z ,/]+))?, transform {_SELF}\.$")
ACTIVATED_DAMAGE_REGEX = rf"^{COSTS}: (?P<body>{_SELF} deals (?P<n>\d+) damage to (?:each opponent|each player))\.$"
RANDOM_REGEX = (rf"^{COSTS}: Choose (?:a|an) (?P<np>[a-z][A-Za-z' ]+?) at random(?P<attacked> that attacked this turn)?\."
                r" Destroy that (?P<noun>[a-z]+)\.$")
EACH_REGEX = re.sub(r"\(\?P<\w+>", "(?:", rf"(?:{EACH_DAMAGE_REGEX})|(?:{ATTACK_REGEX})|(?:{ACTIVATED_DAMAGE_REGEX})"
                                          rf"|(?:{RANDOM_REGEX})")   # the audit regex: the four, without group names

ACTIVATE_IF = re.compile(rf"^Activate only if you (?:control (?P<ctl>.+?)|have (?P<opp>{_N}) or more opponents)\.$")
SPEND_ONLY = re.compile(r"^Spend this mana only to cast (?:an? )?(?P<list>[A-Za-z' ,]+?) spells?\.$")
RIDER = re.compile(r"^If that mana is spent on (?:a|an) (?P<np>[A-Za-z' ]+?) spell, it gains (?P<kw>[a-z ]+) until end of"
                   r" turn\.$")

_YOU = {"controller": "you", "of": "player"}
_KEYWORD_WORDS = {"first strike": "first_strike", "double strike": "double_strike", "can't be blocked": "cant_be_blocked"}


def _num(tok: str) -> int | None:
    return batch2._num(tok)


_NEVER = batch2._NEVER   # an absent `...Since` entry: never joined (a far-future stamp would raise across majors)


def _since(dsl: str, since) -> bool:
    return since is not _NEVER and (since is None or dsl_at_least(dsl, str(since)))


def _missing(ref: Refused, sentence: str) -> dict:
    return {"missing": {"construct": ref.construct, "oraclePhrase": sentence.strip(),
                        "proposedNodeShape": {"note": ref.reason}}}


# ------------------------------------------------------------------------------------------------- selectors
def _field_ok(field: str, value, pos: str, man: dict, dsl: str) -> bool:
    """`field` at `pos` at this stamp, and each list value one the manifest lists at this stamp (a `{"chosen": ...}` entry
    is judged by `_chosen_ok`)."""
    if not batch2._field_at(field, pos, man, dsl):
        return False
    spec = man["v06"]["selector"]["fields"][field]
    values = value if isinstance(value, list) else [value]
    later = spec.get("valuesSince", {})
    for v in values:
        if isinstance(v, (dict, bool, int)):
            continue
        if spec.get("values") is not None and v not in spec["values"]:
            return False
        if not _since(dsl, later.get(v)):
            return False
    return True


def _sel_refusal(sel: dict, pos: str, allowed, man: dict, dsl: str, construct: str) -> Refused | None:
    for f in sorted(sel):
        if allowed is not None and f not in allowed:
            return Refused(construct, f"selector field {f!r} is not allowed here in the pinned manifest")
        if not _field_ok(f, sel[f], pos, man, dsl):
            return Refused(construct, f"selector field {f!r} is not a {pos} field at DSL {dsl}")
    return None


def _keywords(text: str, man: dict, dsl: str) -> list[str] | None:
    """"first strike, double strike, vigilance, or haste" / "... and/or haste" -> the keyword names, in the printed
    order; None when any word is not a keyword the manifest's `anyKeywords` lists."""
    words = [w for w in re.split(r",? (?:and/or|or|and) |, ", text.strip()) if w]
    out = []
    values = man["v06"]["selector"]["fields"].get("anyKeywords", {}).get("values", [])
    for w in words:
        k = _KEYWORD_WORDS.get(w, w.replace(" ", "_"))
        if k not in values or k in out:
            return None
        out.append(k)
    return out or None


def _noun_list(text: str, man: dict) -> list[tuple[str, str]] | None:
    """"Dwarf, Equipment, and Saga" / "Mountain or Plains" / "a Mountain or a Plains" -> the nouns as (field, value)."""
    parts = [p for p in re.split(r",? (?:and|or) |, ", text.strip()) if p]
    out = []
    for p in parts:
        p = re.sub(r"^(?:a|an) ", "", p)
        one = batch2._one_noun(p, man)
        if one is None:
            return None
        out.append(one)
    return out if len({v for _f, v in out}) == len(out) else None


def _merged(parts: list[tuple[str, str]]) -> dict | None:
    if len(parts) == 1:
        return {parts[0][0]: [parts[0][1]]}
    fields = {f for f, _v in parts}
    if fields == {"subtypes"}:
        return {"anySubtypes": [v for _f, v in parts]}
    if fields == {"types"}:
        return {"anyTypes": [v for _f, v in parts]}
    return None


# ------------------------------------------------------------------------------------------------- entry replacements
def _entry(instead: dict, man: dict, dsl: str, construct: str, scope: str = "self",
           affected: dict | None = None) -> dict | Refused:
    er = man.get("entryReplacements", {})
    node = instead["node"]
    if node not in er.get("nodes", []) or not _since(dsl, er.get("nodesSince", {}).get(node)) \
            or not _since(dsl, er.get("since")):
        return Refused(construct, f"entry node {node} is not in the pinned manifest at DSL {dsl}")
    if scope not in er.get("scopes", []) or not _since(dsl, er.get("scopesSince", {}).get(scope)):
        return Refused(construct, f"entry scope {scope} is not in the pinned manifest at DSL {dsl}")
    replaces: dict = {"event": er.get("event", "entersBattlefield"), "scope": scope}
    if scope == "other":
        if node not in er.get("otherScopeNodes", []):
            return Refused(construct, f"entry node {node} cannot apply to other permanents in the pinned manifest")
        bad = _sel_refusal(affected, "entryAffected", er.get("affectedFields", []), man, dsl, construct)
        if bad is not None:
            return bad
        replaces["affected"] = affected
    if "indefinite" not in er.get("durations", ["indefinite"]):
        return Refused(construct, "duration indefinite is not in the pinned manifest's entryReplacements")
    return {"kind": "replacement", "replaces": replaces, "instead": instead, "duration": "indefinite"}


def build_opponents(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    n = _num(m.group("n"))
    if n is None:
        return None
    unless = man.get("entryReplacements", {}).get("unless", {})
    since = man.get("entryReplacements", {}).get("unlessConditionsSince", {}).get("opponents")
    if "opponents" not in unless.get("conditions", []) or not _since(dsl, since):
        return Refused("entry_opponents", "the pinned manifest's entryReplacements.unless has no opponents condition")
    built = _entry({"node": "enterTapped"}, man, dsl, "entry_opponents")
    if isinstance(built, Refused):
        return built
    return {**built, "unless": {"condition": "opponents", "atLeast": n}}


def build_reveal(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    parts = _noun_list(m.group("card"), man)
    if parts is None:
        return None
    card = _merged(parts)
    if card is None:
        return None
    oc = man.get("entryReplacements", {}).get("optionalCost", {})
    if not _since(dsl, oc.get("since", _NEVER)) or "reveal" not in oc.get("kinds", []) \
            or "hand" not in oc.get("from", []) or "enterTapped" not in oc.get("nodes", []):
        return Refused("entry_reveal", "the pinned manifest's entryReplacements.optionalCost cannot reveal from the hand")
    if any(f not in oc.get("cardFields", []) for f in card):
        return Refused("entry_reveal", "a revealed card's field is not in the pinned manifest's optionalCost.cardFields")
    bad = _sel_refusal(card, "revealCard", None, man, dsl, "entry_reveal")
    if bad is not None:
        return bad
    built = _entry({"node": "enterTapped"}, man, dsl, "entry_reveal")
    if isinstance(built, Refused):
        return built
    return {**built, "optionalCost": {"kind": "reveal", "from": "hand", "card": card}}


def build_other(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    np = m.group("np")
    if re.match(r"(?:~|[Tt]his|It)\b", np):
        return None
    parsed = cost_modifiers.parse_permanents(np, man, plural=True)
    if not np.split(" ")[0].endswith("s"):
        return None
    if parsed is None:                              # "Creatures and artifacts ...": not one selector
        return Refused("entry_other", f"'{np}' is not one selector the pinned manifest can name")
    return _entry({"node": "enterTapped"}, man, dsl, "entry_other", scope="other", affected=dict(parsed[0]))


def build_copy(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    may = m.group("may") is not None
    if may == m.group(0).split(" as a copy")[0].endswith("enters"):
        return None                                 # "You may have ~ enters" / "~ enter as a copy" are not Oracle wording
    src = COPY_SOURCE.match(m.group("src"))
    parsed = cost_modifiers.parse_permanents(src.group("np"), man, plural=False) if src else None
    if parsed is None:                              # a card in a graveyard, a token, "it": not a permanent selector
        return Refused("entry_copy_source", f"the copy source '{m.group('src')}' is not a selector the manifest's"
                                            " copySourceFields can name")
    sel = dict(parsed[0])
    er = man.get("entryReplacements", {})
    bad = _sel_refusal(sel, "copySource", er.get("copySourceFields", []), man, dsl, "entry_copy_source")
    if bad is not None:
        return bad
    instead: dict = {"node": "enterAsCopy", "of": sel}
    if may:
        instead["optional"] = True
    return _entry(instead, man, dsl, "entry_copy_source")


def build_choose(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    if m.group("self").lower() == "this token":
        return Refused("token_entry_choice", "a token gets no choice as it enters in the engine (O-47)")
    kind = {"creature type": "creatureType", "color": "color"}[m.group("kind")]
    if kind not in man.get("entryReplacements", {}).get("chooseKinds", []):
        return Refused("entry_choose", f"choose {kind} is not in the pinned manifest's entryReplacements.chooseKinds")
    built = _entry({"node": "choose", "choose": kind}, man, dsl, "entry_choose")
    return built


def build_chosen(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    """"Creature spells of the chosen type cost {2} less to cast." -> P053's reading of the sentence without the phrase,
    with the chosen value added to its `affected` selector."""
    kind = {"type": "creatureType", "color": "color"}[m.group("kind")]
    field = {"creatureType": "subtypes", "color": "colors"}[kind]
    rest = m.group("pre") + m.group("post")
    mm = re.match(cost_modifiers.REGEX, rest, re.IGNORECASE)
    if mm is None:
        return None
    built = cost_modifiers.build_cost_modifier(mm, man, dsl)
    if built is None or isinstance(built, Refused):
        return built
    ability = built.get("ability")
    if ability is None or field in ability.get("affected", {}):
        return None
    chosen = man["v06"]["selector"].get("chosen", {})
    if not _since(dsl, chosen.get("since", _NEVER)) or chosen.get("fields", {}).get(field) != kind \
            or "costAffected" not in chosen.get("positions", []):
        return Refused("chosen_selector", f"{field} cannot read a chosen {kind} at costAffected in the pinned manifest")
    affected = {**ability["affected"], field: [{"chosen": kind}]}
    return {"ability": {**ability, "affected": affected}}


# ------------------------------------------------------------------------------------------------- mana
def parse_costs(text: str, man: dict, dsl: str, parse_one) -> list[dict] | None:
    """`patterns.parse_activation_costs` plus hybrid mana (`{R/W}`, `{2/W}`) when the manifest's `manaPatternHybrid` is
    in force at this stamp."""
    hyb = man["v06"].get("manaPatternHybrid") or {}
    costs: list[dict] = []
    for part in text.split(", "):
        if "/" in part:
            if not hyb or not _since(dsl, hyb.get("since")) or not re.fullmatch(hyb["pattern"], part.upper()):
                return None
            cost = {"cost": "mana", "amount": part.upper()}
        else:
            one = parse_one(part)
            if one is None or len(one) != 1:
                return None
            cost = one[0]
        if any(c["cost"] == cost["cost"] for c in costs):
            return None
        costs.append(cost)
    return costs


def _slot_ok(man: dict, slot: str, dsl: str) -> bool:
    spec = man["v06"]["effects"].get("addMana", {}).get("slots", {}).get(slot)
    return spec is not None and _since(dsl, spec.get("since"))


def _mana_base(man: dict, construct: str) -> Refused | None:
    return batch2_mana_refusal(man, construct)


def batch2_mana_refusal(man: dict, construct: str) -> Refused | None:
    act = man["v06"]["abilityKinds"]["activated"]
    if "addMana" not in act.get("effectsImplemented", []) or "you" not in man["v06"]["activatedTargets"].get("addMana", []):
        return Refused(construct, "addMana on you is not an implemented activated effect in the pinned manifest")
    return None


def build_could(m: re.Match, man: dict, dsl: str, parse_one) -> dict | Refused | None:
    costs = parse_costs(m.group(1), man, dsl, parse_one)
    np = re.sub(r"^(?:a|an) ", "", m.group("np"))
    parsed = cost_modifiers.parse_permanents(np, man, plural=False)
    if costs is None or parsed is None:
        return None
    refusal = _mana_base(man, "mana_could_produce")
    if refusal is not None:
        return refusal
    if not _slot_ok(man, "couldProduce", dsl):
        return Refused("mana_could_produce", "the pinned manifest's addMana has no couldProduce at this stamp")
    sel = dict(parsed[0])
    bad = _sel_refusal(sel, "couldProduce", None, man, dsl, "mana_could_produce")
    if bad is not None:
        return bad
    return {"kind": "activated", "costs": costs,
            "effects": [{"node": "addMana", "couldProduce": sel, "target": dict(_YOU)}]}


def build_combos(m: re.Match, man: dict, dsl: str, parse_one) -> dict | Refused | None:
    costs = parse_costs(m.group(1), man, dsl, parse_one)
    if costs is None:
        return None
    combos = [[c.upper() for c in re.findall(r"\{([WUBRGC])\}", part)]
              for part in re.split(r",? or |, ", m.group("combos"))]
    if len(combos) < 2 or len({tuple(c) for c in combos}) != len(combos):
        return None
    refusal = _mana_base(man, "mana_combinations")
    if refusal is not None:
        return refusal
    spec = man["v06"]["effects"]["addMana"]["slots"].get("combinations")
    if not _slot_ok(man, "combinations", dsl) or any(c not in spec.get("values", []) for x in combos for c in x):
        return Refused("mana_combinations", "the pinned manifest's addMana has no combinations for these colours")
    return {"kind": "activated", "costs": costs,
            "effects": [{"node": "addMana", "combinations": combos, "target": dict(_YOU)}]}


# ------------------------------------------------------------------------------------------------- each / random / transform
def _each_sel(np: str, has: str | None, kws: str | None, man: dict, dsl: str, spec_key: str, mode: str,
              construct: str) -> dict | Refused | None:
    parsed = cost_modifiers.parse_permanents(np, man, plural=False)
    if parsed is None:
        return None
    sel = {**parsed[0], "mode": mode}
    if kws is not None:
        words = _keywords(kws, man, dsl)
        if words is None:
            return None
        sel["notKeywords" if has == "doesn't have" else "anyKeywords"] = words
    spec = man["v06"].get(spec_key)
    if not spec or not _since(dsl, spec.get("since")) or spec.get("mode") != mode \
            or sel.get("of") != spec.get("of"):
        return Refused(construct, f"the pinned manifest has no {spec_key} at DSL {dsl}")
    bad = _sel_refusal(sel, "target", spec.get("fields", []), man, dsl, construct)
    return bad if bad is not None else sel


def build_each_damage(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    n = _num(m.group("n"))
    head = batch2.parse_head(m.group("head"), man, dsl)
    if n is None or head is None or isinstance(head, Refused):
        return head if isinstance(head, Refused) else None
    trigger, ctx = head
    if not ctx["self"] and m.group(0).split(", ", 1)[1].startswith("it "):
        return None                                   # "it" names the card only on a self trigger
    has, kws = m.group("has"), m.group("kws")
    if m.group("with") is not None:                   # "each creature without flying" = "... that doesn't have flying"
        has, kws = ("has" if m.group("with") == "with" else "doesn't have"), m.group("wkws")
    sel = _each_sel(m.group("np"), has, kws, man, dsl, "eachTarget", "each", "each_target")
    if sel is None or isinstance(sel, Refused):
        return sel
    if "triggered" not in man["v06"]["eachTarget"].get("nodes", {}).get("damage", []):
        return Refused("each_target", "damage to each [selector] is not in a triggered ability in the pinned manifest")
    ability = {"kind": "triggered", "trigger": trigger, "effects": [{"node": "damage", "amount": n, "target": sel}]}
    bad = batch2._constraint_refusal(ability, man)
    return bad if bad is not None else ability


def build_attack_transform(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    n = _num(m.group("n"))
    parsed = cost_modifiers.parse_permanents(m.group("np"), man, plural=True)
    if n is None or n < 2 or parsed is None or not m.group("np").split(" ")[0].endswith("s"):
        return None
    source = {**parsed[0], "controller": "you"}
    kws = m.group("kws") if m.group("kws") is not None else m.group("wkws")
    if kws is not None:
        words = _keywords(kws, man, dsl)
        if words is None:
            return None
        source["anyKeywords"] = words
    tf = man["v06"]["abilityKinds"]["triggered"]["fields"]["trigger"]["fields"]
    at = tf.get("atLeast")
    if at is None or not _since(dsl, at.get("since")) or n < at.get("min", 1):
        return Refused("attack_count_trigger", "the pinned manifest's trigger has no atLeast at this stamp")
    ws = man["v06"]["watcherSource"]
    if "attacks" not in ws.get("events", []) or any(f not in ws.get("fields", []) and f not in ws.get("fieldsSince", {})
                                                     or not _since(dsl, ws.get("fieldsSince", {}).get(f))
                                                     for f in source):
        return Refused("attack_count_trigger", "a watched attacker's field is not in the pinned manifest at this stamp")
    bad = _sel_refusal(source, "triggerSource", None, man, dsl, "attack_count_trigger")
    if bad is not None:
        return bad
    if "transform" not in man["v06"]["triggerShapes"] or "self" not in man["v06"]["triggerShapes"]["transform"] \
            or not _since(dsl, man["v06"].get("triggerShapesSince", {}).get("transform.self")) \
            or not _since(dsl, man["v06"]["effects"].get("transform", {}).get("since", _NEVER)):
        return Refused("attack_count_trigger", "transform on the card itself is not in the pinned manifest at this stamp")
    ability = {"kind": "triggered", "trigger": {"on": "attacks", "source": source, "atLeast": n},
               "effects": [{"node": "transform", "target": {"self": True}}]}
    bad = batch2._constraint_refusal(ability, man)
    return bad if bad is not None else ability


def build_activated_damage(m: re.Match, man: dict, dsl: str, parse_one) -> dict | Refused | None:
    costs = parse_costs(m.group(1), man, dsl, parse_one)
    eff = events._effect(re.sub(rf"^{_SELF}", "~", m.group("body")), man, dsl, computed=False, self_trigger=True)
    if costs is None or not isinstance(eff, dict) or eff.get("node") != "damage":
        return None
    act = man["v06"]["abilityKinds"]["activated"]
    if "damage" not in act.get("effectsImplemented", []) \
            or eff["target"] not in man["v06"]["activatedTargets"].get("damage", []):
        return Refused("each_target", "damage to that player group is not an activated target in the pinned manifest")
    return {"kind": "activated", "costs": costs, "effects": [eff]}


def build_random(m: re.Match, man: dict, dsl: str, parse_one) -> dict | Refused | None:
    costs = parse_costs(m.group(1), man, dsl, parse_one)
    if costs is None or m.group("noun") != m.group("np").split(" ")[-1]:
        return None
    sel = _each_sel(m.group("np"), None, None, man, dsl, "randomTarget", "random", "random_target")
    if sel is None or isinstance(sel, Refused):
        return sel
    if m.group("attacked"):
        sel["attackedThisTurn"] = True
        bad = _sel_refusal(sel, "target", man["v06"]["randomTarget"].get("fields", []), man, dsl, "random_target")
        if bad is not None:
            return bad
    if "activated" not in man["v06"]["randomTarget"].get("nodes", {}).get("destroy", []) \
            or "destroy" not in man["v06"]["abilityKinds"]["activated"].get("effectsImplemented", []) \
            or not _since(dsl, man["v06"]["abilityKinds"]["activated"].get("effectsSince", {}).get("destroy")):
        return Refused("random_target", "a random destroy is not an activated effect in the pinned manifest")
    return {"kind": "activated", "costs": costs, "effects": [{"node": "destroy", "target": sel}]}


# ------------------------------------------------------------------------------------------------- joins
_REVEAL_FIRST = re.compile(rf"^As {_SELF} enters(?: the battlefield)?, you may reveal .+ card from your hand\.$")
_REVEAL_SECOND = re.compile(rf"^If you don't, (?:{_SELF}|it) enters(?: the battlefield)? tapped\.$")
_RANDOM_FIRST = re.compile(rf"^{COSTS}: Choose (?:a|an) [a-z][A-Za-z' ]+? at random(?: that attacked this turn)?\.$")
_RANDOM_SECOND = re.compile(r"^Destroy that [a-z]+\.$")


def join(marked: list[tuple[str, bool]], dsl: str) -> list[tuple[str, bool]]:
    """The two-sentence wordings read as one (P079, P086's random destroy): "As ~ enters, you may reveal ... ." + "If you
    don't, ~ enters tapped.", and "<costs>: Choose a creature at random ... ." + "Destroy that creature." (the second
    bound to the first on its line). Only at DSL 0.27 or later."""
    if not dsl_at_least(dsl, SINCE):
        return marked
    out: list[tuple[str, bool]] = []
    i = 0
    while i < len(marked):
        s, b = marked[i]
        if i + 1 < len(marked) and not b:
            nxt, nb = marked[i + 1]
            if (_REVEAL_FIRST.match(s.strip()) and _REVEAL_SECOND.match(nxt.strip()) and not nb) \
                    or (_RANDOM_FIRST.match(s.strip()) and _RANDOM_SECOND.match(nxt.strip()) and nb):
                out.append((s.strip() + " " + nxt.strip(), b))
                i += 2
                continue
        out.append((s, b))
        i += 1
    return out


# ------------------------------------------------------------------------------------------------- follow
def _activate_if(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    kinds = man["v06"]["conditions"]["kinds"]
    if m.group("opp"):
        n = _num(m.group("opp"))
        spec = kinds.get("opponents", {})
        if n is None:
            return None
        if "activateIf" not in spec.get("positions", []) or not (spec.get("supported") or _since(
                dsl, spec.get("supportedSince", {}).get("activateIf", _NEVER))):
            return Refused("activate_if", "the opponents condition is not supported in activateIf in the pinned manifest")
        return {"condition": "opponents", "atLeast": n}
    ctl = m.group("ctl")
    spec = kinds.get("controls", {})
    count = re.fullmatch(rf"(?P<n>{_N}) or more (?P<np>[A-Za-z' ]+)", ctl)
    cond: dict
    if count:
        n = _num(count.group("n"))
        parsed = cost_modifiers.parse_permanents(count.group("np"), man, plural=True)
        if n is None or parsed is None:
            return None
        if not _since(dsl, spec.get("atLeastSince", {}).get("activateIf", _NEVER)):
            return Refused("activate_if", "controls atLeast is not in activateIf in the pinned manifest at this stamp")
        cond = {"condition": "controls", "selector": dict(parsed[0]), "atLeast": n}
    else:
        if not re.match(r"(?:a|an) ", ctl):
            return None
        parts = _noun_list(ctl, man)
        if parts is not None and len(parts) > 1:
            merged = _merged(parts)
            if merged is None:
                return None
            sel = {"of": "permanent", **merged}
        else:
            parsed = cost_modifiers.parse_permanents(re.sub(r"^(?:a|an) ", "", ctl), man, plural=False)
            if parsed is None:
                return None
            sel = dict(parsed[0])
        if not _since(dsl, spec.get("anySelectorSince", {}).get("activateIf", _NEVER)):
            return Refused("activate_if", "a controls selector is not in activateIf in the pinned manifest at this stamp")
        cond = {"condition": "controls", "selector": sel}
    if "activateIf" not in spec.get("positions", []):
        return Refused("activate_if", "controls is not an activateIf condition in the pinned manifest")
    bad = _sel_refusal(cond["selector"], "conditionObject", None, man, dsl, "activate_if")
    return bad if bad is not None else cond


def _spend_sel(text: str, man: dict, dsl: str, construct: str) -> dict | Refused | None:
    parts = _noun_list(text, man)
    if parts is not None:
        merged = _merged(parts)
        if merged is None:
            return None
        sel = {"of": "spell", **merged}
    else:
        flt = cost_modifiers.parse_filter(text + " ", man)
        if flt is None or not flt:
            return None
        sel = {"of": "spell", **flt}
    bad = _sel_refusal(sel, "spellSpent", None, man, dsl, construct)
    return bad if bad is not None else sel


def _mana_effects(host: dict) -> list[dict] | None:
    effects = host.get("effects", [])
    if host.get("kind") != "activated" or not effects or any(e.get("node") != "addMana" for e in effects):
        return None
    return effects


def follow(sentence: str, host: dict, dsl: str) -> dict | Refused | None:
    """A sentence bound to the activated ability `host` on its line -> the fields to merge into that ability (`activateIf`,
    or its `effects` with `spendOnly` / `rider` added to each `addMana`), a `Refused`, or None when unread."""
    if not dsl_at_least(dsl, SINCE):
        return None
    man = events._manifest()
    s = sentence.strip()
    m = ACTIVATE_IF.match(s)
    if m:
        if "activateIf" in host:
            return Refused("activate_if", "the ability already has an activateIf")
        cond = _activate_if(m, man, dsl)
        return cond if cond is None or isinstance(cond, Refused) else {"activateIf": cond}
    m = SPEND_ONLY.match(s)
    if m:
        effects = _mana_effects(host)
        sel = _spend_sel(m.group("list"), man, dsl, "mana_spend_only")
        if effects is None or sel is None or isinstance(sel, Refused):
            return sel
        if not _slot_ok(man, "spendOnly", dsl) or any("spendOnly" in e for e in effects):
            return Refused("mana_spend_only", "the pinned manifest's addMana has no spendOnly at this stamp")
        return {"effects": [{**e, "spendOnly": {"cast": sel}} for e in effects]}
    m = RIDER.match(s)
    if m:
        effects = _mana_effects(host)
        sel = _spend_sel(m.group("np"), man, dsl, "mana_rider")
        if effects is None or sel is None or isinstance(sel, Refused):
            return sel
        spec = man["v06"]["effects"]["addMana"]["slots"].get("rider", {})
        kw = _KEYWORD_WORDS.get(m.group("kw"), m.group("kw").replace(" ", "_"))
        kspec = spec.get("fields", {}).get("grantKeyword", {})
        if not _slot_ok(man, "rider", dsl) or kw not in kspec.get("values", []) \
                or not _since(dsl, kspec.get("valuesSince", {}).get(kw)) \
                or "untilEndOfTurn" not in spec.get("fields", {}).get("duration", {}).get("values", []) \
                or any("rider" in e for e in effects):
            return Refused("mana_rider", "the pinned manifest's addMana rider cannot say that at this stamp")
        return {"effects": [{**e, "rider": {"spentOn": sel, "grantKeyword": kw, "duration": "untilEndOfTurn"}}
                            for e in effects]}
    return None


# ------------------------------------------------------------------------------------------------- dispatch
def read(sentence: str, dsl: str, parse_one) -> tuple[str, dict] | None:
    """A sentence no older pattern read -> (pattern id, fragment), or None. Only at DSL 0.27 or later. `parse_one` is
    `patterns.parse_activation_costs`."""
    if not dsl_at_least(dsl, SINCE):
        return None
    man = events._manifest()
    s = sentence.strip()
    plain = ((OPPONENTS_ID, OPPONENTS_REGEX, build_opponents), (REVEAL_ID, REVEAL_REGEX, build_reveal),
             (COPY_ID, COPY_REGEX, build_copy), (CHOOSE_ID, CHOOSE_REGEX, build_choose),
             (OTHER_ID, OTHER_REGEX, build_other),
             (EACH_ID, EACH_DAMAGE_REGEX, build_each_damage), (EACH_ID, ATTACK_REGEX, build_attack_transform))
    for pid, regex, build in plain:
        m = re.match(regex, s)
        if m is None:
            continue
        built = build(m, man, dsl)
        if built is None:
            continue
        return pid, (_missing(built, s) if isinstance(built, Refused) else {"ability": built})
    m = re.match(CHOSEN_REGEX, s)
    if m:
        built = build_chosen(m, man, dsl)
        if built is not None:
            return CHOSEN_ID, (_missing(built, s) if isinstance(built, Refused) else built)
    costed = ((COULD_ID, COULD_REGEX, build_could), (COMBOS_ID, COMBOS_REGEX, build_combos),
              (EACH_ID, ACTIVATED_DAMAGE_REGEX, build_activated_damage), (EACH_ID, RANDOM_REGEX, build_random))
    for pid, regex, build in costed:
        m = re.match(regex, s)
        if m is None:
            continue
        built = build(m, man, dsl, parse_one)
        if built is None:
            continue
        return pid, (_missing(built, s) if isinstance(built, Refused) else {"ability": built})
    return None
