"""Card batch 1: keyword grants, protection, landwalk, granted abilities, static conditions, equip qualities
(ruling COMPILER-2026-12-11-f8029c7-batch1; engine 0.3.36, DSL v0.25; COMPILER_README "Engine 0.3.36").

Every word is read from the pinned manifest (C3): the keyword values (`staticNodes`/`abilityKinds.static.fields.keyword`
and its `valuesSince`), the protection qualities (`from.fields`), the condition kinds and their per-position `since`
maps, the staticAffected shorthands, `triggerShapes`, `triggerTarget`. A phrase the manifest cannot say leaves the whole
sentence unread (None -> residue) or is refused by name (`Refused`), never emitted in part (C4).

What this module reads (P066-P071, general wording, never one card's sentence):

  P066  <subject> <predicate>[, <predicate>]* [and <predicate>].      a static per predicate item
        subject:   Equipped creature | Creatures you control | Other creatures you control | this creature | ~ | it
        predicate: gets +N/+M | has/have <grant list> | is a/an <Subtype> in addition to its other types | can't be blocked
        grant:     any keyword the manifest lists; protection from <colour>[ and from <colour>]*; protection from each
                   color that's not in your commander's color identity; nonbasic landwalk | <land type>walk;
                   ward {N}; a quoted activated or triggered ability ("{3}, {T}: Tap target creature.")
        prefixes:  "As long as equipped creature is <quality>, it ..." (condition host), "During your turn, ..."
                   (condition turn), "As long as you control a|an <noun>, ..." (condition controls),
                   "As long as this card is in your graveyard [and you control a|an <noun>], ..." (zone graveyard)
  P067  Protection from <colour list> | <land type>walk | nonbasic landwalk    (a keyword line: keyword abilities)
  P068  Equip <quality> <cost>   quality: legendary creature | commander | a creature type   (equip `target`)
  P069  Whenever a|an|another <noun> you control attacks, it gains <keyword list> until end of turn.   (triggerObject)
  P070  When|Whenever ~ <event>, <group> you control get +N/+M until end of turn.   (a group pump, locked set 611.2c)
  P071  <P064's attach-self trigger>. That creature gains <keyword list> until end of turn.   (chosenTarget)
  P072  Whenever a creature with <keyword> blocks or becomes blocked by ~|this creature, destroy that creature. (partner)
  P073  <costs>: Tap target <noun>.   (activated `tap`)

Declared limits, refused by name: protection from anything but colours or "each colour outside your commander's
identity" (`keyword_protection`), a two-effect trigger other than attach-then-grant (unread), myriad and "that many"
(not read here; other refusals name them).
"""

from __future__ import annotations

import json
import re

from . import cost_modifiers, events, trigger_targets
from .search import Refused
from .version import dsl_at_least

COLOR = {"white": "W", "blue": "U", "black": "B", "red": "R", "green": "G"}
_QUOTE = re.compile(r'"([^"]*)"')
_COMMANDER_QUALITY = "each color that's not in your commander's color identity"

# Sentences this module reads; `ACCEPT` keeps the older equipped-creature patterns (P037-P039) for every sentence
# without a batch-1 word, so their output is unchanged.
ACCEPT = re.compile(r"protection from|walk\b|\bward \{|shroud|can't be blocked|\"|in addition to its other types"
                    r"|^As long as|^During your turn", re.IGNORECASE)

_SUBJECT = (r"(?P<subj>Equipped creature|Other creatures you control|Creatures you control|this creature|~|it)")
_PREFIX = (r"(?:(?P<host>As long as equipped creature is (?P<hq>[^,]+), )"
           r"|(?P<turn>During your turn, )"
           r"|(?P<gy>As long as (?:this card|~) is in your graveyard(?: and you control (?:a|an) (?P<gyc>[^,]+))?, )"
           r"|(?P<ctl>As long as you control (?:a|an) (?P<cq>[^,]+), ))?")
STATIC_REGEX = rf'^{_PREFIX}{_SUBJECT} (?P<body>(?:gets?|has|have|is|can\'t)(?:[^"]|"[^"]*")+?)\.?$'
KEYWORD_LINE_REGEX = r"^(?:Protection from (?P<prot>[a-z ,']+)|(?P<walk>[a-z]+walk))\.?$"
EQUIP_REGEX = r"^Equip (?P<q>legendary creature|commander|[A-Z][a-z]+) (?P<cost>(?:\{(?:[0-9]+|[WUBRGC])\})+)\.?$"
ATTACKS_GAINS_REGEX = (r"^Whenever (?P<head>a|an|another) (?P<np>[A-Za-z][A-Za-z' -]*? you control) attacks,"
                       r" it gains (?P<kw>[a-z ,']+) until end of turn\.?$")
