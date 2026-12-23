"""Card batch 2: triggers, counters, trigger targets (ruling COMPILER-2026-12-11-72e517c-batch2; engine 0.3.37, DSL v0.26;
COMPILER_README "Engine 0.3.37").

Every word is read from the pinned manifest (C3): the trigger events and fields (`trigger.fields`, their `since` and
`valuesSince`), the watcher fields (`watcherSource.fields` / `fieldsSince`), `castSource`, the selector fields and their
positions (`positionsSince`), `triggerShapes` / `triggerShapesSince`, `triggerGroups`, `triggerTargetAny`, the counter kinds
(`effects.addCounters.slots.kind`, `counterKindsImplemented`), `effectSlotKinds`, the condition kinds (`since`,
`atLeastSince`, `anySelectorSince`) and the ability constraints (`v06.constraints`). A phrase the manifest cannot say leaves the
sentence unread (None -> residue) or is refused by name (`Refused`), never emitted in part (C4).

This module reads only sentences no older pattern reads (`read` is tried by `patterns._read_sentence` after the older
patterns leave a sentence unread), so every older output is unchanged; and only at DSL 0.26 or later (I13).

  P074  <head>, [if <condition>, ]<effect>.                                     a triggered ability
        head:      At the beginning of your|each upkeep
                   | Whenever you|a player|an opponent cast[s] a|an <spell noun phrase> spell        (castSpell)
                   | When|Whenever <subject> <event>[ or <event>]
        subject:   ~ | this <type or subtype word>  (self) | equipped|enchanted creature (host)
                   | a|an|another <noun phrase>  (a watcher; "X or Y" -> anyTypes/anySubtypes, "that's enchanted or
                     equipped" -> attachedBy, "with power N or greater" -> stats)
        event:     enters [tapped|untapped] | attacks [alone] | dies | is put into a graveyard from the battlefield (700.4)
                   | leaves the battlefield | blocks | becomes blocked | becomes tapped | deals damage | is dealt damage
                   | becomes the target of a spell or ability [<who> controls] | deals combat damage to a player
        condition: you control a|an <noun phrase> | you control <N> or more <plural noun phrase>
                   | it's|it is|~ is <enchanted|equipped|enchanted or equipped>
        effect:    put <N> <kind> counter[s] on <self | equipped creature | it | each <group> | target <noun phrase>>
                   | <~|it> deals N damage|that much damage to <that player | that creature's controller | any target
                     [that isn't a|an <word>] | target <noun phrase>>
                   | it|that creature gets +N/+M | gains <keywords> until end of turn
                   | every clause `events._effect` reads (life, cards, damage words, tokens, a self pump ...)
  P075  ~|This land enters tapped unless you control <N> or more [other] <plural noun phrase>
                                                   | a|an <noun phrase>  (atLeast 1).        (entry replacement)
  P066  "Creatures you control have trample." and its siblings: P066's own builder (`grants.build_static`), whose
        `ACCEPT` keeps P037-P039's sentences; read here only when no pattern read the sentence.

Refused by name: `trigger_event` (an event or field the manifest lacks at this stamp), `trigger_becomes_target_copy`
("becomes the target of a copy", engine O-44), `trigger_any_number_of_targets` and `trigger_reflexive` (Thorin,
Mountain-king's shapes, batch 5), `trigger_counter_kind` (a counter kind the manifest does not implement for a triggered
ability), `trigger_target` (a target, group or word the manifest's tables do not list), `trigger_condition`,
`trigger_constraint` (the built ability breaks a `v06.constraints` entry), `trigger_recipient_battle` (a manifest that knows
battles needs a recipient that names them), `entry_unless` (P075: a selector the manifest's
`entryReplacements.unless` cannot say), `token_effect` (a token name the manifest does not predefine).

Declared reading (stated in the report): "deals combat damage to a player or battle" is `recipient` `{"of":"player"}` only
while the manifest's `cardTypes` has no Battle, so no battle can ever be on the battlefield; a manifest that lists Battle
makes it a named refusal.
"""

from __future__ import annotations

import json
import re

from . import cost_modifiers, events, grants, plurals, tokens, watchers
from .oracle_v06 import _holds
from .search import Refused
from .version import dsl_at_least

SINCE = "0.26"
TRIGGER_ID = "P074_batch2_trigger"
ENTERS_UNLESS_ID = "P075_enters_tapped_unless_count"

# The audit regexes (C8). P074's is only the outline; the grammar below reads every word or nothing.
TRIGGER_REGEX = r"^(?:When|Whenever|At the beginning of) [^,]+,.+$"
ENTERS_UNLESS_REGEX = (r"^(?:~|This land) enters(?: the battlefield)? tapped unless you control"
                       r" (?:(?P<n>\d+|two|three|four|five|six|seven|eight|nine|ten) or more (?P<np>[A-Za-z' ]+?)"
                       r"|(?:a|an) (?P<one>(?:(?! or )[A-Za-z' ])+?))\.?$")

_NUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
        "nine": 9, "ten": 10}
_N = r"(?:\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten)"
_WHO = {"an opponent controls": "opponent", "you control": "you", "a player controls": "any"}
_ATTACHED = {"enchanted": ("subtypes", ["Aura"]), "equipped": ("subtypes", ["Equipment"]),
             "enchanted or equipped": ("anySubtypes", ["Aura", "Equipment"]),
             "equipped or enchanted": ("anySubtypes", ["Equipment", "Aura"])}
