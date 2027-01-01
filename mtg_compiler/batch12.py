"""C8e (engine 0.3.56, DSL 0.39): look at the top cards, and the "chosen type" guard.

P130  look at the top N cards of your library. You may reveal a <filter> card from among them and put it into your hand.
      Put the rest on the bottom of your library in a random order.            -> `lookTop` rest `bottomRandom`
      The filter is card types or subtypes, listed too ("an Elf, Swamp, or Forest card"), or "permanent" (110.4a).
P131  look at the top card of your library. If it's a [creature] card of the chosen type, you may reveal it and put it
      into your hand[. If you don't put the card into your hand, you may put it into your graveyard].
                                                                              -> `lookTop` rest `top`|`topOrGraveyard`
P132  <~|this creature> has <keyword> as long as you control another <Subtype>.  -> `grantKeyword` on self, `asLongAs`
P133  you may pay <mana>. If you do, <one effect>.                             -> `pay` + that effect `ifYouDid`
      you may pay <mana>. When you do, attach ~ to it.                          -> `pay` + `reflexive` `paid`
P134  choose a creature type. Create a <token> for each creature you control of that type.   -> `choose` + counted token
P135  Choose a color. <group> gain protection from the chosen color until end of turn.
      [Put a +1/+1 counter on target creature you control. ]<It|target creature> gains protection from the color of
      your choice until end of turn.                                            -> spell list with `choose`
P136  <costs>: Draw N cards, then put M cards from your hand on top of your library in any order.  -> draw + `moveZone`
      "When ~ enters and at the beginning of your upkeep, <body>" is two triggered abilities with that body.
"""

from __future__ import annotations

import re

from .search import Refused, parse_filter
from .version import dsl_at_least

SINCE = "0.39"
TRIGGER_ID = "P130_look_top_trigger"
WHILE_ID = "P132_keyword_while_another"
_WHILE_ANOTHER = re.compile(r"(?:this creature|~) has (?P<kw>[a-z ]+) as long as you control another (?P<sub>[A-Z][a-z]+)\.", re.I)
SPELL_ID = "P135_protection_spell"
_NUM = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}

_LOOK_MANY = re.compile(
    r"look at the top (?P<n>two|three|four|five|six|seven) cards of your library\. "
    r"you may reveal (?P<take>an?|up to [a-z]+) (?P<what>[a-z ,-]+?) cards? from among them and put (?:it|them) into your hand\. "
    r"put the rest on the bottom of your library in a random order", re.I)
_LOOK_ONE = re.compile(
    r"look at the top card of your library\. if it's an? (?:(?P<what>[a-z ]+?) )?card(?P<chosen> of the chosen type)?, "
    r"you may reveal it and put it into your hand"
    r"(?P<gy>\. if you don't put the card into your hand, you may put it into your graveyard)?", re.I)
_LOOK_OTHER_REST = re.compile(
    r"look at the top [a-z]+ cards of your library\. you may (?:reveal )?.+? from among them .+?"
    r"put the rest (?:on the bottom of your library in any order|into your graveyard)", re.I)
_PAY = re.compile(r"you (?P<may>may )?pay (?P<mana>(?:\{[^}]+\})+)\. (?P<link>if|when) you do, (?P<rest>.+)", re.I)
_ATTACH_IT = re.compile(r"attach (?:~|this equipment) to it", re.I)
_TOKEN_PER_TYPE = re.compile(r"choose a creature type\. create (?P<tok>an? .+? token) for each creature you control of that type",
                             re.I)
_PROT_GROUP = re.compile(r"(?:Choose a color\. (?P<subj>.+?) gain protection from the chosen color"
                         r"|(?P<subj2>Creatures you control) gain protection from the color of your choice) until end of turn\.", re.I)
_PROT_ONE = re.compile(r"(?P<counter>Put a \+1/\+1 counter on target creature you control\. It|Target creature(?: you control)?)"
                       r" gains protection from the color of your choice until end of turn\.", re.I)
_PUT_BACK = re.compile(r"(?P<costs>[^:]+): Draw (?P<n>two|three|four|five) cards, then put (?P<m>two|three) cards from your "
                       r"hand on top of your library in any order\.")