GROUP_PUMP_REGEX = (r"^(?:When|Whenever) ~ (?P<ev>attacks|blocks|becomes blocked|enters(?: the battlefield)?),"
                    r" (?P<np>(?:other )?[A-Za-z][A-Za-z' -]*? you control) get \+(?P<p>\d+)/\+(?P<t>\d+)"
                    r" until end of turn\.?$")
ATTACH_THEN_GRANT_REGEX = (trigger_targets.ATTACH_SELF_REGEX[:-len(r"\.?$")] + r"\. That creature gains (?P<kw>[a-z ,']+)"
                           r" until end of turn\.?$")
PARTNER_REGEX = (r"^Whenever a creature with (?P<kw>[a-z ,']+) blocks or becomes blocked by (?:~|this creature),"
                 r" destroy that creature\.?$")
TAP_REGEX = r"^(?P<costs>[^:\"]+): Tap target (?P<np>[A-Za-z' ]+?)\.?$"

# "That creature gains ..." right after the attach-self trigger: joined to it before the sentence patterns run.
THAT_CREATURE_GAINS = re.compile(r"^That creature gains [a-z ,']+ until end of turn\.?$")


def _since_ok(dsl: str, since) -> bool:
    return since is None or dsl_at_least(dsl, str(since))


def _kw_values(man: dict, dsl: str) -> dict[str, str]:
    """Oracle phrase -> keyword value for every static `grantKeyword` keyword the manifest has at `dsl`."""
    spec = man["v06"]["abilityKinds"]["static"]["fields"]["keyword"]
    since = spec.get("valuesSince", {})
    out = {}
    for v in spec["values"]:
        if not _since_ok(dsl, since.get(v)):
            continue
        out[v.replace("_", " ").replace("cant ", "can't ")] = v
    return out


def _colours(text: str) -> list[str] | None:
    """"black and from red" / "black" / "white, from blue, and from black" -> ["B", "R"] (None on any other word)."""
    parts = re.split(r",? and from |, from ", text.strip())
    out = [COLOR.get(p.strip()) for p in parts]
    if not out or None in out or len(set(out)) != len(out):
        return None
    return out


def _from(text: str, man: dict, dsl: str) -> dict | Refused | None:
    """The `from` of a protection: colours, or the Commander's Plate quality."""
    spec = man["v06"]["abilityKinds"]["static"]["fields"].get("from")
    if spec is None or not _since_ok(dsl, spec.get("since")):
        return Refused("keyword_protection", "the pinned manifest has no protection `from` at this stamp")
    if text.strip() == _COMMANDER_QUALITY:
        if "colorsOutsideCommanderIdentity" not in spec["fields"].get("quality", {}).get("values", []):
            return Refused("keyword_protection", "the pinned manifest has no commander-identity protection quality")
        return {"quality": "colorsOutsideCommanderIdentity"}
    cols = _colours(text)
    if cols is None:
        return Refused("keyword_protection", f"protection from {text!r}: only colours and"
                                             " \"each color that's not in your commander's color identity\"")
    return {"colors": cols}


def _walk(word: str, man: dict) -> dict | None:
    """"nonbasic land" / "swamp" (the part before "walk") -> the landwalk selector."""
    if word == "nonbasic land":
        return {"of": "permanent", "types": ["Land"], "notSupertypes": ["Basic"]}
    parsed = cost_modifiers.parse_permanents(word.capitalize(), man, plural=False)
    if parsed is None or parsed[1] or list(parsed[0]) != ["of", "subtypes"]:
        return None
    return parsed[0]


def _split_list(text: str) -> list[str]:
    """A grant list: "flying, first strike, and protection from black and from red" -> its items (a protection's
    "and from" stays with it; quoted text was replaced by placeholders before)."""
    raw = [p.strip() for p in re.split(r",\s*(?:and\s+)?|\s+and\s+", text.strip()) if p.strip()]
    out: list[str] = []
    for p in raw:
        if p.startswith("from ") and out and out[-1].startswith("protection from"):
            out[-1] += " and " + p
        else:
            out.append(p)
    return out


