"""C9a (engine 0.3.57 and 0.3.58, DSL 0.40 and 0.41): equip and casting costs, triggers, targets and mass effects.

P137  [As long as you have an enduring story, ]you may pay {0} rather than pay the equip cost of the first equip
      ability you activate each turn|during each of your turns.                -> static `freeFirstEquip`
P138  During your turn, you may activate equip abilities any time you could cast an instant.
                                                                               -> static `equipAtInstantSpeed`
P139  Creatures you control get +N/+M for each Equipment attached to it.       -> static `modifyPT` of an `attachedTo` count
P140  [Metalcraft — ]Equipment you control have equip {0} as long as you control three or more artifacts.
                                                                               -> static `grantAbility` of the equip keyword
P141  If you control a commander, you may cast this spell without paying its mana cost. -> card field `alternativeCost`
P142  Myriad.                                                                  -> keyword ability `myriad`
P143  <costs>: Proliferate.                                                    -> activated `proliferate`
P144  <trigger>. This ability triggers only once each turn.                    -> `limit: oncePerTurn`
P145  triggered bodies: a "destroy all" group (and "gain 1 life for each permanent destroyed this way"), "for each
      opponent, tap up to one ...", "that player sacrifices a permanent of their choice", "exile equipped creature",
      "return that card to the battlefield under your control if it's a <Subtype> card", and Auron's counter and exile.
      Heads: "a source an opponent controls deals damage to you", "one or more <type> cards leave your graveyard".

Every whole shape (targets, effects) is copied from the manifest, never written here (C3).
"""

from __future__ import annotations

import copy
import re

from . import cost_modifiers
from .search import Refused
from .version import dsl_at_least

SINCE = "0.40"
ID = "P137_c9a"
TRIGGER_ID = "P145_c9a_trigger"
ALTERNATIVE_COST = "_alternativeCost"

_FREE_EQUIP = re.compile(
    r"(?P<story>As long as you have an enduring story, )?you may pay \{0\} rather than pay the equip cost of the first "
    r"equip ability you activate (?P<when>each turn|during each of your turns)\.", re.I)
_INSTANT_EQUIP = re.compile(r"During your turn, you may activate equip abilities any time you could cast an instant\.", re.I)
_PER_ATTACHED = re.compile(r"(?:Each creature you control gets|Creatures you control get) \+(?P<p>\d+)/\+(?P<t>\d+) "
                           r"for each Equipment attached to it\.", re.I)
_GRANT_EQUIP = re.compile(r"(?:Metalcraft — )?Equipment you control have equip (?P<cost>(?:\{[^}]+\})+) as long as you "
                          r"control (?P<n>two|three|four|five) or more artifacts\.", re.I)
_COMMANDER = re.compile(r"If you control a commander, you may cast this spell without paying its mana cost\.", re.I)
_OTHER_ALTERNATIVE = re.compile(r"you may cast (?:this spell|~) without paying its mana cost|rather than pay (?:this "
                                r"spell's|~'s) mana cost", re.I)
_MYRIAD = re.compile(r"Myriad\.?", re.I)
_PROLIFERATE = re.compile(r"(?P<costs>[^:\"]+): Proliferate\.")
_ONCE = "This ability triggers only once each turn."
_AURON = (re.compile(r"(?:[A-Z][A-Za-z ]+ — )?Whenever (?:~|this creature) attacks, put a \+1/\+1 counter on it\.", re.I),
          re.compile(r"When you do, exile target creature defending player controls with power less than (?:~'s|this "
                     r"creature's) power until (?:~|this creature) leaves the battlefield\.", re.I))
_DESTROY = re.compile(r"destroy all (?P<np>[^.]+?)(?P<gain>\. you gain 1 life for each permanent destroyed this way)?", re.I)
_PER_OPPONENT_TAP = re.compile(r"for each opponent, tap up to one target creature that player controls", re.I)
_SACRIFICE = re.compile(r"that player sacrifices a permanent of their choice", re.I)
_EXILE_HOST = re.compile(r"exile equipped creature", re.I)
_RETURN_DIED = re.compile(r"return that card to the battlefield under your control if it's an? (?P<sub>[A-Z][a-z]+) card")
_DAMAGE_HEAD = re.compile(r"Whenever a source an opponent controls deals damage to you")
_LEAVES_HEAD = re.compile(r"Whenever one or more (?:(?P<type>artifact|creature|enchantment|land|instant|sorcery) )?cards "
                          r"leave your graveyard", re.I)
