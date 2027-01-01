"""Card batch 6: spell effect lists, zone returns, destroy, scry, discard, results of dice (ruling COMPILER-2026-12-19-batch6;
engine 0.3.51, DSL v0.35; COMPILER_README "Engine 0.3.47" to "Engine 0.3.51").

Everything here is read only at DSL 0.35 or later, so every older output is unchanged (I13). The words a clause may name are
the manifest's: `selector.shorthands.target` (a chosen target is the shorthand word whose expansion equals the selector the
noun phrase reads as), `spellGroups`, `effectLists`, `zoneReturns`, `spellAdditionalCosts`, `diceResults`, `effectIf`; the
oracle (C3) judges the finished card, so a clause the manifest cannot say leaves the card compiler-unsupported by name and
never partly emitted (C4). Each reader is one clause grammar over those tables (C8); a wording that fits one card today is
said so.

Three readers, tried only after every older reader leaves a sentence unread:
  P102  a spell: [As an additional cost to cast this spell, discard N cards.] then one to three effect sentences
        (clauses joined by " and ", ", then "), read as one body by `join` -> {spell: {targets, additionalCosts, effects}}
  P103  an activated ability whose costs the compiler reads, with an effect body of those clauses (and the sentences bound to
        it): Destroy target artifact, then a pump by the destroyed artifact's mana value; Return target <card> card from
        your graveyard to your hand; Return this card from your graveyard to your hand (`zone` graveyard)
  P104  a triggered ability with two or more clauses (an "If you do," discard, a roll and what depends on it), read by the
        trigger reader of `batch2` with the clause grammar below; one-clause triggers are read by `batch2` alone, which
        calls `trigger_effect` for the clauses this batch adds (destroy, zone returns, scry, discard)

Clause grammar (`parse_clause`; the clause text without its end period):
  draw N cards | [you may] draw N cards | discard N cards | scry N | create N Treasure tokens | create N P/T <tokens> |
  its controller creates P/T <token> | destroy target <noun> | exile [any number of] target <noun>, then return that card ... |
  return those cards to the battlefield under their owner's control at the beginning of the next end step |
  untap all <plural noun> you control | <plural noun> you control get +N/+M until end of turn | gain <keywords> ... |
  target <noun> gains <keywords> until end of turn | that creature gains <keyword> | if it's <noun>, it gets +N/+M ... |
  ~ deals N damage to target <noun> | return target <card noun> card from your graveyard to your hand|the battlefield |
  return a <noun> you control to its owner's hand | exile target <noun> until this <thing> leaves the battlefield |
  roll a <N>-sided die | that creature gets +X/+0 until end of turn, where X is the result | then if it has the greatest power
  ... among creatures on the battlefield, <effect>
"""

from __future__ import annotations

import json
import re

from . import batch2, batch3, cost_modifiers, events, tokens
from .pattern_words import NUMBER
from .search import Refused
from .version import dsl_at_least

SINCE = "0.35"
SPELL_ID = "P102_spell_effect_clauses"
ACTIVATED_ID = "P103_activated_effect_clauses"
TRIGGER_ID = "P104_trigger_effect_clauses"
IDS = (SPELL_ID, ACTIVATED_ID, TRIGGER_ID)

_N = NUMBER
_NUMBER = tokens.COUNT_WORDS
YOU = {"controller": "you", "of": "player"}
CONTROLLER = {"of": "player", "ref": "targetController"}
SELF_SEL = {"self": True}
MOVED = {"of": "card", "ref": "movedByPreviousEffect"}

_ADDITIONAL = re.compile(rf"As an additional cost to cast this spell, discard (?P<n>{_N}) cards?\.?")
_SPLIT = re.compile(r"(?:, then |, and | and )(?=(?:create|draw|discard|scry|destroy|exile|untap|return|you may)\b)", re.I)
_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z~])")

# A spell-body regex the pattern table carries (`patterns.PATTERNS`): any imperative sentence this batch starts with.
SPELL_REGEX = (r"^(?:As an additional cost to cast this spell|Draw|Create|Scry|Destroy|Exile|Untap|Return|Its controller|"
               r"Target|Permanents|Creatures|[A-Z][a-z]+ creatures|That creature|If it)\b.*$")
ACTIVATED_REGEX = r"^[^:]{1,80}: (?:Destroy|Return|Draw|Scry|Discard)\b.*$"
TRIGGER_REGEX = r"^(?:When|Whenever|At the beginning) .*$"