def grant_item(phrase: str, man: dict, dsl: str, quotes: list[str]) -> dict | Refused | None:
    """One item of a grant list -> the fields of one grantKeyword / grantAbility static (without affected/duration)."""
    p = phrase.strip()
    m = re.fullmatch(r"Q(\d+)", p)
    if m:
        ab = inner_ability(quotes[int(m.group(1))], man, dsl)
        if ab is None or isinstance(ab, Refused):
            return ab
        return {"static": "grantAbility", "ability": ab}
    low = p.lower()
    kws = _kw_values(man, dsl)
    if low.startswith("protection from "):
        if "protection" not in kws:
            return Refused("keyword_protection", "the pinned manifest has no granted protection at this stamp")
        fr = _from(low[len("protection from "):], man, dsl)
        if fr is None or isinstance(fr, Refused):
            return fr
        return {"static": "grantKeyword", "keyword": "protection", "from": fr}
    m = re.fullmatch(r"(nonbasic land|[a-z]+)walk", low)
    if m:
        walk = _walk(m.group(1), man)
        if walk is None or "landwalk" not in kws:
            return None
        return {"static": "grantKeyword", "keyword": "landwalk", "walk": walk}
    m = re.fullmatch(r"ward (\{\d+\})", low)
    if m:
        cost = man["v06"]["abilityKinds"]["static"]["fields"].get("cost")
        if "ward" not in kws or cost is None or not _since_ok(dsl, cost.get("since")):
            return None
        return {"static": "grantKeyword", "keyword": "ward", "cost": m.group(1)}
    if low in kws and low not in ("protection", "landwalk", "ward"):
        return {"static": "grantKeyword", "keyword": kws[low]}
    return None


def inner_ability(text: str, man: dict, dsl: str) -> dict | Refused | None:
    """A quoted ability: exactly one activated or triggered ability, read by the usual sentence patterns."""
    from .patterns import parse_text
    sentence = text.strip()
    if not sentence.endswith("."):
        sentence += "."
    abilities, spell, modes, residue, missing = parse_text(sentence, dsl)
    if residue or missing or spell is not None or modes is not None or len(abilities) != 1:
        return None
    ab = abilities[0]
    if ab.get("kind") not in ("activated", "triggered"):
        return None
    if "_selfOrAnother" in (ab.get("trigger") or {}):       # batch 5: a marker that needs the card itself (unread here)
        return None
    return ab


def _affected(subj: str, man: dict) -> dict | None:
    short = {w: json.loads(x) for w, x in man["v06"]["selector"]["shorthands"].get("staticAffected", {}).items()}
    word = {"equipped creature": "equippedCreature", "it": "equippedCreature", "this creature": "self", "~": "self",
            "creatures you control": "creaturesYouControl",
            "other creatures you control": "otherCreaturesYouControl"}.get(subj.lower())
    return short.get(word) if word else None


def _host_quality(q: str, man: dict) -> dict | None:
    """"legendary" / "a Human" / "a legendary Samurai" -> the host condition's selector."""
    q = re.sub(r"^(?:a|an) ", "", q.strip())
    if q == "legendary":
        return {"of": "permanent", "supertypes": ["Legendary"]}
    parsed = cost_modifiers.parse_permanents(q, man, plural=False)
    if parsed is None or parsed[1]:
        return None
    return parsed[0]


def _condition(m: re.Match, man: dict, dsl: str) -> tuple[dict | None, str | None] | None:
    """The sentence's prefix -> (while condition or None, zone or None); None when a word is unread."""
    if m.group("host"):
        sel = _host_quality(m.group("hq"), man)
        return None if sel is None else ({"condition": "host", "selector": sel}, None)
    if m.group("turn"):
        return {"condition": "turn", "whose": "you"}, None
    if m.group("ctl") or m.group("gyc"):
        parsed = cost_modifiers.parse_permanents(m.group("cq") or m.group("gyc"), man, plural=False)
        if parsed is None or parsed[1]:
            return None
        return {"condition": "controls", "selector": parsed[0]}, ("graveyard" if m.group("gy") else None)
    if m.group("gy"):
        return None, "graveyard"
    return None, None