_HOST = re.compile(r"(?:equipped|enchanted) creature", re.IGNORECASE)   # the host as a trigger subject
_IT = ("it", "that creature")


def _num(tok: str) -> int | None:
    tok = tok.lower()
    if tok.isdigit():
        return int(tok) if int(tok) >= 1 else None
    return _NUM.get(tok)


_NEVER = object()    # an absent `...Since` entry: the field or value never joined at any MINOR


def _since_ok(dsl: str, since) -> bool:
    if since is _NEVER:
        return False
    return since is None or dsl_at_least(dsl, str(since))


def _missing(ref: Refused, sentence: str) -> dict:
    return {"missing": {"construct": ref.construct, "oraclePhrase": sentence.strip(),
                        "proposedNodeShape": {"note": ref.reason}}}


# ------------------------------------------------------------------------------------------------- selectors
def _vocab(man: dict) -> tuple[dict, dict]:
    fields = man["v06"]["selector"]["fields"]
    types = {t.lower(): t for t in fields["types"]["values"]}
    subs = {s.lower(): s for s in man["v06"]["subtypes"]}
    return types, subs


def is_self_word(word: str, man: dict) -> bool:
    """"~" or "this <word>" where the word is a card type, "permanent" or a subtype the manifest names."""
    if word == "~":
        return True
    m = re.fullmatch(r"this (\S+)", word, re.IGNORECASE)
    if not m:
        return False
    types, subs = _vocab(man)
    w = m.group(1).lower()
    return w in types or w == "permanent" or w in subs


def _members(noun_list: str) -> list[str] | None:
    """"artifact or creature" / "Aura, Equipment, or Vehicle" -> the nouns; None when it is not such a list."""
    m = re.fullmatch(r"([A-Za-z'-]+(?:, [A-Za-z'-]+)*),? or ([A-Za-z'-]+)", noun_list)
    if not m:
        return None
    first = m.group(1).split(", ")
    if len(first) > 1 and not noun_list.split(" or ")[0].endswith(","):
        return None                                   # "A, B or C" without the serial comma is not Oracle wording
    return first + [m.group(2)]


def _one_noun(noun: str, man: dict) -> tuple[str, str] | None:
    types, subs = _vocab(man)
    if noun.lower() in types:
        return "types", types[noun.lower()]
    if noun in man["v06"]["subtypes"]:
        return "subtypes", noun
    return None


def _merge(parts: list[tuple[str, str]]) -> dict:
    """Several nouns joined by "or" -> anyTypes / anySubtypes when they are all of one kind, else anyOf members."""
    fields = {f for f, _v in parts}
    if fields == {"types"}:
        return {"anyTypes": [v for _f, v in parts]}
    if fields == {"subtypes"}:
        return {"anySubtypes": [v for _f, v in parts]}
    return {"anyOf": [{f: [v]} for f, v in parts]}


def parse_np(np: str, man: dict) -> dict | None:
    """A singular noun phrase -> a selector (`of` permanent), or None when any word is unread.

    Adds to `watchers.parse_source` (P052's reader): a trailing "that's <enchanted|equipped|...>" (attachedBy) and a noun
    list "X or Y" / "X, Y, or Z" (anyTypes, anySubtypes, or anyOf when types and subtypes mix)."""
    attached = None
    m = re.fullmatch(r"(?P<rest>.+?) that(?:'s| is) (?P<q>enchanted or equipped|equipped or enchanted|enchanted|equipped)",
                     np)
    if m:
        np = m.group("rest")
        field, values = _ATTACHED[m.group("q")]
        attached = {field: list(values)}
    lst = re.fullmatch(r"(?P<list>[A-Za-z]+(?:, [A-Za-z]+)*,? or [A-Za-z]+)(?P<post>(?: [a-z][a-z0-9' ]*)?)", np)
    if lst and _members(lst.group("list")) is not None:
        parts = []
        for noun in _members(lst.group("list")):
            one = _one_noun(noun, man)
            if one is None:
                return None
            parts.append(one)
        rest = watchers.parse_source("permanent" + lst.group("post"), False, False, man)
        if rest is None or len(parts) != len({v for _f, v in parts}):
            return None
        sel = {**rest, **_merge(parts)}
    else:
        sel = watchers.parse_source(np, False, False, man)
        if sel is None:
            return None
    if attached is not None:
        sel["attachedBy"] = attached
    return sel


def _field_at(field: str, pos: str, man: dict, dsl: str) -> bool:
    spec = man["v06"]["selector"]["fields"].get(field)
    if spec is None or pos not in spec.get("positions", []) or not _since_ok(dsl, spec.get("since")):
        return False
    return _since_ok(dsl, spec.get("positionsSince", {}).get(pos))


def _nested_ok(sel: dict, man: dict, dsl: str) -> bool:
    """The members of `anyOf` and the selector of `attachedBy` at their own positions (`selector.nestedPositions`)."""
    nested = man["v06"]["selector"].get("nestedPositions", [])
    for field, pos in (("anyOf", "anyOfMember"), ("attachedBy", "attachedBy")):
        if field not in sel:
            continue
        if pos not in nested:
            return False
        for member in (sel[field] if field == "anyOf" else [sel[field]]):
            if any(not _field_at(f, pos, man, dsl) for f in member):
                return False
    return True