def _v(man: dict) -> dict:
    return man["v06"]


def _num(tok: str) -> int | None:
    tok = tok.lower()
    if tok.isdigit():
        return int(tok)
    return _NUMBER.get(tok)


def _missing(ref: Refused, sentence: str) -> dict:
    return batch3._missing(ref, sentence)


def _shorthands(man: dict) -> dict[str, dict]:
    return {w: json.loads(j) for w, j in _v(man)["selector"]["shorthands"]["target"].items()}


def target_word(sel: dict, man: dict) -> str | None:
    """The shorthand word whose expansion is exactly this chosen-target selector, or None (C3: a word the manifest lacks)."""
    return next((w for w, s in _shorthands(man).items() if s == sel), None)


def _ref_word(word: str, man: dict) -> dict:
    return _shorthands(man)[word]


def _np_selector(np: str, man: dict, *, plural: bool = False) -> dict | None:
    if plural:
        parsed = cost_modifiers.parse_permanents(np, man, plural=True) \
            or cost_modifiers.parse_permanents(np[:1].lower() + np[1:], man, plural=True)
        return None if parsed is None else dict(parsed[0])
    sel = batch2.parse_np(np, man)
    if sel is None:        # "artifact creature", "Dragon creature": adjectives and a noun (`cost_modifiers.parse_permanents`)
        parsed = cost_modifiers.parse_permanents(np, man, plural=False)
        sel = None if parsed is None else parsed[0]
    return None if sel is None else dict(sel)


class State:
    """What the clauses before this one made: the spell's chosen target (the word and its selector), whether the last effect
    moved something ("that card"), and a pending "If you do"."""

    def __init__(self, kind: str):
        self.kind = kind
        self.word: str | None = None
        self.sel: dict | None = None
        self.moved = False
        self.after_roll = False
        self.rolled = False


def _chosen(np: str, man: dict, st: State, *, plural: bool = False) -> dict | Refused | None:
    """"target <np>" / "<np>" after "target" -> the chosen-target selector (the word's expansion), recording it as the
    body's target. Only a word the manifest has (C3)."""
    sel = _np_selector(np, man, plural=plural)
    if sel is None:
        return None
    sel = {**sel, "mode": "target"}
    word = target_word(sel, man)
    if word is None:
        return Refused("spell_target_word", f"the pinned manifest has no target word for \"target {np}\"")
    if st.word is not None and st.word != word:
        return Refused("spell_target_word", "a body with two different chosen targets is not read")
    st.word, st.sel = word, dict(sel)
    return dict(sel)


def _group(np: str, man: dict) -> dict | None:
    sel = _np_selector(np, man, plural=True)
    return None if sel is None else {**sel, "mode": "each"}


def _keywords(text: str) -> list[str] | None:
    from .patterns import grantable_keyword_tokens
    return grantable_keyword_tokens(text)


def _token(body: str, man: dict, dsl: str, st: State, target: dict) -> list[dict] | Refused | None:
    built = tokens.build_token(body, "spell", man, dsl)
    if built is None or isinstance(built, Refused):
        return built
    effect = dict(built[0])
    effect["target"] = target
    return [effect]


def parse_clause(c: str, st: State, man: dict, dsl: str) -> list[dict] | Refused | None:
    """One clause (no end period) -> its effects, a `Refused`, or None when any word is unread."""
    c = c.strip().rstrip(".").strip()
    if not c:
        return None
    iyd = False
    m = re.match(r"if you do, (?P<rest>.+)", c, re.I)
    if m:
        iyd, c = True, m.group("rest")
    low = c[0].lower() + c[1:]
    out = _clause(c, low, st, man, dsl)
    if out is None or isinstance(out, Refused):
        return out
    if iyd:
        out = [dict(e, ifYouDid=True) for e in out]
    return out