def _predicates(body: str) -> list[str]:
    """"gets +1/+1 and has vigilance and Q0" -> ["gets +1/+1", "has vigilance and Q0"]."""
    starts = [mm.start(1) for mm in re.finditer(r"(?:^|,\s+(?:and\s+)?|\s+and\s+)(gets? |has |have |is an? |can't be blocked)",
                                                body)]
    if not starts or starts[0] != 0:
        return []
    ends = starts[1:] + [len(body)]
    return [re.sub(r",?\s*(?:and)?\s*$", "", body[a:b]).strip() for a, b in zip(starts, ends)]


def build_static(m: re.Match, man: dict, dsl: str) -> list[dict] | Refused | None:
    """P066 -> a list of static abilities (one per item), a `Refused`, or None."""
    quotes: list[str] = []

    def _q(mm):
        quotes.append(mm.group(1))
        return f"Q{len(quotes) - 1}"

    body = _QUOTE.sub(_q, m.group("body"))
    subj = m.group("subj")
    cond = _condition(m, man, dsl)
    if cond is None:
        return None
    while_, zone = cond
    if subj.lower() == "it" and not m.group("host"):
        return None
    affected = _affected(subj, man)
    if affected is None:
        return None
    statics: list[dict] = []
    preds = _predicates(body)
    if not preds:
        return None
    for pred in preds:
        items: list[dict] = []
        pm = re.fullmatch(r"gets? \+(\d+)/\+(\d+)", pred)
        if pm:
            items.append({"static": "modifyPT", "power": int(pm.group(1)), "toughness": int(pm.group(2))})
        elif pred.startswith(("has ", "have ")):
            for it in _split_list(pred.split(" ", 1)[1]):
                built = grant_item(it, man, dsl, quotes)
                if built is None or isinstance(built, Refused):
                    return built
                items.append(built)
        elif pred == "can't be blocked":
            built = grant_item("can't be blocked", man, dsl, quotes)
            if built is None or isinstance(built, Refused):
                return built
            items.append(built)
        else:
            tm = re.fullmatch(r"is an? ([A-Z][a-z]+) in addition to its other types", pred)
            if not tm or tm.group(1) not in man["v06"]["subtypes"]:
                return None
            items.append({"static": "changeTypes", "addSubtypes": [tm.group(1)]})
        for it in items:
            ab = {"kind": "static", **it, "affected": dict(affected),
                  "duration": "asLongAs" if while_ else "indefinite"}
            if while_:
                ab["while"] = while_
            if zone:
                ab["zone"] = zone
            statics.append(ab)
    if any(q is not None for q in quotes) and not any(s.get("static") == "grantAbility" for s in statics):
        return None
    return statics


def build_keyword_line(m: re.Match, man: dict, dsl: str) -> list[dict] | Refused | None:
    """P067: "Protection from black" -> one keyword ability per colour (702.16g); "<type>walk" -> a landwalk keyword."""
    spec = man["v06"]["abilityKinds"]["keyword"]["fields"]
    since = spec["keyword"].get("valuesSince", {})
    if m.group("prot"):
        if "protection" not in spec["keyword"].get("implemented", []) or not _since_ok(dsl, since.get("protection")):
            return Refused("keyword_protection", "the pinned manifest has no protection keyword at this stamp")
        fr = _from(m.group("prot"), man, dsl)
        if fr is None or isinstance(fr, Refused):
            return fr
        if "colors" in fr:
            return [{"kind": "keyword", "keyword": "protection", "from": {"colors": [c]}} for c in fr["colors"]]
        return [{"kind": "keyword", "keyword": "protection", "from": fr}]
    wm = re.fullmatch(r"(nonbasic land|[a-z]+)walk", m.group("walk").lower())
    walk = _walk(wm.group(1), man) if wm else None
    if walk is None:
        return None
    if "landwalk" not in spec["keyword"].get("implemented", []) or not _since_ok(dsl, since.get("landwalk")):
        return Refused("keyword_landwalk", "the pinned manifest has no landwalk keyword at this stamp")
    return [{"kind": "keyword", "keyword": "landwalk", "walk": walk}]