_ENTERS_AND_UPKEEP = re.compile(r"When (?P<who>.+?) enters and at the beginning of your upkeep, (?P<body>.+)")


def _spec(man: dict, dsl: str) -> dict | Refused:
    spec = man["v06"].get("lookTop")
    if not spec or not dsl_at_least(dsl, str(spec.get("since", "99"))):
        return Refused("look_top", "the pinned manifest has no lookTop at this stamp")
    return spec


def _filter(words: str) -> dict | None:
    """"Dwarf or Equipment" -> the card selector; a subtype keeps its printed capital."""
    return parse_filter(words)


def _listed(words: str, man: dict) -> dict | Refused:
    """The words before "card", or a list of them: all types or all subtypes, which is what the manifest's `looked` asks."""
    if words.lower() == "permanent":
        from .batch6 import _permanent_types
        return {"of": "card", "anyTypes": _permanent_types(man)}
    flt = _filter(re.sub(r",? or |, ", " or ", words)) if re.search(r"^[^,]+(?:, [^,]+)+, or [^,]+$|^[^,]+$", words) else None
    fields = man["v06"]["selector"]["fields"]
    if flt is None or any("looked" not in fields[f].get("positions", []) for f in flt):
        return Refused("look_top_filter", "lookTop's filter asks for card types or for subtypes, not both, and no color or \"non\"")
    return flt


def _look_many(m: re.Match, man: dict, dsl: str) -> list[dict] | Refused | None:
    if m.group("take").lower() not in ("a", "an"):
        return Refused("look_top_take_many", "a look that takes more than one card is past lookTop's maxTake")
    spec = _spec(man, dsl)
    if isinstance(spec, Refused):
        return spec
    flt = _listed(m.group("what"), man)
    if isinstance(flt, Refused):
        return flt
    return [{"node": "lookTop", "count": _NUM[m.group("n").lower()], "take": {"filter": flt, "upTo": 1},
             "rest": "bottomRandom"}]


def _look_one(m: re.Match, man: dict, dsl: str) -> list[dict] | Refused | None:
    spec = _spec(man, dsl)
    if isinstance(spec, Refused):
        return spec
    chosen = None
    if m.group("chosen"):
        from . import batch10
        chosen = batch10.chosen_type(man, dsl, "looked")
        if isinstance(chosen, Refused):
            return chosen
    what = m.group("what")
    if m.group("chosen"):
        if what and what.lower() != "creature":
            return None
        flt: dict = {"of": "card", **({"types": ["Creature"]} if what else {}), "subtypes": [chosen]}
    else:
        flt = _filter(what) if what else None
        if flt is None:
            return None
    return [{"node": "lookTop", "count": 1, "take": {"filter": flt, "upTo": 1},
             "rest": "topOrGraveyard" if m.group("gy") else "top"}]


def _row(man: dict, dsl: str, key: str, construct: str) -> dict | Refused:
    spec = man["v06"].get(key)
    if not spec or not dsl_at_least(dsl, str(spec.get("since", "99"))):
        return Refused(construct, f"the pinned manifest has no {key} at this stamp")
    return spec


def _one_effect(body: str, dsl: str) -> dict | None:
    """One triggered body -> its single effect."""
    from .patterns import parse_text
    abilities, _spell, _modes, residue, missing = parse_text(f"When ~ enters, {body}.", dsl)
    if residue or missing or len(abilities) != 1 or len(abilities[0].get("effects", [])) != 1:
        return None
    return abilities[0]["effects"][0]


def _pay(m: re.Match, ctx: dict, man: dict, dsl: str) -> list[dict] | Refused | None:
    spec = _row(man, dsl, "resolutionPayment", "resolution_payment")
    if isinstance(spec, Refused):
        return spec
    mana = m.group("mana").upper()
    if not m.group("may") or not re.search(spec["pattern"], mana):
        return Refused("resolution_payment", "a payment as it resolves must be optional generic or coloured mana")
    pay = {"node": spec["node"], spec["field"]: mana, "optional": True}
    if m.group("link").lower() == "if":
        effect = _one_effect(m.group("rest"), dsl)
        if effect is None or effect.get("node") == spec["node"]:
            return None
        return [pay, dict(effect, ifYouDid=True)]
    paid = _row(man, dsl, "whenPaid", "trigger_reflexive")
    if isinstance(paid, Refused):
        return paid
    if not _ATTACH_IT.fullmatch(m.group("rest")) or ctx.get("it") != "triggerObject":
        return Refused("trigger_reflexive", 'the only "when you do" after a payment attaches this to the trigger object')
    attach = {"node": "attach", "attachment": {"self": True}, "to": {"of": "permanent", "ref": "triggerObject"}}
    return [pay, {"node": paid["node"], "when": {paid["when"]: True}, "ability": {"effects": [attach]}}]