def _clause(c: str, low: str, st: State, man: dict, dsl: str) -> list[dict] | Refused | None:
    m = re.fullmatch(rf"(?P<may>you may )?draw (?P<n>{_N}) cards?", low)
    if m:
        n = _num(m.group("n"))
        if n is None or (n == 1) == low.endswith("cards"):
            return None
        eff = {"node": "draw", "target": dict(YOU), "count": n}
        return [dict(eff, optional=True) if m.group("may") else eff]
    m = re.fullmatch(rf"discard (?P<n>{_N}) cards?", low)
    if m:
        n = _num(m.group("n"))
        if n is None or (n == 1) == low.endswith("cards"):
            return None
        return [{"node": "discard", "target": dict(YOU), "count": n}]
    m = re.fullmatch(r"scry (?P<n>\d+)", low)
    if m:
        return [{"node": "scry", "target": dict(YOU), "count": int(m.group("n"))}]
    m = re.fullmatch(rf"create (?P<n>{_N}) (?P<name>[A-Z][a-z]+) tokens?", c)
    if m:
        n = _num(m.group("n"))
        spec = _v(man)["effects"]["createToken"]["slots"].get("predefined", {})
        if n is None or (n == 1) == c.endswith("tokens"):
            return None
        if m.group("name") not in spec.get("values", []):
            return Refused("token_effect", f"{m.group('name')} is not a predefined token of the pinned manifest")
        eff = {"node": "createToken", "predefined": m.group("name"), "target": dict(YOU)}
        if n != 1:
            eff["count"] = n
        return [eff]
    if low.startswith("create "):
        return _token(low, man, dsl, st, dict(YOU))
    m = re.fullmatch(r"its controller creates (?P<rest>.+)", low)
    if m:
        if st.sel is None:
            return None
        return _token("create " + m.group("rest"), man, dsl, st, dict(CONTROLLER))
    m = re.fullmatch(r"destroy target (?P<np>.+)", low)
    if m:
        sel = _chosen(m.group("np"), man, st)
        if sel is None or isinstance(sel, Refused):
            return sel
        return [{"node": "destroy", "target": sel}]
    m = re.fullmatch(r"exile (?P<any>any number of )?target (?P<np>.+?)(?:, then return that card to the battlefield under "
                     r"(?P<under>your|its owner's) control)?", low)
    if m:
        sel = _chosen(m.group("np"), man, st, plural=bool(m.group("any")))
        if sel is None or isinstance(sel, Refused):
            return sel
        first = {"node": "moveZone", "destination": "exile",
                 "target": {**sel, "quantity": {"kind": "upTo"}} if m.group("any") else sel}
        st.moved = True
        if m.group("under"):
            return [first, {"node": "moveZone", "destination": "battlefield", "under": "you" if m.group("under") == "your"
                            else "owner", "target": dict(MOVED)}]
        return [first]
    m = re.fullmatch(r"return that card to the battlefield under your control", low)
    if m and st.moved:
        return [{"node": "moveZone", "destination": "battlefield", "under": "you", "target": dict(MOVED)}]
    m = re.fullmatch(r"return those cards to the battlefield under their owner's control at the beginning of the next end"
                     r" step", low)
    if m and st.moved:
        return [{"node": "moveZone", "destination": "battlefield", "under": "owner", "delayUntil": "endStep",
                 "target": dict(MOVED)}]
    m = re.fullmatch(r"untap all (?P<np>.+)", low)
    if m:
        sel = _group(m.group("np"), man)
        return None if sel is None else [{"node": "untap", "target": sel}]
    m = re.fullmatch(r"(?P<np>.+?) get \+(?P<p>\d+)/\+(?P<t>\d+) until end of turn", c)
    if m and not m.group("np").lower().startswith(("that ", "target ", "it ", "~")):
        sel = _group(m.group("np"), man)
        if sel is not None:
            return [{"node": "pump", "power": int(m.group("p")), "toughness": int(m.group("t")),
                     "duration": "untilEndOfTurn", "target": sel}]
    m = re.fullmatch(r"(?P<np>.+?) gain (?P<kw>[a-z ,']+) until end of turn", c)
    if m and not m.group("np").lower().startswith(("that ", "target ", "it ")):
        sel, kws = _group(m.group("np"), man), _keywords(m.group("kw"))
        if sel is not None and kws is not None and len(set(kws)) == len(kws):
            return [_grant(kws, sel)]
    m = re.fullmatch(r"(?:~|this [a-z]+) (?P<verb>gains|gets) (?P<rest>.+?) until end of turn", low)
    if m and st.kind in ("activated", "triggered"):      # card batch 7: the host itself (an activated or a triggered ability)
        return _grant_or_pump(m.group("verb"), m.group("rest"), dict(SELF_SEL))
    m = re.fullmatch(r"target (?P<np>.+?) (?P<verb>gains|gets) (?P<rest>.+?) until end of turn", low)
    if m:
        sel = _chosen(m.group("np"), man, st)
        if sel is None or isinstance(sel, Refused):
            return sel
        return _grant_or_pump(m.group("verb"), m.group("rest"), sel)
    m = re.fullmatch(r"(?:that creature|it) (?P<verb>gains|gets) (?P<rest>.+?) until end of turn", low)
    if m and st.sel is not None:
        return _grant_or_pump(m.group("verb"), m.group("rest"), dict(st.sel))
    m = re.fullmatch(r"if it's (?:an? )?(?P<np>.+?), it gets (?P<rest>.+?) until end of turn", low)
    if m and st.sel is not None:
        cond = _np_selector(m.group("np"), man)
        eff = _grant_or_pump("gets", m.group("rest"), dict(st.sel))
        if cond is None or not isinstance(eff, list) or cond.get("controller") or cond.get("mode"):
            return None
        return [dict(eff[0], **{"if": {"condition": "is", "of": "target", "selector": cond}})]
    m = re.fullmatch(r"(?:~|this [a-z]+) deals (?P<n>\d+) damage to any target(?: and (?P<k>\d+) damage to you)?", low)
    if m and st.kind == "activated":           # card batch 7: a pinger ("{T}: This creature deals 1 damage to any target.")
        st.word, st.sel = "targetAny", dict(_ref_word("targetAny", man))
        out = [{"node": "damage", "amount": int(m.group("n")), "target": dict(st.sel)}]
        if m.group("k"):
            out.append({"node": "damage", "amount": int(m.group("k")), "target": dict(YOU)})
        return out
    m = re.fullmatch(r"~ deals (?P<n>\d+) damage to target (?P<np>.+)", low.replace("~", "~"))
    if m or re.fullmatch(r"~ deals (\d+) damage to target (.+)", c):
        mm = m or re.fullmatch(r"~ deals (?P<n>\d+) damage to target (?P<np>.+)", c)
        sel = _chosen(mm.group("np"), man, st)
        if sel is None or isinstance(sel, Refused):
            return sel
        return [{"node": "damage", "amount": int(mm.group("n")), "target": sel}]
    return None