_NUM = {"two": 2, "three": 3, "four": 4, "five": 5}
_GROUP_NOUN = re.compile(r"(?P<types>(?:artifacts|creatures|enchantments)(?: and (?:artifacts|creatures|enchantments))+)"
                         r"(?P<who> your opponents control| you control)?", re.I)


def _row(man: dict, dsl: str, key: str, construct: str) -> dict | Refused:
    spec = man["v06"].get(key)
    if not spec or not dsl_at_least(dsl, str(spec.get("since", "99"))):
        return Refused(construct, f"the pinned manifest has no {key} at this stamp")
    return spec


def _missing(sentence: str, construct: str, note: str) -> tuple[None, dict]:
    return None, {"missing_only": {"construct": construct, "oraclePhrase": sentence.strip(),
                                   "proposedNodeShape": {"note": note}}}


# ------------------------------------------------------------------------------------------------- statics and costs
def _equip_static(node: str, while_: dict | None, man: dict, dsl: str) -> tuple | None:
    spec = _row(man, dsl, "equipStatics", "equip_static")
    if isinstance(spec, Refused):
        return None
    w = "" if while_ is None else ",".join(f"{k}={while_[k]}" for k in sorted(while_))
    if w not in spec["whiles"].get(node, []):
        return None
    ability = {"kind": "static", "static": node, "players": spec["players"], "duration": spec["durations"][1 if w else 0]}
    if while_:
        ability["while"] = while_
    return ID, {"ability": ability}


def _per_attached(m: re.Match, man: dict, dsl: str) -> tuple | None:
    from . import batch10, grants
    if batch10._amount_ok(man, dsl, "attachedTo") is not None:
        return None
    affected = grants._affected("creatures you control", man)
    amount = {"kind": "attachedTo", "of": {"anySubtypes": ["Equipment"]}, "to": "affected"}
    pt = batch10._scaled(m, amount)
    if affected is None or pt is None:
        return None
    return ID, {"ability": batch10._static("modifyPT", affected, **pt)}


def _grant_equip(m: re.Match, man: dict, dsl: str) -> tuple | None:
    spec = man["v06"].get("grantedKeywordAbility", {})
    since = spec.get("keywordsSince", {}).get("equip")
    if "equip" not in spec.get("keywords", []) or not since or not dsl_at_least(dsl, since):
        return None
    ability = {"kind": "keyword", "keyword": "equip", "costs": [{"cost": "mana", "amount": m.group("cost").upper()}]}
    affected = {"of": "permanent", "mode": "each", "controller": "you", "subtypes": [spec["equipNeedsAffectedSubtype"]]}
    cond = {"condition": "controls", "selector": {"of": "permanent", "controller": "you", "types": ["Artifact"]},
            "atLeast": _NUM[m.group("n").lower()]}
    return ID, {"ability": {"kind": "static", "static": "grantAbility", "ability": ability, "affected": affected,
                            "duration": "asLongAs", "while": cond}}


def _proliferate(m: re.Match, man: dict, dsl: str) -> tuple | None:
    from . import batch6
    act = man["v06"]["abilityKinds"]["activated"]
    since = act.get("effectsSince", {}).get("proliferate")
    if "proliferate" not in act.get("effectsImplemented", []) or not since or not dsl_at_least(dsl, since):
        return None
    ability = batch6.build_activated(f"{m.group('costs')}: Draw a card.", man, dsl)
    if not isinstance(ability, dict):
        return None
    return batch6.ACTIVATED_ID, {"ability": dict(ability, effects=[{"node": "proliferate"}])}