def _choose(kind: str, man: dict, dsl: str) -> dict | Refused:
    spec = _row(man, dsl, "resolutionChoice", "resolution_choice")
    if isinstance(spec, Refused):
        return spec
    return {"node": spec["node"], spec["field"]: kind}


def _token_per_type(m: re.Match, man: dict, dsl: str) -> list[dict] | Refused | None:
    from . import batch10
    choose = _choose("creatureType", man, dsl)
    chosen = batch10.chosen_type(man, dsl, "effectCount")
    for got in (choose, chosen):
        if isinstance(got, Refused):
            return got
    token = _one_effect(f"create {m.group('tok')}", dsl)
    if token is None or token.get("node") != "createToken" or token.get("count") != 1:
        return None
    of = {"of": "permanent", "controller": "you", "types": ["Creature"], "subtypes": [chosen]}
    return [choose, dict(token, count={"kind": "count", "of": of})]


def _grant_from_chosen(text: str, dsl: str) -> tuple[str, dict] | None:
    """The target word and target of "<text> gain(s) flying until end of turn.", with protection from the chosen colour."""
    from .patterns import parse_text
    _a, spell, _m, residue, missing = parse_text(text, dsl)
    if residue or missing or not spell or len(spell["effects"]) != 1 or spell["effects"][0].get("keyword") != "flying":
        return None
    grant = dict(spell["effects"][0], keyword="protection")
    grant["from"] = {"colors": [{"chosen": "color"}]}
    return spell["targets"], grant


def spell(text: str, man: dict, dsl: str) -> dict | Refused | None:
    """P135: a whole spell that chooses a colour as it resolves."""
    if not dsl_at_least(dsl, SINCE):
        return None
    text = " ".join(text.split())
    group, one = _PROT_GROUP.fullmatch(text), _PROT_ONE.fullmatch(text)
    if not group and not one:
        return None
    choose = _choose("color", man, dsl)
    if isinstance(choose, Refused):
        return choose
    if group:
        got = _grant_from_chosen(f"{group.group('subj') or group.group('subj2')} gain flying until end of turn.", dsl)
        if got is None or got[1]["target"].get("mode") != "each":
            return None
        return {"spell": {"targets": got[0], "effects": [choose, got[1]]}}
    counter = one.group("counter").lower().startswith("put")
    subject = "Target creature you control" if counter else one.group("counter")
    got = _grant_from_chosen(f"{subject} gains flying until end of turn.", dsl)
    if got is None:
        return None
    word, grant = got
    effects = [choose, grant]
    if counter:
        effects.insert(0, {"node": "addCounters", "kind": "p1p1", "count": 1, "target": dict(grant["target"])})
    return {"spell": {"targets": word, "effects": effects}}


def _put_back(m: re.Match, man: dict, dsl: str) -> tuple[str, dict] | None:
    from . import batch6
    from .batch6 import build_activated
    spec = _row(man, dsl, "putBack", "put_back")
    if isinstance(spec, Refused) or "activated" not in spec["kinds"]:
        return None
    ability = build_activated(f"{m.group('costs')}: Draw {m.group('n')} cards.", man, dsl)
    count = _NUM[m.group("m")]
    if not isinstance(ability, dict) or count > spec["maxCount"]:
        return None
    move = {"node": spec["node"], "count": count, "destination": spec["destination"], "target": dict(spec["target"])}
    return batch6.ACTIVATED_ID, {"ability": dict(ability, effects=ability["effects"] + [move])}