def _grant(kws: list[str], sel: dict) -> dict:
    return {"node": "grantKeyword", "duration": "untilEndOfTurn", "target": sel,
            **({"keyword": kws[0]} if len(kws) == 1 else {"keywords": kws})}


_PT = r"(?P<p>[+-]\d+)/(?P<t>[+-]\d+)"


def _pump(p: str, t: str, sel: dict) -> dict:
    """+N/-M style numbers, signed (card batch 7): "-0" is 0."""
    return {"node": "pump", "power": int(p), "toughness": int(t), "duration": "untilEndOfTurn", "target": sel}


def _grant_or_pump(verb: str, rest: str, sel: dict) -> list[dict] | None:
    """`gets <+N/-M>`, `gains <keywords>`, and the two joined by " and " in either order (card batch 7): one effect per
    half, both on the same target (the manifest's effect lists allow one chosen target, `effectLists.maxTargeted`)."""
    if verb == "gains":
        m = re.fullmatch(rf"(?P<kw>.+?) and gets {_PT}", rest)
        if m:
            kws = _keywords(m.group("kw"))
            if kws is None or len(set(kws)) != len(kws):
                return None
            return [_grant(kws, sel), _pump(m.group("p"), m.group("t"), dict(sel))]
        kws = _keywords(rest)
        if kws is None or len(set(kws)) != len(kws):
            return None
        return [_grant(kws, sel)]
    m = re.fullmatch(rf"{_PT}(?: and gains (?P<kw>.+))?", rest)
    if not m:
        return None
    pump = _pump(m.group("p"), m.group("t"), sel)
    if m.group("kw") is None:
        return [pump]
    kws = _keywords(m.group("kw"))
    if kws is None or len(set(kws)) != len(kws):
        return None
    return [pump, _grant(kws, dict(sel))]


def split_clauses(sentence: str) -> list[str]:
    s = sentence.strip().rstrip(".")
    return [p for p in _SPLIT.split(s) if p.strip()]