# ------------------------------------------------------------------------------------------------- the head
_EVENTS: list[tuple[str, str | None]] = [
    (r"becomes the target of a copy\b.*", "COPY"),
    (r"becomes the target of a spell or ability(?: (?P<who>an opponent controls|you control|a player controls))?",
     "becomesTarget"),
    (r"deals combat damage to (?P<rec>a player or battle|a player|an opponent)", "dealsDamage"),
    (r"enters(?: the battlefield)?(?: (?P<entered>tapped|untapped))?", "entersBattlefield"),
    (r"attacks(?: (?P<alone>alone))?", "attacks"),
    (r"is put into a graveyard from the battlefield", "dies"),       # 700.4: "dies" means exactly this
    (r"dies", "dies"), (r"leaves the battlefield", "leavesBattlefield"), (r"becomes blocked", "becomesBlocked"),
    (r"blocks", "blocks"), (r"becomes tapped", "becomesTapped"), (r"deals damage", "dealsDamage"),
    (r"is dealt damage", "isDealtDamage"),
]


def _events(text: str) -> tuple[list[str], dict] | Refused | None:
    """"enters or attacks" -> (["entersBattlefield", "attacks"], {}); the extra trigger fields of a single event."""
    out: list[str] = []
    extra: dict = {}
    rest = text
    while rest:
        for rx, ev in _EVENTS:
            m = re.match(rx + r"(?= or |$)", rest)
            if m:
                break
        else:
            return None
        if ev == "COPY":
            return Refused("trigger_becomes_target_copy", "a copy's targets are not built in the engine (O-44)")
        out.append(ev)
        g = m.groupdict()
        if g.get("entered"):
            extra["entered"] = g["entered"]
        if g.get("alone"):
            extra["alone"] = True
        if g.get("who"):
            extra["by"] = {"controller": _WHO[g["who"]]}
        if g.get("rec"):
            extra["combat"] = True
            extra["recipient"] = ({"controller": "opponent", "of": "player"} if g["rec"] == "an opponent"
                                  else {"of": "player"})
            if g["rec"].endswith("battle"):
                extra["_battle"] = True
        rest = rest[m.end():]
        if rest.startswith(" or "):
            rest = rest[4:]
            if not rest:
                return None
    if len(set(out)) != len(out) or (extra and len(out) > 1):
        return None
    return out, extra


def _trigger_gate(trigger: dict, man: dict, dsl: str) -> Refused | None:
    fields = man["v06"]["abilityKinds"]["triggered"]["fields"]["trigger"]["fields"]
    for key, value in trigger.items():
        spec = fields.get(key)
        if spec is None or not _since_ok(dsl, spec.get("since")):
            return Refused("trigger_event", f"trigger.{key} is not a field of the pinned manifest at DSL {dsl}")
        for v in (value if key == "orOn" else [value] if key == "on" else []):
            if v not in spec.get("values", []) or not _since_ok(dsl, spec.get("valuesSince", {}).get(v)):
                return Refused("trigger_event", f"{v!r} is not a value of trigger.{key} at DSL {dsl}")
        if key == "entered" and value not in spec.get("values", []):
            return Refused("trigger_event", f"entered {value!r} is not a value of the pinned manifest")
    return events.events_refusal([trigger["on"]] + trigger.get("orOn", []), man)


def _watcher_gate(sel: dict, event_list: list[str], man: dict, dsl: str) -> Refused | None:
    ws = man["v06"].get("watcherSource", {})
    for ev in event_list:
        if ev not in ws.get("events", []):
            return Refused("trigger_watcher_event", f"the pinned manifest has no watcher for {ev}")
    if sel.get("of") != ws.get("of"):
        return Refused("trigger_watcher_field", f"of {sel.get('of')!r}: the watcher watches {ws.get('of')!r}")
    later = ws.get("fieldsSince", {})
    for f in sorted(sel):
        known = f in ws.get("fields", []) or (f in later and _since_ok(dsl, later[f]))
        if not known or not _field_at(f, "triggerSource", man, dsl):
            return Refused("trigger_watcher_field", f"{f}: not a watcher field at triggerSource at DSL {dsl}")
    if not _nested_ok(sel, man, dsl):
        return Refused("trigger_watcher_field", "a nested selector field is not at its position at this DSL")
    return None


def _cast_head(m: re.Match, man: dict, dsl: str) -> tuple[dict, dict] | Refused | None:
    cs = man["v06"].get("castSource")
    who = {"you": "you", "a player": "any", "an opponent": "opponent"}[m.group("who").lower()]
    if (m.group("who").lower() == "you") != (m.group("verb") == "cast"):
        return None
    np = m.group("np") or ""
    if not np and not m.group("chosen"):
        return None
    sel: dict = {"of": "spell"}
    if who != "any":
        sel["controller"] = who
    words = np.split(" ")
    types, subs = _vocab(man)
    while words and words[0].startswith("non") and words[0][3:] in types:
        sel.setdefault("notTypes", []).append(types[words.pop(0)[3:]])
    rest = " ".join(words)
    members = _members(rest) if " or " in rest else ([rest] if rest else [])
    if members is None:
        return None
    parts = []
    for noun in members:
        one = _one_noun(noun, man)
        if one is None:
            return None
        parts.append(one)
    if len(parts) == 1:
        sel[parts[0][0]] = [parts[0][1]]
    elif parts:
        merged = _merge(parts)
        if "anyOf" in merged:
            return None                                # "an artifact or Dragon spell": no cast field says it
        sel.update(merged)
    if m.group("chosen"):
        from . import batch10
        chosen = batch10.chosen_type(man, dsl, "triggerSource")
        if isinstance(chosen, Refused):
            return chosen
        sel["subtypes"] = sel.get("subtypes", []) + [chosen]
    if cs is None or not _since_ok(dsl, cs.get("since")) or any(f not in cs.get("fields", []) for f in sel):
        return Refused("trigger_event", "the pinned manifest has no castSpell source with those fields")
    trigger = {"on": cs.get("event", "castSpell"), "source": sel}
    if m.group("copy"):
        spec = man["v06"]["abilityKinds"]["triggered"]["fields"]["trigger"]["fields"].get("orCopied")
        if not spec or not _since_ok(dsl, spec.get("since")):
            return Refused("trigger_event", "the pinned manifest has no cast-or-copy trigger")
        trigger["orCopied"] = True
    return trigger, {"self": False, "it": None}