def build_equip(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    """P068: "Equip legendary creature {1}" / "Equip commander {3}" / "Equip Human {1}" -> equip with a `target`."""
    spec = man["v06"]["abilityKinds"]["keyword"]["fields"].get("target")
    if spec is None or not _since_ok(dsl, spec.get("since")):
        return Refused("equip_quality", "the pinned manifest has no equip `target` quality at this stamp")
    q = m.group("q")
    if q == "legendary creature":
        target = {"of": "permanent", "supertypes": ["Legendary"]}
    elif q == "commander":
        target = {"of": "permanent", "commander": True}
    elif q in man["v06"]["subtypes"]:
        target = {"of": "permanent", "subtypes": [q]}
    else:
        return None
    return {"kind": "keyword", "keyword": "equip", "costs": [{"cost": "mana", "amount": m.group("cost")}],
            "target": target}


def _keyword_list(text: str, man: dict, dsl: str) -> list[str] | None:
    kws = _kw_values(man, dsl)
    items = _split_list(text)
    out = [kws.get(i) for i in items]
    if not out or None in out or len(set(out)) != len(out) or {"protection", "landwalk", "ward"} & set(out):
        return None
    return out


def _trigger_shape_ok(man: dict, dsl: str, node: str, word: str) -> bool:
    v06 = man["v06"]
    tr = v06["abilityKinds"]["triggered"]
    if node not in tr.get("effectsImplemented", []) or not _since_ok(dsl, tr.get("effectsSince", {}).get(node)) \
            or not _since_ok(dsl, tr.get("effectsImplementedSince", {}).get(node)):
        return False
    if word not in v06.get("triggerShapes", {}).get(node, []):
        return False
    return _since_ok(dsl, v06.get("triggerShapesSince", {}).get(f"{node}.{word}"))


def _grant_effect(kws: list[str], ref: str) -> dict:
    eff: dict = {"node": "grantKeyword"}
    if len(kws) == 1:
        eff["keyword"] = kws[0]
    else:
        eff["keywords"] = kws
    eff.update({"duration": "untilEndOfTurn", "target": {"of": "permanent", "ref": ref}})
    return eff


def build_attacks_gains(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    """P069: "Whenever a Dragon you control attacks, it gains double strike until end of turn." (Atarka)."""
    from . import watchers
    kws = _keyword_list(m.group("kw"), man, dsl)
    if kws is None:
        return None
    other = m.group("head").lower() == "another"
    sel = watchers.parse_source(m.group("np"), False, other, man)
    if sel is None:
        return None
    if not _trigger_shape_ok(man, dsl, "grantKeyword", "triggerObject"):
        return Refused("trigger_object", "the pinned manifest has no triggered `grantKeyword` on `triggerObject`")
    refusal = watchers.source_refusal(sel, False, man, "attacks", dsl=dsl)
    if refusal is not None:
        return refusal
    return {"kind": "triggered", "trigger": {"on": "attacks", "source": sel}, "effects": [_grant_effect(kws, "triggerObject")]}


def build_group_pump(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    """P070: "Whenever ~ attacks, Samurai creatures you control get +1/+1 until end of turn." (Nagao)."""
    evs = events.parse_events(m.group("ev").lower().replace(" the battlefield", ""))
    parsed = cost_modifiers.parse_permanents(m.group("np"), man, plural=True)
    if evs is None or parsed is None or not parsed[1]:
        return None
    sel = {**parsed[0], "mode": "each"}
    v06 = man["v06"]
    tr = v06["abilityKinds"]["triggered"]
    if "pump" not in tr.get("effectsImplemented", []) or not dsl_at_least(dsl, "0.25"):
        return Refused("trigger_group_pump", "the pinned manifest has no triggered group `pump`")
    refusal = events.events_refusal(evs, man)
    if refusal is not None:
        return refusal
    trigger: dict = {"on": evs[0], "scope": "self"}
    return {"kind": "triggered", "trigger": trigger,
            "effects": [{"node": "pump", "power": int(m.group("p")), "toughness": int(m.group("t")),
                         "duration": "untilEndOfTurn", "target": sel}]}


def build_attach_then_grant(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    """P071: P064's trigger, then "That creature gains <keywords> until end of turn." (Celestial Armor)."""
    first = trigger_targets.build_attach_self(m, man, dsl)
    if first is None or isinstance(first, Refused):
        return first
    kws = _keyword_list(m.group("kw"), man, dsl)
    if kws is None:
        return None
    tr = man["v06"]["abilityKinds"]["triggered"]
    if not _trigger_shape_ok(man, dsl, "grantKeyword", "chosenTarget") or tr.get("maxEffects", 1) < 2:
        return Refused("trigger_attach_then_grant", "the pinned manifest has no grant to the chosen target after an attach")
    eff = {"node": "grantKeyword", "keywords": kws, "duration": "untilEndOfTurn",
           "target": {"of": "permanent", "ref": "chosenTarget"}}
    return {**first, "effects": first["effects"] + [eff]}


def build_partner(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    """P072: "Whenever a creature with deathtouch blocks or becomes blocked by this creature, destroy that creature."."""
    kws = _keyword_list(m.group("kw"), man, dsl)
    if kws is None:
        return None
    fields = man["v06"]["abilityKinds"]["triggered"]["fields"]["trigger"]["fields"]
    partner = fields.get("partner")
    if partner is None or not _since_ok(dsl, partner.get("since")) \
            or not _trigger_shape_ok(man, dsl, "destroy", "triggerObject"):
        return Refused("trigger_partner", "the pinned manifest has no trigger `partner` with a destroy of the trigger object")
    refusal = events.events_refusal(["blocks", "becomesBlocked"], man)
    if refusal is not None:
        return refusal
    return {"kind": "triggered",
            "trigger": {"on": "blocks", "orOn": ["becomesBlocked"], "source": {"self": True},
                        "partner": {"of": "permanent", "keywords": kws}},
            "effects": [{"node": "destroy", "target": {"of": "permanent", "ref": "triggerObject"}}]}


def build_tap(m: re.Match, man: dict, dsl: str, parse_costs) -> dict | Refused | None:
    """P073: "<costs>: Tap target creature." -> activated `tap` (manifest `activatedTargets.tap`)."""
    costs = parse_costs(m.group("costs"))
    if costs is None:
        return None
    parsed = cost_modifiers.parse_permanents(m.group("np"), man, plural=False)
    if parsed is None or parsed[1]:
        return None
    v06 = man["v06"]
    ak = v06["abilityKinds"]["activated"]
    spec = v06["effects"].get("tap")
    words = v06.get("activatedTargets", {}).get("tap", [])
    target = {"mode": "target", **parsed[0]}
    short = {w: json.loads(x) for w, x in v06["selector"]["shorthands"].get("target", {}).items()}
    if spec is None or not _since_ok(dsl, spec.get("since")) or "tap" not in ak.get("effectsImplemented", []) \
            or not any(short.get(w) == target for w in words):
        return Refused("activated_tap", "the pinned manifest has no activated `tap` on that target")
    return {"kind": "activated", "costs": costs, "effects": [{"node": "tap", "target": target}]}


def reads(sentence: str, dsl: str) -> bool:
    """True when P066/P067 read this sentence at `dsl` (so a keyword-line `keyword_protection` miss is not one)."""
    man = events._manifest()
    for rx, fn in ((KEYWORD_LINE_REGEX, build_keyword_line), (STATIC_REGEX, build_static)):
        m = re.match(rx, sentence.strip(), re.IGNORECASE if rx is KEYWORD_LINE_REGEX else 0)
        if m:
            built = fn(m, man, dsl)
            return built is not None and not isinstance(built, Refused)
    return False


def protection_part(part: str, dsl: str | None) -> list[dict] | None:
    """"protection from black" in a keyword line with other keywords ("Flying, protection from black") -> what P067 reads
    on a line of its own. Since 0.49, like the other parts of such a line."""
    if not dsl or not dsl_at_least(dsl, "0.49") or not part.startswith("protection from "):
        return None
    m = re.match(KEYWORD_LINE_REGEX, part, re.IGNORECASE)
    built = m and build_keyword_line(m, events._manifest(), dsl)
    return built if isinstance(built, list) else None


def join_attach_then_grant(marked: list[tuple[str, bool]]) -> list[tuple[str, bool]]:
    """"When this Equipment enters, attach it to target creature you control." + "That creature gains ... until end of
    turn." (the next sentence, neither bound) -> one sentence for P071."""
    out: list[tuple[str, bool]] = []
    i = 0
    while i < len(marked):
        s, b = marked[i]
        if (i + 1 < len(marked) and not b and not marked[i + 1][1]
                and re.match(trigger_targets.ATTACH_SELF_REGEX, s.strip(), re.IGNORECASE)
                and THAT_CREATURE_GAINS.match(marked[i + 1][0].strip())):
            out.append((s.strip().rstrip(".") + ". " + marked[i + 1][0].strip(), b))
            i += 2
            continue
        out.append((s, b))
        i += 1
    return out