# ------------------------------------------------------------------------------------------------- spells (P102)
def parse_spell(text: str, man: dict, dsl: str) -> dict | Refused | None:
    """The sentences of a spell -> {"spell": {...}}, a `Refused`, or None when any word is unread."""
    if not dsl_at_least(dsl, SINCE):
        return None
    from . import batch9, batch12
    new = batch12.spell(text, man, dsl)
    if new is None:
        new = batch9.spell(text, man, dsl)
    if new is not None:
        return new
    st = State("spell")
    effects: list[dict] = []
    costs: list[dict] = []
    for sent in _SENT.split(text.strip()):
        m = _ADDITIONAL.fullmatch(sent.strip())
        if m:
            n = _num(m.group("n"))
            if n is None or costs:
                return None
            costs.append({"cost": "discard", "count": n})
            continue
        for clause in split_clauses(sent):
            got = parse_clause(clause, st, man, dsl)
            if got is None or isinstance(got, Refused):
                return got
            effects.extend(got)
    if not effects or not _bound(effects, spell=True):
        return None
    spell: dict = {"targets": st.word or "none", "effects": effects}
    if costs:
        spell["additionalCosts"] = costs
    return {"spell": spell}


def _bound(effects: list[dict], spell: bool = False) -> bool:
    """`if you do` needs an earlier `optional` effect to bind to, and a spell has no `optional` (the manifest says so):
    anything else stays unread (C4)."""
    seen = False
    for e in effects:
        if e.get("ifYouDid") and not seen:
            return False
        if e.get("optional"):
            if spell:
                return False
            seen = True
    return True


def _sentences(text: str) -> list[str]:
    return [s for s in _SENT.split(text.strip()) if s.strip()]


def join(marked: list[tuple[str, bool]], dsl: str) -> list[tuple[str, bool]]:
    """Spell bodies of two or more sentences, activated abilities with their bound sentences and triggers with their
    continuation sentences, each read as one text when the clause grammar reads the whole of it (only DSL 0.35 or later)."""
    if not dsl_at_least(dsl, SINCE):
        return marked
    man = events._manifest()
    out: list[tuple[str, bool]] = []
    i = 0
    while i < len(marked):
        s, bound = marked[i]
        joined = None
        if not bound:
            for k in (4, 3, 2):
                run = marked[i:i + k]
                if len(run) < k:
                    continue
                if k > 1 and any(b for _s, b in run[1:]) and not re.match(ACTIVATED_REGEX, run[0][0]):
                    continue
                if _reads(run, man, dsl):
                    joined = (" ".join(x.strip() for x, _b in run), False)
                    i += k
                    break
        if joined is not None:
            out.append(joined)
            continue
        out.append((s, bound))
        i += 1
    return out


def _reads(run: list[tuple[str, bool]], man: dict, dsl: str) -> bool:
    text = " ".join(x.strip() for x, _b in run)
    first = run[0][0].strip()
    if re.match(TRIGGER_REGEX, first):
        built = batch2.build_trigger(text, man, dsl)
        return isinstance(built, dict) and len(built.get("effects", [])) >= 2
    if re.match(r"^[^:{]*\{[^:]*: ", first) or first.startswith("{"):
        built = build_activated(text, man, dsl)
        return isinstance(built, dict)
    if len(_sentences(text)) < 2 and not _ADDITIONAL.match(first):
        return False
    if not all(_ADDITIONAL.fullmatch(x.strip()) is None or j == 0 for j, (x, _b) in enumerate(run)):
        return False
    built = parse_spell(text, man, dsl)
    return isinstance(built, dict)


def read_joined(sentence: str, dsl: str) -> tuple[str, dict] | None:
    """The joined texts, read before the older readers (they are texts only `join` makes)."""
    if not dsl_at_least(dsl, SINCE):
        return None
    s = sentence.strip()
    man = events._manifest()
    if re.search(r"Sacrifice (?:a|an) [a-z]+(?:,|:)", s) and re.search(r": Return this card from your graveyard to your hand\.$", s):
        built = build_activated(s, man, dsl)          # a cost the older missing-construct detector would catch first
        if isinstance(built, dict):
            return ACTIVATED_ID, {"ability": built}
        return None
    if len(_sentences(s)) < 2:
        return None
    if re.match(TRIGGER_REGEX, s):
        built = batch2.build_trigger(s, man, dsl)
        if isinstance(built, dict) and len(built.get("effects", [])) >= 2:
            return TRIGGER_ID, {"ability": built}
        return None
    if re.match(r"^[^:{]*\{[^:]*: ", s) or s.startswith("{"):
        built = build_activated(s, man, dsl)
        if isinstance(built, dict):
            return ACTIVATED_ID, {"ability": built}
        return (ACTIVATED_ID, _missing(built, s)) if isinstance(built, Refused) else None
    built = parse_spell(s, man, dsl)
    if built is None:
        return None
    return SPELL_ID, (_missing(built, s) if isinstance(built, Refused) else built)