_CAST = re.compile(r"Whenever (?P<who>you|a player|an opponent) (?P<verb>casts?)(?P<copy> or cop(?:y|ies))? an?(?: (?P<np>[A-Za-z, -]+?))?"
                   r" spell(?P<chosen> of the chosen type)?")
_UPKEEP = re.compile(r"At the beginning of (?P<whose>your|each) upkeep")
_EVENT_HEAD = re.compile(r"(?:When|Whenever) (?P<subj>.+?) (?P<ev>(?:enters|attacks|dies|is |leaves|blocks|becomes"
                         r"|deals).*)")


def parse_head(head: str, man: dict, dsl: str) -> tuple[dict, dict] | Refused | None:
    """The trigger phrase -> (trigger, context), a `Refused`, or None. The context says what "it" means and whether the
    ability's source is the card itself (`self`)."""
    both = batch8.two_enters_head(head, man, dsl)
    if both is not None:
        return both
    if head == "Whenever you gain life":                  # 0.39 (C8e): `gainsLife`
        since = man["v06"]["abilityKinds"]["triggered"]["fields"]["trigger"]["fields"]["on"]["valuesSince"]["gainsLife"]
        if dsl_at_least(dsl, since):
            return {"on": "gainsLife", "source": {"controller": "you", "of": "any"}}, {"self": False, "it": None}
    m = _UPKEEP.fullmatch(head)
    if m:
        source = {"controller": "you", "of": "any"} if m.group("whose") == "your" else {"of": "any"}
        return {"on": "upkeep", "source": source}, {"self": False, "it": None}
    m = _CAST.fullmatch(head)
    if m:
        return _cast_head(m, man, dsl)
    if re.match(r"When (?:you do|one or more .* this way)\b", head):
        return Refused("trigger_reflexive", "a reflexive trigger (603.12) is not built here (batch 5)")
    for m in _EVENT_HEAD.finditer(head):
        subj, ev = m.group("subj"), m.group("ev")
        pw = ev.endswith(" a player or planeswalker") and dsl_at_least(dsl, batch5.SINCE_LISTS)
        parsed = _events(ev[: -len(" or planeswalker")] if pw else ev)
        if parsed is None:
            continue
        if isinstance(parsed, Refused):
            return parsed
        evs, extra = parsed
        if is_self_word(subj, man):
            source, ctx = {"self": True}, {"self": True, "it": "self"}
        elif _HOST.fullmatch(subj):
            source, ctx = {"of": "permanent", "relation": "host"}, {"self": False, "it": None}
        elif (anyof := batch6.trigger_source_anyof(subj, man, dsl)) is not None:   # 0.35: "this creature or a commander you control"
            source, ctx = anyof, {"self": False, "it": "triggerObject"}
        elif (soa := batch5.self_or_another(subj, man, dsl)) is not None:
            if isinstance(soa, Refused):               # 0.30: the card itself counts only if it is that noun
                return soa
            source, marker = soa
            ctx = {"self": False, "it": "triggerObject", "selfOrAnother": marker}
        else:
            w = re.fullmatch(r"(?P<head>another|an?) (?P<np>.+)", subj)
            if not w:
                return None
            source = parse_np(w.group("np"), man)
            if source is None:
                source = batch5.np_with_keyword(w.group("np"), man, dsl)      # 0.30: "... you control with flying"
            if source is None or isinstance(source, Refused):
                return source
            if "anyKeywords" in source and not set(evs) <= batch5.KEYWORD_FILTER_EVENTS:
                # Declared approximation (O-31): the manifest does not say which events carry a keyword filter; the 0.3.46
                # checker names these two ("a watcher's keyword filter is implemented on 'attacks' and 'entersBattlefield' only").
                return Refused("trigger_keyword_filter", "a watcher's keyword filter is read on attacks and entersBattlefield only")
            if w.group("head").lower() == "another":
                source = {**source, "other": True}
            ctx = {"self": False, "it": "triggerObject"}
        battle = extra.pop("_battle", False)
        if pw:                                         # 0.30: "a player or planeswalker" (manifest playerOrPlaneswalker)
            recipient = batch5.player_or_planeswalker(man, dsl)
            if isinstance(recipient, Refused):
                return recipient
            extra["recipient"] = recipient
        trigger: dict = {"on": evs[0], "source": source, **extra}
        if len(evs) > 1:
            trigger["orOn"] = evs[1:]
        refusal = _trigger_gate(trigger, man, dsl)
        if refusal is not None:
            return refusal
        if battle and "Battle" in man.get("cardTypes", []):
            return Refused("trigger_recipient_battle", "the manifest knows battles: \"or battle\" needs a recipient for them")
        if not source.get("self") and "anyOf" not in source:      # 0.35: the anyOf source is its own manifest entry
            refusal = _watcher_gate(source, evs, man, dsl)
            if refusal is not None:
                return refusal
        return trigger, {**ctx, "events": evs}
    return None