def trigger_effect(body: str, ctx: dict, man: dict, dsl: str) -> list[dict] | Refused | None:
    """A whole triggered body of this batch -> its effects."""
    if not dsl_at_least(dsl, SINCE):
        return None
    b = body.strip().rstrip(".")
    m = _PAY.fullmatch(b)
    if m:
        return _pay(m, ctx, man, dsl)
    m = _TOKEN_PER_TYPE.fullmatch(b)
    if m:
        return _token_per_type(m, man, dsl)
    for regex, build in ((_LOOK_MANY, _look_many), (_LOOK_ONE, _look_one)):
        m = regex.fullmatch(b)
        if m:
            return build(m, man, dsl)
    if _LOOK_OTHER_REST.fullmatch(b):
        return Refused("look_top_rest", "lookTop puts the rest on the bottom at random, or one card back or in the graveyard")
    return None


def join(marked: list[tuple[str, bool]], man: dict, dsl: str) -> list[tuple[str, bool]]:
    """A trigger and its continuation sentences as one text when `build_trigger` reads the whole of it with a body of
    this batch."""
    if not dsl_at_least(dsl, SINCE):
        return marked
    from .batch6 import TRIGGER_REGEX
    out: list[tuple[str, bool]] = []
    i = 0
    while i < len(marked):
        s, bound = marked[i]
        texts = None
        if not bound and re.match(TRIGGER_REGEX, s.strip()):
            for k in (3, 2):
                run = marked[i:i + k]
                if len(run) == k:
                    texts = _texts(" ".join(x.strip() for x, _b in run), man, dsl)
                    if texts:
                        i += k
                        break
        if texts:
            out.extend((t, False) for t in texts)
            continue
        out.append((s, bound))
        i += 1
    return out


def _texts(text: str, man: dict, dsl: str) -> list[str] | None:
    """The one or two trigger texts `text` stands for, when each reads."""
    m = _ENTERS_AND_UPKEEP.fullmatch(text)
    texts = [f"When {m.group('who')} enters, {m.group('body')}",
             f"At the beginning of your upkeep, {m.group('body')}"] if m else [text]
    return texts if all(_reads(t, man, dsl) for t in texts) else None


def _reads(text: str, man: dict, dsl: str) -> bool:
    return isinstance(read_joined(text, man, dsl), tuple)


def read_joined(sentence: str, man: dict, dsl: str) -> tuple[str, dict] | None:
    """A trigger with a body of this batch (texts only `join` makes), or P132."""
    if not dsl_at_least(dsl, SINCE):
        return None
    m = _WHILE_ANOTHER.fullmatch(sentence.strip())
    if m:
        return _while_another(m, man, dsl)
    got = spell(sentence, man, dsl) if "color of your choice" in sentence else None
    if isinstance(got, dict):
        return SPELL_ID, got
    m = _PUT_BACK.fullmatch(sentence.strip())
    if m:
        return _put_back(m, man, dsl)
    if not re.search(r"look at the top ", sentence):
        return None
    from . import batch2
    built = batch2.build_trigger(sentence, man, dsl)
    if isinstance(built, dict) and any(e.get("node") == "lookTop" for e in built.get("effects", [])):
        return TRIGGER_ID, {"ability": built}
    return None


def _while_another(m: re.Match, man: dict, dsl: str) -> tuple[str, dict] | None:
    from . import grants
    item = grants.grant_item(m.group("kw"), man, dsl, [])
    if m.group("sub") not in man["v06"]["subtypes"] or not isinstance(item, dict):
        return None
    cond = {"condition": "controls", "selector": {"of": "permanent", "subtypes": [m.group("sub")], "other": True}}
    return WHILE_ID, {"ability": {"kind": "static", **item, "affected": {"self": True}, "duration": "asLongAs",
                                  "while": cond}}


def chosen_type_without_choice(abilities: list, spell, sentences: list[str]) -> list[str]:
    """The sentences that read "the chosen type" on a card that never chooses one (the checker passes such a card: C4)."""
    reads = [s for s in sentences if re.search(r"\bof the chosen type\b", s)]
    if not reads:
        return []
    entry = any(a.get("instead", {}).get("node") == "choose" and a["instead"].get("choose") == "creatureType"
                for a in abilities)
    lists = [a.get("effects", []) for a in abilities] + [(spell or {}).get("effects", [])]
    listed = any(e.get("node") == "choose" and e.get("choice") == "creatureType" for effs in lists for e in effs)
    return [] if entry or listed else reads