def read(sentence: str, dsl: str, parse_one=None) -> tuple[str, dict] | None:
    """A single sentence no older pattern read -> (pattern id, fragment), or None."""
    if not dsl_at_least(dsl, SINCE):
        return None
    man = events._manifest()
    s = sentence.strip()
    if parse_one is not None and re.match(r"^[^:]{1,80}: ", s):
        built = build_activated(s, man, dsl, parse_one)
        if built is not None:
            return ACTIVATED_ID, (_missing(built, s) if isinstance(built, Refused) else {"ability": built})
        return None
    if re.match(TRIGGER_REGEX, s):
        # card batch 7: a triggered ability of one sentence with two or more clauses ("..., draw a card, then discard a card.")
        built = batch2.build_trigger(s, man, dsl)
        if isinstance(built, dict) and len(built.get("effects", [])) >= 2:
            return TRIGGER_ID, {"ability": built}
        return None
    if re.match(r"^[^:]{1,80}: ", s):
        return None
    built = parse_spell(s, man, dsl)
    if built is None:
        return None
    return SPELL_ID, (_missing(built, s) if isinstance(built, Refused) else built)


# ------------------------------------------------------------------------------------------------- activated (P103)
_SACRIFICE_CHOSEN = re.compile(r"Sacrifice (?:a|an) (?P<np>[a-z]+)")


def _parse_costs(text: str, man: dict, dsl: str, parse_one) -> list[dict] | None:
    parts = text.split(", ")
    costs: list[dict] = []
    for part in parts:
        m = _SACRIFICE_CHOSEN.fullmatch(part)
        if m:
            sel = _np_selector(m.group("np"), man)
            if sel is None or sel.get("controller") or sel.keys() - {"of", "types", "subtypes"}:
                return None
            costs.append({"cost": "sacrifice", "selector": {**sel, "controller": "you"}})
            continue
        got = batch3.parse_costs(part, man, dsl, parse_one)
        if got is None:
            return None
        costs.extend(got)
    kinds = [c["cost"] for c in costs]
    return costs if len(kinds) == len(set(kinds)) else None


def build_activated(text: str, man: dict, dsl: str, parse_one=None) -> dict | Refused | None:
    """"<costs>: <clauses>" -> an activated ability, a `Refused`, or None. The costs are read by `parse_activation_costs` and a
    "Sacrifice a <noun>" of another permanent; the body by the clause grammar."""
    if parse_one is None:
        from .patterns import parse_activation_costs as parse_one
    m = re.match(r"^(?P<costs>[^:]{1,80}): (?P<body>.+)$", text.strip())
    if not m:
        return None
    costs = _parse_costs(m.group("costs"), man, dsl, parse_one)
    if costs is None:
        return None
    body = m.group("body").strip()
    ability: dict = {"kind": "activated", "costs": costs}
    ret = re.fullmatch(r"Return this card from your graveyard to your hand\.?", body)
    if ret:
        return {**ability, "zone": "graveyard",
                "effects": [{"node": "moveZone", "destination": "hand", "target": dict(SELF_SEL)}]}
    from . import batch9, batch10
    new = batch10.activated(body, man, dsl)
    if isinstance(new, Refused):
        return new
    if new is not None:
        return {**ability, "effects": new}
    new = batch9.activated(body, man, dsl)
    if isinstance(new, Refused):
        return new
    if new is not None:
        return {**ability, "effects": new}
    st = State("activated")
    effects: list[dict] = []
    for sent in _sentences(body):
        for clause in split_clauses(sent):
            got = _activated_clause(clause, st, man, dsl)
            if got is None or isinstance(got, Refused):
                return got
            effects.extend(got)
    return {**ability, "effects": effects} if effects and _bound(effects) else None


def _permanent_types(man: dict) -> list[str]:
    """The permanent types the manifest's selectors take (110.4a), not the old top-level `cardTypes`."""
    field = man.get("v06", {}).get("selector", {}).get("fields", {}).get("types", {})
    since = field.get("valuesSince", {})
    return [t for t in field.get("values", [])
            if t not in ("Instant", "Sorcery") and dsl_at_least(man["dsl"], since.get(t, man["dsl"]))]