# ------------------------------------------------------------------------------------------------- the condition
def _condition_gate(cond: dict, man: dict, dsl: str) -> Refused | None:
    kind = man["v06"]["conditions"]["kinds"].get(cond["condition"])
    pos = "interveningIf"
    if kind is None or pos not in kind.get("positions", []) or not _since_ok(dsl, kind.get("since")) \
            or not (kind.get("supported") or _since_ok(dsl, kind.get("supportedSince", {}).get(pos, _NEVER))):
        return Refused("trigger_condition", f"condition {cond['condition']!r} is not an interveningIf at DSL {dsl}")
    if "atLeast" in cond and cond["atLeast"] != 1 and not _since_ok(dsl, kind.get("atLeastSince", {}).get(pos, _NEVER)):
        return Refused("trigger_condition", "`atLeast` is not an interveningIf field at this DSL")
    if cond["condition"] == "controls" and not _since_ok(dsl, kind.get("anySelectorSince", {}).get(pos, _NEVER)):
        return Refused("trigger_condition", "a selector in an interveningIf `controls` is not read at this DSL")
    sel = cond["selector"]
    if any(not _field_at(f, "conditionObject", man, dsl) for f in sel) or not _nested_ok(sel, man, dsl):
        return Refused("trigger_condition", "a selector field is not at position conditionObject at this DSL")
    return None


def parse_condition(text: str, man: dict, dsl: str) -> dict | Refused | None:
    m = re.fullmatch(r"you control (?:a|an) (?P<np>.+)", text)
    if m:
        sel = watchers.parse_source(m.group("np"), False, False, man)
        cond = None if sel is None else {"condition": "controls", "selector": sel}
    else:
        m = re.fullmatch(rf"you control (?P<n>{_N}) or more (?P<np>.+)", text)
        if m:
            parsed = cost_modifiers.parse_permanents(m.group("np"), man, plural=True)
            if parsed is None and m.group("np") == "Plains" and _since_ok(dsl, "0.35"):
                parsed = ({"of": "permanent", "subtypes": ["Plains"]}, False)   # 0.35: the plural of Plains is Plains
            n = _num(m.group("n"))
            cond = None if parsed is None or parsed[1] or n is None else \
                {"condition": "controls", "selector": parsed[0], "atLeast": n}
        else:
            m = re.fullmatch(r"(?:it's|it is|~ is|this \S+ is) (?P<q>enchanted or equipped|equipped or enchanted"
                             r"|enchanted|equipped)", text)
            if not m or (text.startswith("this") and not is_self_word(text.rsplit(" ", 2)[0], man)):
                return None
            field, values = _ATTACHED[m.group("q")]
            cond = {"condition": "is", "selector": {"of": "permanent", "attachedBy": {field: list(values)}}}
    if cond is None:
        return None
    refusal = _condition_gate(cond, man, dsl)
    return refusal if refusal is not None else cond


# ------------------------------------------------------------------------------------------------- effects
def _shape_ok(node: str, word: str, man: dict, dsl: str) -> bool:
    return grants._trigger_shape_ok(man, dsl, node, word)


def _listed_counter_target(sel: dict, node: str, man: dict, dsl: str) -> bool:
    """C8e section 5: `triggerListTarget` takes a qualified chosen permanent for counters, alone or in a list."""
    spec = man["v06"].get("triggerListTarget") or {}
    return (node == "addCounters" and node in spec.get("listNodes", []) and _since_ok(dsl, spec.get("since"))
            and sel.get("mode") == "target" and sel.get("of") in spec.get("of", [])
            and ("Creature" in sel.get("types", []) or bool(sel.get("subtypes")))
            and all(f in spec.get("fields", []) and _field_at(f, "target", man, dsl) for f in sel)
            and _nested_ok(sel, man, dsl))


def _target_any(sel: dict, node: str, man: dict, dsl: str) -> Refused | None:
    if _listed_counter_target(sel, node, man, dsl):
        return None
    spec = man["v06"].get("triggerTargetAny")
    if spec is None or node not in spec.get("nodes", []) or not _since_ok(dsl, spec.get("since")) \
            or sel.get("of") not in spec.get("of", []) or sel.get("mode") != spec.get("mode") \
            or any(f not in spec.get("fields", []) or not _field_at(f, "target", man, dsl) for f in sel) \
            or not _nested_ok(sel, man, dsl):
        return Refused("trigger_target", f"the pinned manifest has no triggered {node} on that chosen target")
    # The manifest's triggerTargetAny covers a chosen target only when no shorthand word names it; a selector that
    # is a word (targetCreature, targetAny, targetPlayer, ...) is read as that word, which must be in
    # v06.triggerShapes[node] (with triggerShapesSince).
    words = man["v06"]["selector"]["shorthands"].get("target", {})
    word = next((w for w, j in words.items() if json.loads(j) == sel), None)
    # A chosen target creature for counters needs no word entry where the manifest lists addCounters as a node with one
    # chosen target (`triggerListTarget`, "alone or in an effect list").
    listed = man["v06"].get("triggerListTarget", {})
    if word == "targetCreature" and node == "addCounters" and node in listed.get("listNodes", []) \
            and _since_ok(dsl, listed.get("since")):
        return None
    if word is not None:
        later = man["v06"].get("triggerShapesSince", {}).get(f"{node}.{word}")
        if word not in man["v06"].get("triggerShapes", {}).get(node, []) or not _since_ok(dsl, later):
            return Refused("trigger_target", f"the pinned manifest has no triggered {node} on {word}")
    return None