def read_joined(sentence: str, man: dict, dsl: str) -> tuple[str | None, dict] | None:
    """One sentence (or a text `join` makes) of this batch, a named refusal, or None."""
    if not dsl_at_least(dsl, SINCE):
        return None
    s = " ".join(sentence.split())
    if m := _FREE_EQUIP.fullmatch(s):
        yours = m.group("when").lower() != "each turn"
        if m.group("story") and yours:
            return None
        while_ = {"condition": "enduringStory"} if m.group("story") else \
            {"condition": "turn", "whose": "you"} if yours else None
        return _equip_static("freeFirstEquip", while_, man, dsl)
    if _INSTANT_EQUIP.fullmatch(s):
        return _equip_static("equipAtInstantSpeed", {"condition": "turn", "whose": "you"}, man, dsl)
    if m := _PER_ATTACHED.fullmatch(s):
        return _per_attached(m, man, dsl)
    if m := _GRANT_EQUIP.fullmatch(s):
        return _grant_equip(m, man, dsl)
    if _COMMANDER.fullmatch(s):
        spec = _row(man, dsl, "alternativeCost", "alternative_cost")
        if isinstance(spec, Refused):
            return None
        return ID, {"ability": {ALTERNATIVE_COST: {"mana": spec["mana"], "if": dict(spec["if"])}}}
    if _OTHER_ALTERNATIVE.search(s):
        return _missing(s, "alternative_cost", "only \"if you control a commander\" is an alternative cost here")
    if _MYRIAD.fullmatch(s):
        since = man["v06"]["grantedKeywordAbility"].get("printedSince", {}).get("myriad")
        return (ID, {"ability": {"kind": "keyword", "keyword": "myriad"}}) if since and dsl_at_least(dsl, since) else None
    if m := _PROLIFERATE.fullmatch(s):
        return _proliferate(m, man, dsl)
    if re.search(r"\bproliferate\b", s, re.I):
        return _missing(s, "proliferate_place", "proliferate is an activated ability's effect only")
    built = _trigger(s, man, dsl)
    if built is not None:
        return built
    if re.search(r"\bdestroyed this way\b", s, re.I):
        return _missing(s, "destroyed_this_way", "read only for your life gain after a triggered \"destroy all\"")
    if re.search(r"\bfor each opponent\b.*\bup to one\b.*\btarget\b", s, re.I):
        return _missing(s, "per_opponent_target", "only \"tap up to one target creature\" per opponent is read")
    return None


def _trigger(s: str, man: dict, dsl: str) -> tuple[str | None, dict] | None:
    """A whole trigger of this batch."""
    from . import batch2
    if s.endswith(_ONCE):
        inner = batch2.build_trigger(s[: -len(_ONCE)].strip(), man, dsl)
        spec = _row(man, dsl, "triggerLimit", "trigger_limit")
        if not isinstance(inner, dict) or isinstance(spec, Refused):
            return None
        trig = inner["trigger"]
        if trig["on"] != spec["event"] or "orOn" in trig or trig.get("source", {}).get("of") != spec["sourceOf"]:
            return _missing(s, "trigger_limit", "once each turn is read only on a permanent entering")
        return TRIGGER_ID, {"ability": dict(inner, limit="oncePerTurn")}
    parts = [p.strip() for p in re.split(r"(?<=\.)\s+", s)]
    if len(parts) == 2 and _AURON[0].fullmatch(parts[0]) and _AURON[1].fullmatch(parts[1]):
        spec = _row(man, dsl, "counterThenExile", "counter_then_exile")
        if isinstance(spec, Refused):
            return None
        return TRIGGER_ID, {"ability": {"kind": "triggered", "trigger": copy.deepcopy(spec["trigger"]),
                                        "effects": copy.deepcopy(spec["effects"])}}
    if not re.match(r"(?:When|Whenever) ", s):
        return None
    if not re.search(r"destroy all |for each opponent, tap|that player sacrifices|exile equipped creature|"
                     r"return that card to the battlefield under your control|leave your graveyard", s):
        return None
    built = batch2.build_trigger(s, man, dsl)
    if isinstance(built, dict):
        return TRIGGER_ID, {"ability": built}
    return None


def join(marked: list[tuple[str, bool]], man: dict, dsl: str) -> list[tuple[str, bool]]:
    """A trigger and its second sentence as one text, when `_trigger` reads the pair whole."""
    if not dsl_at_least(dsl, SINCE):
        return marked
    out: list[tuple[str, bool]] = []
    i = 0
    while i < len(marked):
        s, bound = marked[i]
        if not bound and i + 1 < len(marked) and re.match(r"(?:[A-Z][A-Za-z ]+ — )?(?:When|Whenever) ", s.strip()):
            text = f"{s.strip()} {marked[i + 1][0].strip()}"
            got = _trigger(" ".join(text.split()), man, dsl)
            if got is not None and got[0] is not None:
                out.append((text, False))
                i += 2
                continue
        out.append((s, bound))
        i += 1
    return out