def graveyard_card(np: str, man: dict) -> dict | None:
    """"<type> card[ or <type> card]" (from your graveyard) -> the chosen card selector of `zoneReturns.graveyardCard`."""
    members: list[dict] = []
    for part in re.split(r" or ", np):
        m = re.fullmatch(r"(?P<noun>.+?) card", part)
        if not m:
            return None
        if m.group("noun").lower() == "permanent":      # 110.4a: a permanent card is one of these types, never a spell
            members.append({"anyOf": [{"types": [t]} for t in _permanent_types(man)]})
            continue
        if "permanent" in m.group("noun").lower():
            return None
        sel = _np_selector(m.group("noun"), man)
        if sel is None or sel.get("controller") or sel.keys() - {"of", "types", "subtypes"}:
            return None
        members.append({k: v for k, v in sel.items() if k != "of"})
    base = {"of": "card", "mode": "target", "controller": "you", "zone": "graveyard"}
    if any("anyOf" in m for m in members) and len(members) != 1:
        return None
    if len(members) == 1:
        return {**base, **members[0]}
    return {**base, "anyOf": members}


_RETURN_GY = re.compile(r"return target (?P<np>.+? card(?: or .+? card)?) from your graveyard to (?P<dest>your hand|the "
                        r"battlefield)", re.I)
_PUMP_MV = re.compile(r"(?:~|this \S+) gets \+X/\+0 until end of turn, where X is that (?P<np>[a-z]+)'s mana value", re.I)


def _activated_clause(c: str, st: State, man: dict, dsl: str) -> list[dict] | Refused | None:
    c = c.strip().rstrip(".")
    m = _RETURN_GY.fullmatch(c)
    if m:
        sel = graveyard_card(m.group("np"), man)
        if sel is None:
            return None
        return [{"node": "moveZone", "destination": "hand" if m.group("dest") == "your hand" else "battlefield",
                 "target": sel}]
    m = _PUMP_MV.fullmatch(c)
    if m and st.sel is not None:
        return [{"node": "pump", "power": {"kind": "statOf", "stat": "manaValue", "of": "target"}, "toughness": 0,
                 "duration": "untilEndOfTurn", "target": dict(SELF_SEL)}]
    return parse_clause(c, st, man, dsl)


# ------------------------------------------------------------------------------------------------- triggers (P104)
_ENTERS_LAND = re.compile(r"return (?:a|an) (?P<np>[a-z]+) you control to its owner's hand")
_EXILE_UNTIL = re.compile(r"exile target (?P<np>.+?) until (?:~|this [a-z]+) leaves the battlefield")
_ROLL_SIDES = re.compile(r"roll a (?P<w>four|six|eight|ten|twelve|twenty)-sided die")
_SIDES = {"four": 4, "six": 6, "eight": 8, "ten": 10, "twelve": 12, "twenty": 20}
_RESULT_PUMP = re.compile(r"(?:that creature|it) gets \+X/\+0 until end of turn, where X is the result")
_GREATEST = re.compile(r"then if it has the greatest power or is tied for greatest power among creatures on the battlefield, "
                       r"(?P<eff>.+)")