def _group(sel: dict, node: str, man: dict, dsl: str) -> Refused | None:
    spec = man["v06"].get("triggerGroups")
    if spec is None or not _since_ok(dsl, spec.get("nodes", {}).get(node, _NEVER)) or sel.get("of") != spec.get("of") \
            or sel.get("mode") != spec.get("mode") or any(f not in spec.get("fields", []) for f in sel):
        return Refused("trigger_target", f"the pinned manifest has no triggered {node} on that group")
    return None


def _word_target(word: str, node: str, man: dict, dsl: str) -> dict | Refused:
    if not _shape_ok(node, word, man, dsl):
        return Refused("trigger_target", f"{node} on {word!r}: not in the pinned manifest's triggerShapes at DSL {dsl}")
    return json.loads(man["v06"]["selector"]["shorthands"]["target"][word])


def effect_target(text: str, node: str, ctx: dict, man: dict, dsl: str) -> dict | Refused | None:
    """Where a triggered counter or damage goes: a shorthand word, a group (each), or a chosen target (target)."""
    if is_self_word(text, man) or (text == "itself" and ctx["self"]):
        return _word_target("self", node, man, dsl)
    if text.lower() == "equipped creature":
        return _word_target("equippedCreature", node, man, dsl)
    if text in _IT:
        return None if ctx["it"] is None else _word_target(ctx["it"], node, man, dsl)
    if text in ("that player", "that creature's controller", "its controller"):
        return _word_target("triggerPlayer", node, man, dsl)       # 0.3.37: the controller of the trigger's object
    m = re.fullmatch(r"each (?P<np>.+)", text)
    if m:
        parsed = cost_modifiers.parse_permanents(m.group("np"), man, plural=False)
        if parsed is None:
            return None
        sel = {**parsed[0], "mode": "each"}
        refusal = _group(sel, node, man, dsl)
        return refusal if refusal is not None else sel
    m = re.fullmatch(r"any target(?: that isn't an? (?P<not>\S+))?", text)
    if m:
        sel = {"mode": "target", "of": "any"}
        if m.group("not"):
            one = _one_noun(m.group("not"), man)
            if one is None:
                return None
            sel["not" + one[0][0].upper() + one[0][1:]] = [one[1]]
        refusal = _target_any(sel, node, man, dsl)
        return refusal if refusal is not None else sel
    m = re.fullmatch(r"another target (?P<np>.+)", text)
    if m and node == "addCounters":
        sel = parse_np(m.group("np"), man)
        if sel is None:
            return None
        sel = {**sel, "mode": "target", "other": True}
        refusal = _target_any(sel, node, man, dsl)
        return refusal if refusal is not None else sel
    m = re.fullmatch(r"target (?P<np>.+)", text)
    if m:
        if m.group("np") in ("player", "opponent"):
            sel = {"mode": "target", "of": "player"}
            if m.group("np") == "opponent":
                sel["controller"] = "opponent"
        else:
            sel = parse_np(m.group("np"), man)
            if sel is None:
                return None
            sel = {**sel, "mode": "target"}
        refusal = _target_any(sel, node, man, dsl)
        return refusal if refusal is not None else sel
    return None


def _counter_kind(word: str, man: dict, dsl: str) -> str | Refused:
    spec = man["v06"]["effects"]["addCounters"]["slots"]["kind"]
    kind = "p1p1" if word == "+1/+1" else word
    later = spec.get("valuesSince", {}).get(kind)
    impl = man["v06"].get("counterKindsImplemented", {}).get(kind)
    ok = kind in spec.get("values", []) and kind in spec.get("implemented", spec.get("values", [])) \
        and _since_ok(dsl, later) and (impl is None or ("triggered" in impl.get("kinds", [])
                                                         and _since_ok(dsl, impl.get("since"))))
    return kind if ok else Refused("trigger_counter_kind", f"{word} counters are not implemented for a triggered ability")


_COUNTERS = re.compile(rf"put (?P<n>{_N}) (?P<kind>[+-]\d+/[+-]\d+|[a-z]+) counters? on (?P<to>.+)")
_SRC = r"(?P<src>~|this \S+|it|that creature)"
_DAMAGE = re.compile(rf"{_SRC} deals (?P<n>{_N}|that much) damage to (?P<to>.+)")
_PUMP = re.compile(r"(?:it|that creature) gets \+(?P<p>\d+)/\+(?P<t>\d+) until end of turn")
_GAINS = re.compile(r"(?:it|that creature) gains (?P<kw>[a-z ,']+) until end of turn")