# ------------------------------------------------------------------------------------------------- trigger parts
def head(text: str, man: dict, dsl: str) -> tuple[dict, dict] | None:
    """(trigger, context) for a trigger phrase of this batch."""
    if not dsl_at_least(dsl, SINCE):
        return None
    if _DAMAGE_HEAD.fullmatch(text):
        spec = man["v06"].get("amountSource")
        if not spec or not man["v06"].get("playerSacrifice"):
            return None
        trigger = {"on": spec["event"], "source": {"of": spec["of"], "controller": "opponent"},
                   "recipient": {"of": "player", "controller": "you"}, "amountAtLeast": 1}
        return trigger, {"self": False, "it": None, "events": [spec["event"]]}
    if m := _LEAVES_HEAD.fullmatch(text):
        spec = _row(man, dsl, "leavesGraveyard", "leaves_graveyard")
        if isinstance(spec, Refused):
            return None
        source = {"of": spec["of"], "zone": spec["zone"], "controller": spec["controller"]}
        if m.group("type"):
            source["types"] = [m.group("type").capitalize()]
        return ({"on": spec["event"], "source": source, "oneOrMore": True},
                {"self": False, "it": None, "events": [spec["event"]]})
    return None


def _group(phrase: str, man: dict) -> dict | None:
    """The permanents of a "destroy all" -> the selector's filter fields."""
    other = phrase.lower().startswith("other ")
    if other:
        phrase = phrase[len("other "):]
    if m := _GROUP_NOUN.fullmatch(phrase):
        sel: dict = {"of": "permanent",
                     "anyTypes": [w[:-1].capitalize() for w in m.group("types").lower().split(" and ")]}
        if m.group("who"):
            sel["controller"] = "you" if m.group("who").strip() == "you control" else "opponent"
    else:
        parsed = cost_modifiers.parse_permanents(phrase, man, plural=True)
        if parsed is None:
            return None
        sel = dict(parsed[0])
    if other:
        sel["other"] = True
    return sel


def trigger_effect(body: str, ctx: dict, man: dict, dsl: str) -> list[dict] | Refused | None:
    """A whole triggered body of this batch -> its effects."""
    if not dsl_at_least(dsl, SINCE):
        return None
    b = body.strip().rstrip(".")
    events = ctx.get("events", [])
    if m := _DESTROY.fullmatch(b):
        spec = _row(man, dsl, "destroyGroup", "destroy_group")
        if isinstance(spec, Refused):
            return spec
        sel = _group(m.group("np"), man)
        if sel is None:
            return None
        target = {**sel, "mode": "each"}
        if not set(target) <= set(spec["fields"]):
            return Refused("destroy_group", "a filter past the manifest's destroyGroup fields")
        effects = [{"node": "destroy", "target": target}]
        if m.group("gain"):
            effects.append({"node": "gainLife", "amount": {"kind": spec["amount"]},
                            "target": {"controller": "you", "of": "player"}})
        return effects
    for regex, key in ((_PER_OPPONENT_TAP, "perOpponentTarget"), (_SACRIFICE, "playerSacrifice")):
        if regex.fullmatch(b):
            if key == "playerSacrifice" and events != ["dealsDamage"]:
                return Refused("player_sacrifice", '"that player" is read only for the damage source\'s controller')
            spec = _row(man, dsl, key, "per_opponent_target" if key == "perOpponentTarget" else "player_sacrifice")
            if isinstance(spec, Refused):
                return spec
            return [{"node": spec["node"], "target": copy.deepcopy(spec["target"])}]
    zr = man["v06"].get("zoneReturns", {})
    if _EXILE_HOST.fullmatch(b) and "exileHost" in zr and events == ["dies"] and ctx.get("self"):
        return [copy.deepcopy(zr["exileHost"]["effect"])]
    if (m := _RETURN_DIED.fullmatch(b)) and "diedCardToBattlefield" in zr and events == ["dies"]:
        row = zr["diedCardToBattlefield"]
        if m.group("sub") not in man["v06"]["subtypes"]:
            return None
        return [{"node": row["node"], "destination": row["destination"], "under": row["under"],
                 "target": {**row["target"], row["targetAlso"]: [m.group("sub")]}}]
    return None