def trigger_effect(body: str, ctx: dict, man: dict, dsl: str) -> list[dict] | Refused | None:
    """The clauses this batch adds to `batch2.parse_effect` -> a list of effects (usually one), a `Refused`, or None. Called
    only at DSL 0.35 or later."""
    if not dsl_at_least(dsl, SINCE):
        return None
    b = body.strip().rstrip(".")
    low = b[0].lower() + b[1:] if b else b
    from . import batch8
    new = batch8.trigger_effect(low, ctx, man, dsl)
    if new is not None:
        return new
    st = State("triggered")
    obj = ctx.get("it") == "triggerObject" or ctx.get("self") is False   # a host trigger's "that creature" is the triggering one
    st.sel = {"of": "permanent", "ref": "triggerObject"} if obj else None
    m = re.fullmatch(r"(?P<may>you may )?destroy target (?P<np>.+)", low)
    if m:
        sel = _chosen_word(m.group("np"), "destroy", ctx, man, dsl)
        if sel is None or isinstance(sel, Refused):
            return sel
        eff = {"node": "destroy", "target": sel}
        return [dict(eff, optional=True) if m.group("may") else eff]
    m = _EXILE_UNTIL.fullmatch(low)
    if m:
        sel = _np_selector(m.group("np"), man)
        if sel is None:
            return None
        return [{"node": "moveZone", "destination": "exile", "until": "sourceLeaves",
                 "target": {**sel, "mode": "target"}}]
    m = _ENTERS_LAND.fullmatch(low)
    if m:
        sel = _np_selector(m.group("np"), man)
        if sel is None:
            return None
        return [{"node": "moveZone", "destination": "hand", "target": {**sel, "mode": "chosen", "controller": "you"}}]
    m = _RETURN_GY.fullmatch(low)
    if m:
        sel = graveyard_card(m.group("np"), man)
        if sel is None:
            return None
        return [{"node": "moveZone", "destination": "hand" if m.group("dest") == "your hand" else "battlefield",
                 "target": sel}]
    m = _ROLL_SIDES.fullmatch(low)
    if m:
        ctx["rolled"] = True
        return [{"node": "rollDice", "sides": _SIDES[m.group("w")], "target": dict(YOU)}]
    if _RESULT_PUMP.fullmatch(low) and ctx.get("rolled") and obj:
        return [{"node": "pump", "power": {"kind": "diceResult"}, "toughness": 0, "duration": "untilEndOfTurn",
                 "target": {"of": "permanent", "ref": "triggerObject"}}]
    m = _GREATEST.fullmatch(low)
    if m and obj:
        inner = trigger_effect(m.group("eff"), ctx, man, dsl)
        if inner is None or isinstance(inner, Refused) or len(inner) != 1 or inner[0].get("node") != "draw":
            return None
        cond = {"condition": "compare", "op": "atLeast",
                "left": {"kind": "statOf", "stat": "power", "of": "triggerObject"},
                "right": {"kind": "greatest", "stat": "power", "of": {"of": "permanent", "types": ["Creature"]}}}
        return [dict(inner[0], **{"if": cond})]
    got = parse_clause(b, st, man, dsl)
    if isinstance(got, list) and all(e.get("node") in ("draw", "discard", "scry", "pump", "grantKeyword") for e in got):
        return got
    return None


def trigger_effects(body: str, ctx: dict, man: dict, dsl: str) -> list[dict] | Refused | None:
    """A triggered ability's body as one or more clauses (sentences, then " and "/", then " parts) -> its effects, a `Refused`,
    or None when any clause is unread."""
    if not dsl_at_least(dsl, SINCE):
        return None
    ctx = dict(ctx)
    from . import batch8, batch9
    from . import batch11, batch12
    from . import batch13
    new13 = batch13.trigger_effect(body, ctx, man, dsl)
    if new13 is not None:
        return new13
    looked = batch12.trigger_effect(body, ctx, man, dsl)
    if looked is not None:
        return looked
    new = batch11.trigger_effect(body, ctx, man, dsl)
    if new is None:
        new = batch9.trigger_effect(body, ctx, man, dsl)
    if new is not None:
        return new
    whole = batch8.trigger_effect(body, ctx, man, dsl)      # card batch 8: a body read across its sentences
    if whole is not None:
        return whole
    effects: list[dict] = []
    for sent in _sentences(body):
        for clause in split_clauses(sent):
            got = trigger_effect(clause, ctx, man, dsl)
            if got is None or isinstance(got, Refused):
                return got
            effects.extend(got)
    return effects if effects and _bound(effects) else None


def _chosen_word(np: str, node: str, ctx: dict, man: dict, dsl: str) -> dict | Refused | None:
    sel = _np_selector(np, man)
    if sel is None:
        return None
    sel = {**sel, "mode": "target"}
    word = target_word(sel, man)
    if word is None:
        return Refused("trigger_target", f"the pinned manifest has no target word for \"target {np}\"")
    return batch2._word_target(word, node, man, dsl)


def trigger_source_anyof(subj: str, man: dict, dsl: str) -> dict | None:
    """"this creature or a commander you control" -> `zoneReturns.triggerSourceAnyOf.members` as the source."""
    if not dsl_at_least(dsl, SINCE):
        return None
    if not re.fullmatch(r"(?:this creature|~) or a commander you control", subj):
        return None
    zr = _v(man).get("zoneReturns", {})
    members = zr.get("triggerSourceAnyOf", {}).get("members")
    return {"anyOf": json.loads(json.dumps(members))} if members else None