def parse_effect(body: str, ctx: dict, man: dict, dsl: str) -> dict | Refused | None:
    if re.search(r"\bany number of target", body):
        return Refused("trigger_any_number_of_targets", "\"any number of target ...\" is not built here (batch 5)")
    tr = man["v06"]["abilityKinds"]["triggered"]
    m = _COUNTERS.fullmatch(body)
    if m:
        n = _num(m.group("n"))
        if n is None or (n == 1) != (not body.split(" on ")[0].endswith("counters")):
            return None
        kind = _counter_kind(m.group("kind"), man, dsl)
        if isinstance(kind, Refused):
            return kind
        if "addCounters" not in tr.get("effectsImplemented", []):
            return Refused("trigger_target", "the pinned manifest has no triggered addCounters")
        target = effect_target(m.group("to"), "addCounters", ctx, man, dsl)
        if target is None or isinstance(target, Refused):
            return target
        return {"node": "addCounters", "kind": kind, "count": n, "target": target}
    for hook in (batch5.damage_effect, batch5.that_many_effect):      # 0.30: computed damage, "that many" tokens
        eff = hook(body, ctx, man, dsl)
        if eff is not None:
            return eff
    m = _DAMAGE.fullmatch(body)
    if m:
        src = m.group("src")
        if src in _IT and ctx["it"] not in ("triggerObject", "self") or src not in _IT and not is_self_word(src, man):
            return None
        target = effect_target(m.group("to"), "damage", ctx, man, dsl)
        if target is None:                            # "each opponent", "you", ...: the older clauses (`watchers`)
            if src in _IT:                            # a self trigger's "it" is the card itself; a watched one is not
                return _older("~" + body[len(src):], ctx, man, dsl) if ctx["it"] == "self" else None
            return _older(body, ctx, man, dsl)
        if isinstance(target, Refused):
            return target
        if m.group("n") == "that much":
            amount: dict | int = {"kind": "eventAmount"}
            spec = man["v06"].get("amount", {}).get("kinds", {}).get("eventAmount")
            if spec is None or not _since_ok(dsl, spec.get("since")) \
                    or not (spec.get("supported") or _since_ok(dsl, spec.get("supportedSince", _NEVER))):
                return Refused("trigger_amount", "the pinned manifest has no amount kind eventAmount at this DSL")
        else:
            amount = _num(m.group("n"))
        eff: dict = {"node": "damage", "amount": amount, "target": target}
        if src in _IT and ctx["it"] == "triggerObject":    # "it" of a self trigger is the source itself (no slot)
            if "triggered" not in man["v06"].get("effectSlotKinds", {}).get("damage", {}).get("source", []) \
                    or not _field_at("ref", "effectSource", man, dsl):
                return Refused("trigger_target", "the pinned manifest has no damage `source` in a triggered ability")
            eff["source"] = {"of": "permanent", "ref": "triggerObject"}
        return eff
    m = _PUMP.fullmatch(body)
    if m and ctx["it"] == "triggerObject":
        if not _shape_ok("pump", "triggerObject", man, dsl):
            return Refused("trigger_target", "the pinned manifest has no triggered pump on the trigger object")
        return {"node": "pump", "power": int(m.group("p")), "toughness": int(m.group("t")),
                "duration": "untilEndOfTurn", "target": {"of": "permanent", "ref": "triggerObject"}}
    m = _GAINS.fullmatch(body)
    if m and ctx["it"] == "triggerObject":
        kws = grants._keyword_list(m.group("kw"), man, dsl)
        if kws is None:
            return None
        if not _shape_ok("grantKeyword", "triggerObject", man, dsl):
            return Refused("trigger_target", "the pinned manifest has no triggered grantKeyword on the trigger object")
        return grants._grant_effect(kws, "triggerObject")
    m = _PREDEFINED.fullmatch(body)
    if m:
        return _predefined_token(m, man, dsl)
    return _older(body, ctx, man, dsl)


_PREDEFINED = re.compile(rf"create (?P<n>{_N}) (?P<name>[A-Z][a-z]+) tokens?")


def _predefined_token(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    """"create two Treasure tokens" -> createToken `predefined` (a value of the manifest's createToken slot), as P035."""
    n = _num(m.group("n"))
    spec = man["v06"]["effects"]["createToken"]["slots"].get("predefined", {})
    if n is None or (n == 1) == m.group(0).endswith("tokens"):
        return None
    if m.group("name") not in spec.get("values", []) or not _since_ok(dsl, spec.get("since")):
        return Refused("token_effect", f"{m.group('name')} is not a predefined token of the pinned manifest")
    if not _shape_ok("createToken", "you", man, dsl):
        return Refused("token_effect", "the pinned manifest has no triggered createToken for the target `you`")
    return {"node": "createToken", "predefined": m.group("name"), "target": {"controller": "you", "of": "player"},
            "count": n}


def _older(body: str, ctx: dict, man: dict, dsl: str) -> dict | Refused | None:
    """The clauses the older trigger patterns read (`events._effect`): "its" and a computed amount only on a self trigger,
    a pump on `self` only where the subject is the card itself."""
    eff = events._effect(body, man, dsl, computed=ctx["self"], self_trigger=ctx["self"])
    if isinstance(eff, dict) and eff.get("node") == "pump" and not ctx["self"]:
        return None
    return eff


# ------------------------------------------------------------------------------------------------- P074
def _constraint_refusal(ability: dict, man: dict) -> Refused | None:
    for c in man["v06"].get("constraints", []):
        if c.get("scope") != "ability":
            continue
        every = all(_holds(x, ability) for x in c.get("if", []))
        violated = every if c.get("kind") == "forbids" else every and not all(_holds(x, ability) for x in c.get("then", []))
        if violated:
            return Refused("trigger_constraint", f"the ability breaks the manifest constraint {c.get('id')}")
    return None


def build_trigger(sentence: str, man: dict, dsl: str) -> dict | Refused | None:
    """P074: one triggered ability, or a `Refused`, or None when any word is unread. Every comma is tried as the end of
    the trigger phrase, left to right ("Whenever you cast an Aura, Equipment, or Vehicle spell, draw a card.")."""
    s = sentence.strip()
    if not s.endswith("."):
        s += "."
    refusal: Refused | None = None
    for i in [k for k, ch in enumerate(s) if ch == ","]:
        head, rest = s[:i], s[i + 2:-1]
        parsed = parse_head(head, man, dsl)
        if parsed is None:
            continue
        if isinstance(parsed, Refused):
            refusal = refusal or parsed
            continue
        trigger, ctx = parsed
        cond = None
        m = re.fullmatch(r"if (?P<c>[^,]+), (?P<body>.+)", rest)
        attached = None
        if m and dsl_at_least(dsl, "0.38"):
            from . import batch11
            attached = batch11.died_attached(m.group("c"), trigger)
        if attached is not None:
            trigger, rest = attached, m.group("body")
        elif m:
            cond = parse_condition(m.group("c"), man, dsl)
            if cond is None:
                continue
            if isinstance(cond, Refused):
                refusal = refusal or cond
                continue
            rest = m.group("body")
        from . import batch10
        named = batch10.trigger_effect(rest, man, dsl)              # 0.37: a named counter on ~
        eff = parse_effect(rest, ctx, man, dsl) if named is None else (named if isinstance(named, Refused) else named[0])
        effs: list | None = None if eff is None or isinstance(eff, Refused) else [eff]
        if eff is None:
            many = batch6.trigger_effects(rest, ctx, man, dsl)      # 0.35: destroy, zone returns, clauses in a row
            if isinstance(many, Refused):
                refusal = refusal or many
                continue
            effs = many
        if effs is None and not isinstance(eff, Refused):
            continue
        if isinstance(eff, Refused):
            refusal = refusal or eff
            continue
        if sum(isinstance(e.get("target"), dict) and e["target"].get("mode") == "target" for e in effs) > 1:
            # C8b ruling section 3: the manifest takes one chosen target per triggered list
            return Refused("trigger_one_target_two_effects", "one chosen target can't take two effects in a trigger")
        ability: dict = {"kind": "triggered", "trigger": trigger, "effects": effs}
        if cond is not None:
            ability["interveningIf"] = cond
        bad = _constraint_refusal(ability, man)
        if bad is not None:
            refusal = refusal or bad
            continue
        if ctx.get("selfOrAnother"):                   # resolved against the card's own types after parsing (batch5)
            ability["trigger"] = {**trigger, batch5.SELF_OR_ANOTHER: ctx["selfOrAnother"]}
        return ability
    return refusal


# ------------------------------------------------------------------------------------------------- P075
def build_enters_unless(m: re.Match, man: dict, dsl: str) -> dict | Refused | None:
    """P075: "This land enters tapped unless you control three or more other Mountains." -> the entry replacement with
    `unless` controls `atLeast` N (the manifest's `entryReplacements.unless` fields). "... unless you control a|an <noun>"
    (ruling 87975a7-compiler-only item 3) is the same replacement with `atLeast` 1 and the singular noun phrase."""
    if m.group("one") is not None:
        n, parsed = 1, cost_modifiers.parse_permanents(m.group("one"), man, plural=False)
    else:
        n, parsed = _num(m.group("n")), cost_modifiers.parse_permanents(m.group("np"), man, plural=True)
    if n is None or parsed is None or parsed[1]:
        return None
    sel = dict(parsed[0])
    er = man.get("entryReplacements", {})
    unless = er.get("unless", {})
    if "controls" not in unless.get("conditions", []) or sel.get("of") not in unless.get("selectorOf", []) \
            or any(f not in unless.get("selectorFields", []) for f in sel):
        return Refused("entry_unless", "the pinned manifest's entryReplacements.unless cannot say that selector")
    return {"kind": "replacement", "replaces": {"event": "entersBattlefield", "scope": "self"},
            "instead": {"node": "enterTapped"}, "duration": "indefinite",
            "unless": {"condition": "controls", "selector": sel, "atLeast": n}}


# ------------------------------------------------------------------------------------------------- dispatch
def read(sentence: str, dsl: str) -> tuple[str, dict] | None:
    """A sentence no older pattern read -> (pattern id, fragment), or None. Only at DSL 0.26 or later."""
    if not dsl_at_least(dsl, SINCE):
        return None
    man = events._manifest()
    s = sentence.strip()
    m = re.match(grants.STATIC_REGEX, s)
    if m:
        built = grants.build_static(m, man, dsl)
        if built is not None:
            return "P066_static_grants", (_missing(built, s) if isinstance(built, Refused) else {"abilities": built})
    m = re.match(ENTERS_UNLESS_REGEX, s, re.IGNORECASE)
    if m:
        built = build_enters_unless(m, man, dsl)
        if built is not None:
            return ENTERS_UNLESS_ID, (_missing(built, s) if isinstance(built, Refused) else {"ability": built})
    if re.match(TRIGGER_REGEX, s, re.IGNORECASE):
        built = build_trigger(s, man, dsl)
        if built is not None:
            return TRIGGER_ID, (_missing(built, s) if isinstance(built, Refused) else {"ability": built})
    return None


from . import batch5, batch6, batch8  # noqa: E402  (batch 5 hooks into the trigger reader above; it imports this module back)
