"""The card list for a Perchance translation batch: the cards of the user's decks
that still need a translation, the ones the pinned manifest can express first.

    python tools/perchance_batch.py                      # -> output/v06/batch-01-cards.txt
    python tools/perchance_batch.py --limit 40 --out output/v06/batch-02-cards.txt

The rows are exactly what ``intake-queue`` writes (one JSON object per line), so
the file is pasted after ``docs/PERCHANCE_JOB.md``. Basic lands and cards with no
oracle text left after reminder text is dropped are never listed.

Ranking. A line of a card is *covered* when it is a keyword line, or when its
effect, cost, trigger event and target are all things the manifest says the
engine implements for that kind of ability (``v06.abilityKinds``,
``v06.triggerShapes``, ``v06.activatedTargets``, ``spellTriples``,
``triggerEvents``, ``costs``, ``keywords``): what the engine supports is read
from the manifest only (C3). The tool itself only knows how a handful of oracle
phrasings map to those entries, so a card it calls uncovered may still be
expressible. This is a heuristic for picking a useful first batch; intake is the
judge. A card whose type line has a word the manifest does not list (an Artifact, a Snow land, an
unknown subtype) covers nothing. Cards whose every line is covered come first, varied by the kinds of
ability they use, then the rest, closest to covered first. Offline (C1).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mtg_compiler import intake_v06 as iv  # noqa: E402
from mtg_compiler import plurals  # noqa: E402
from mtg_compiler.corpus import is_basic  # noqa: E402
from mtg_compiler.oracle_v06 import type_set_refusal  # noqa: E402
from mtg_compiler.decks import load_decks  # noqa: E402
from mtg_compiler.roundtrip_v06 import Vocabulary, _is_keyword_line, oracle_clean  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402

LIMIT = 40
_N = r"(?:a|an|one|two|three|four|\d+)"
_TARGET = {"any target": "targetAny", "target creature": "targetCreature", "target player": "targetPlayer",
           "target opponent": "targetOpponent", "each opponent": "eachOpponent", "each player": "eachPlayer",
           "you": "you"}
_TARGET_RX = "|".join(sorted(map(re.escape, _TARGET), key=len, reverse=True))
_SELF = {"~": "self", "target creature": "targetCreature"}


def _add_mana(s: str, manifest: dict) -> bool:
    """"Add {C}{C}" (one colour, ``amount``) or "Add {R} or {G}" (``orColors``) when the manifest's
    addMana slots carry them. Two different colours at once ("Add {R}{G}") fit no slot."""
    slots = manifest["v06"]["effects"]["addMana"]["slots"]
    colors = {c.lower() for c in slots["color"]["values"]}
    m = re.fullmatch(r"add ((?:\{[wubrgc]\})+)", s)
    if m:
        syms = re.findall(r"\{(.)\}", m.group(1))
        return len(set(syms)) == 1 and syms[0] in colors and (len(syms) == 1 or "amount" in slots)
    m = re.fullmatch(r"add (\{[wubrgc]\}(?: or \{[wubrgc]\})+)", s)
    if m:
        syms = re.findall(r"\{(.)\}", m.group(1))
        return "orColors" in slots and set(syms) <= colors
    # "Add one mana of any color": `orColors` = the five colours (not {C}), when the slot lists all five.
    # "of any type", "of any one color" and "in your commander's color identity" are other shapes.
    if s == "add one mana of any color":
        return "orColors" in slots and set("wubrg") <= {c.lower() for c in slots["orColors"].get("values", [])}
    return False


def _sacrifice_self(cost: str, implemented: set[str], manifest: dict) -> bool:
    """"Sacrifice ~" as an activated cost ("this <type>" is already "~" after `oracle_clean`): the manifest lists the
    `sacrifice` cost for activated abilities (`costsImplemented`) and its selector scope includes
    `self` (`costs.kinds.sacrifice.objectScope`). "Sacrifice a creature" has no listed selector."""
    kind = manifest["v06"]["costs"]["kinds"].get("sacrifice")
    if "sacrifice" not in implemented or not kind:
        return False
    if "self" not in kind.get("objectScope", []) or "activated" not in kind.get("positions", []):
        return False
    return cost == "sacrifice ~"


def cost_ok(cost: str, ak: dict, manifest: dict) -> bool:
    """One comma-separated cost token of an activated ability, as the manifest can express it."""
    implemented = set(ak["costsImplemented"])
    if cost == "{t}":
        return "tap" in implemented
    if re.fullmatch(r"(?:\{[0-9wubrgcx]\})+", cost):
        return "mana" in implemented
    m = re.fullmatch(r"pay (\d+) life", cost)
    if m:
        return _pay_life(int(m.group(1)), implemented, manifest)
    return _sacrifice_self(cost, implemented, manifest)


def _pay_life(n: int, implemented: set[str], manifest: dict) -> bool:
    """"Pay N life" as an activated cost: the manifest lists `payLife` for activated abilities
    (`costsImplemented`, `costs.kinds.payLife.positions`) and its `amount` is an int with a minimum
    (`costs.kinds.payLife.params.amount`). "Pay X life" and "pay half your life" do not match."""
    kind = manifest["v06"]["costs"]["kinds"].get("payLife")
    if "payLife" not in implemented or not kind or "activated" not in kind.get("positions", []):
        return False
    amount = kind.get("params", {}).get("amount", {})
    return amount.get("type") == "int" and n >= amount.get("min", 0)


def _effect(s: str, manifest: dict) -> tuple[str, str] | None:
    """(node, target word) for one oracle sentence (lower-case, no final period), or None."""
    keywords = set(manifest["keywords"])
    m = re.fullmatch(rf"(?:you )?draws? {_N} cards?", s)
    if m:
        return "draw", "you"
    m = re.fullmatch(rf"~ deals \d+ damage to ({_TARGET_RX})", s)
    if m:
        return "damage", _TARGET[m.group(1)]
    if s == "destroy target creature":
        return "destroy", "targetCreature"
    if s == "destroy all creatures":
        return "destroyAll", "eachCreature"
    if re.fullmatch(r"you gain \d+ life", s):
        return "gainLife", "you"
    m = re.fullmatch(rf"({_TARGET_RX}) loses? \d+ life", s)
    if m:
        return "loseLife", _TARGET[m.group(1)]
    if s == "counter target spell":
        return "counter", "targetSpell"
    if _token(s, manifest):
        return "createToken", "you"
    if _add_mana(s, manifest):
        return "addMana", "you"
    m = re.fullmatch(r"(~|target creature) gets? [+-]\d+/[+-]\d+ until end of turn", s)
    if m:
        return "pump", _SELF[m.group(1)]
    m = re.fullmatch(r"(~|target creature) gains? ([a-z' ]+?) until end of turn", s)
    if m and all(k.replace(" ", "_") in keywords for k in re.split(r", | and ", m.group(2))):
        return "grantKeyword", _SELF[m.group(1)]
    if re.fullmatch(rf"put {_N} \+1/\+1 counters? on target creature", s):
        return "addCounters", "targetCreature"
    if s == "gain control of target creature":
        return "gainControl", "targetCreature"
    return None


def _token(s: str, manifest: dict) -> bool:
    """``create <count> <P>/<T> <subtypes> creature token(s) [with <keywords>]``, and nothing the
    token shape cannot carry: no colour, no X, no named or quoted abilities. Subtypes come from
    ``v06.subtypes`` and keywords from the createToken ``keywords`` slot."""
    m = re.fullmatch(rf"create {_N} \d+/\d+ ([a-z]+(?: [a-z]+)*) creature tokens?(?: with ([a-z]+(?:(?:, | and |, and )[a-z]+)*))?", s)
    if not m:
        return False
    known = set(manifest["v06"]["subtypes"])
    slots = manifest["v06"]["effects"]["createToken"]["slots"]
    allowed = set(slots.get("keywords", {}).get("values", []))
    return (all(w.capitalize() in known for w in m.group(1).split())
            and (m.group(2) is None
                 or all(k in allowed for k in re.split(r", and |, | and ", m.group(2)))))


def _effects(rest: str, manifest: dict) -> list[tuple[str, str]] | None:
    out = []
    for sent in re.split(r"\.\s+", rest.strip().rstrip(".")):
        e = _effect(sent.strip(), manifest)
        if e is None:
            return None
        out.append(e)
    return out


def _max_effects(ak: dict) -> int:
    return ak.get("implementedEffectsMax", ak.get("implementedEffects", 0))


# Engine 0.3.8 (E2): "whenever ~ enters or attacks" is two abilities, and "deals combat damage to a player/an opponent"
# is `dealsDamage` with `combat` (and `recipient`). The self forms are not watchers: the source is `{self: true}`.
_TRIGGER = re.compile(r"(?:when|whenever) (?:~|this permanent) "
                      r"(enters(?: the battlefield)? or attacks|enters(?: the battlefield)?|dies|attacks"
                      r"|deals combat damage(?: to (?:a player|an opponent))?), (.+)")
_RECIPIENT = {"a player": {"of": "player"}, "an opponent": {"controller": "opponent", "of": "player"}}


def _events(ev: str) -> list[dict]:
    """The trigger conditions one self-trigger phrase makes: [{on, combat?, recipient?}], one per ability."""
    if ev.endswith(" or attacks"):
        return [{"on": "entersBattlefield"}, {"on": "attacks"}]
    if ev.startswith("deals combat damage"):
        rec = ev.partition(" to ")[2]
        return [{"on": "dealsDamage", "combat": True, **({"recipient": _RECIPIENT[rec]} if rec else {})}]
    return [{"on": "entersBattlefield" if ev.startswith("enters") else ev}]


def trigger_missing(conds: list[dict], manifest: dict) -> list[str]:
    """What the manifest lacks to say these trigger conditions (empty = it can): each `on` in `triggerEvents`;
    for combat damage the trigger fields `combat` and `recipient` and the `damageRecipient` word whose
    selector is the recipient (a recipient that no word spells is Unimplemented, so it cannot be said)."""
    v06 = manifest["v06"]
    trig = v06["abilityKinds"]["triggered"]["fields"]["trigger"]["fields"]
    words = [json.loads(j) for j in v06["selector"]["shorthands"].get("damageRecipient", {}).values()]
    missing: list[str] = []
    for c in conds:
        if c["on"] not in manifest["triggerEvents"]:
            missing.append(c["on"])
        if c.get("combat") and "combat" not in trig:
            missing.append("combat")
        if "recipient" in c and ("recipient" not in trig or c["recipient"] not in words):
            missing.append("recipient")
    return sorted(set(missing))


def self_trigger(low: str) -> dict | None:
    """{"conds": [...], "rest": text} for "whenever ~ <event>, <effects>", else None."""
    m = _TRIGGER.fullmatch(low)
    return {"conds": _events(m.group(1)), "rest": m.group(2)} if m else None


# Engine 0.3.7 (E1) / 0.3.8 (E2) watcher triggers: another permanent, or the equipped creature, dies / enters /
# leaves / attacks / deals combat damage. The grammar is only the words the manifest can say
# (`v06.watcherSource`); everything else is a plain unparsed trigger.
_WATCH_ONE = re.compile(r"(?:when|whenever) (another|an?) (nontoken )?(legendary )?([a-z]+)( you control| an opponent controls)?"
                        r"(?: with ([a-z ]+?))? (dies|enters(?: the battlefield)?|leaves the battlefield|attacks"
                        r"|deals combat damage(?: to (?:a player|an opponent))?), (.+)")
_WATCH_MANY = re.compile(r"(?:when|whenever) one or more (other )?(nontoken )?(legendary )?([a-z]+)( you control| an opponent controls)?"
                         r"(?: with ([a-z ]+?))? (die|enter(?: the battlefield)?|leave the battlefield|attack"
                         r"|deal combat damage(?: to (?:a player|an opponent))?), (.+)")
_WATCH_HOST = re.compile(r"(?:when|whenever) equipped creature (dies|attacks|deals combat damage(?: to (?:a player|an opponent))?), (.+)")
_WATCH_EVENT = {"die": "dies", "dies": "dies", "enter": "entersBattlefield", "enters": "entersBattlefield",
                "leave": "leavesBattlefield", "leaves": "leavesBattlefield", "attack": "attacks", "attacks": "attacks",
                "deal": "dealsDamage", "deals": "dealsDamage"}


def _singular(noun: str) -> list[str]:
    """Candidate singulars of a plural noun: creatures, Dwarves, Wolves, Faeries..."""
    out = [noun[:-1]] if noun.endswith("s") else []
    if noun.endswith("es"):
        out.append(noun[:-2])                          # Nautiluses, Foxes
    if noun.endswith("ves"):
        out += [noun[:-3] + "f", noun[:-3] + "fe"]
    if noun.endswith("ies"):
        out.append(noun[:-3] + "y")
    return out


def _watcher(low: str, manifest: dict) -> dict | None:
    """Parse "whenever [another|one or more [other]] [nontoken] [legendary] <noun> [you control|an opponent controls]
    <event>, <effects>" or "whenever equipped creature <event>, <effects>" into the selector parts it needs, or
    None. The noun is a `selector.types` value (plural: its plural) or a known subtype (`v06.subtypes`); nothing
    is checked about the engine here (see `watcher_ok`)."""
    v06 = manifest["v06"]
    types = {t.lower(): t for t in v06["selector"]["fields"]["types"].get("values", [])}
    subs = {t.lower(): t for t in v06.get("subtypes", [])}
    w = {"subject": "watch", "oneOrMore": False, "other": False, "nontoken": False, "controller": None, "type": None,
         "subtype": None, "supertype": None, "keyword": None, "combat": False, "recipient": None}
    h = _WATCH_HOST.fullmatch(low)
    if h:
        ev, rest = h.groups()
        w["subject"] = "host"
    else:
        m = _WATCH_ONE.fullmatch(low)
        if m:
            art, nt, leg, noun, ctl, kw, ev, rest = m.groups()
            w["other"] = art == "another"
            nouns = [noun]
        else:
            m = _WATCH_MANY.fullmatch(low)
            if not m:
                return None
            oth, nt, leg, noun, ctl, kw, ev, rest = m.groups()
            w["oneOrMore"], w["other"] = True, bool(oth)
            nouns = _singular(noun)
        hit = next((n for n in nouns if n in types or n in subs), None) if not w["oneOrMore"] else None
        if w["oneOrMore"]:
            # plural noun: a type's plural is "+s"; a subtype's is only the table's spelling. A subtype the table
            # cannot spell is still recognised (so watcher_ok can name it), but a wrong plural ("Dwarfs") is not.
            rev = {p.lower(): sname for sname, p in plurals.build_table(v06.get("subtypes", [])).items()}
            hit = next((n for n in nouns if n in types), None)
            sub = rev.get(noun) or next((subs[n] for n in nouns if n in subs and plurals.plural_of(subs[n]) is None), None)
            if hit is None and sub is not None:
                w["type"], w["subtype"] = None, sub
                hit = ""
        if hit is None:
            return None
        if not w["oneOrMore"]:
            w["type"], w["subtype"] = (types[hit], None) if hit in types else (None, subs[hit])
        elif hit:
            w["type"], w["subtype"] = types[hit], None
        w["nontoken"], w["supertype"] = bool(nt), "Legendary" if leg else None
        w["controller"] = {" you control": "you", " an opponent controls": "opponent"}.get(ctl)
        w["keyword"] = kw
    w["you"] = w["controller"] == "you"
    w["event"] = _WATCH_EVENT[ev.split(" ")[0]]
    if w["event"] == "dealsDamage":
        w["combat"] = True
        rec = ev.partition(" to ")[2]
        w["recipient"] = _RECIPIENT[rec] if rec else None
    w["rest"] = rest
    return w


def watcher_ok(w: dict, manifest: dict) -> list[str]:
    """What the manifest lacks for this watcher selector (empty = it can be said): the key
    `v06.watcherSource` (its `of`, `events`, `fields`), every selector field used at position
    `triggerSource` and the value used, the trigger event, `trigger.oneOrMore` for "one or more", and for
    combat damage `trigger.combat` and the `recipient` word."""
    v06 = manifest["v06"]
    ws = v06.get("watcherSource")
    if not ws:
        return ["watcherSource"]
    sel = v06["selector"]["fields"]
    trig = v06["abilityKinds"]["triggered"]["fields"]["trigger"]["fields"]
    missing = []
    if w["event"] not in ws.get("events", []) or w["event"] not in manifest["triggerEvents"]:
        missing.append(w["event"])
    if ws.get("of") not in sel.get("of", {}).get("values", []):
        missing.append("watcherSource")
    used = {"of"} | ({"types"} if w["type"] else set()) | ({"subtypes"} if w["subtype"] else set()) \
        | ({"supertypes"} if w["supertype"] else set()) | ({"other"} if w["other"] else set()) \
        | ({"token"} if w["nontoken"] else set()) | ({"controller"} if w["controller"] else set()) \
        | ({"relation"} if w["subject"] == "host" else set()) | ({"keyword"} if w["keyword"] else set())
    for f in sorted(used):
        if f not in ws.get("fields", []) or "triggerSource" not in sel.get(f, {}).get("positions", []):
            missing.append(f"watcher {f}")
    if w["type"] and w["type"] not in sel.get("types", {}).get("values", []):
        missing.append("watcher types")
    if w["subtype"] and w["subtype"] not in v06.get("subtypes", []):
        missing.append("watcher subtypes")
    if w["supertype"] and w["supertype"] not in sel.get("supertypes", {}).get("values", []):
        missing.append("watcher supertypes")
    if w["controller"] and w["controller"] not in sel.get("controller", {}).get("values", []):
        missing.append("watcher controller")
    if w["subject"] == "host" and "host" not in sel.get("relation", {}).get("values", []):
        missing.append("watcher relation")
    if w["oneOrMore"] and "oneOrMore" not in trig:
        missing.append("oneOrMore")
    if w["oneOrMore"] and w["subtype"] and plurals.plural_of(w["subtype"]) is None:
        missing.append("watcher subtypes plural")      # the table cannot spell it: never guessed (mtg_compiler.plurals)
    cond = {"on": w["event"], **({"combat": True} if w["combat"] else {}),
            **({"recipient": w["recipient"]} if w["recipient"] else {})}
    missing += [k for k in trigger_missing([cond], manifest) if k not in missing and k != w["event"]]
    return missing


def _triggered_effects_ok(rest: str, event: str, manifest: dict) -> bool:
    v06 = manifest["v06"]
    tk = v06["abilityKinds"]["triggered"]
    effs = _effects(rest, manifest)
    shapes = v06["triggerShapes"]
    return bool(event in manifest["triggerEvents"] and effs and len(effs) <= _max_effects(tk)
                and all(n in tk["effectsImplemented"] and t in shapes.get(n, []) for n, t in effs))


_UPKEEP = re.compile(r"at the beginning of (your upkeep|(?:your|each) end step), (.+)")
_EVENT = {"dies": "dies", "attacks": "attacks", "your upkeep": "upkeep"}


_EQUIP = re.compile(r"equip ((?:\{[0-9wubrgc]\})+)")


def _keyword_ability(low: str, manifest: dict) -> bool:
    """`equip {cost}` as the keyword ability (engine 0.3.5): the manifest lists the keyword under
    `abilityKinds.keyword.fields.keyword.implemented` and a mana cost among that kind's cost kinds.
    Other equip forms (`equip Dwarf {1}`, `equip - discard a card`) are not matched."""
    kw = manifest["v06"]["abilityKinds"].get("keyword")
    if not kw or not _EQUIP.fullmatch(low):
        return False
    return ("equip" in kw["fields"]["keyword"].get("implemented", []) and "mana" in kw.get("costsImplemented", [])
            and kw.get("implementedCostsMax", kw.get("implementedCosts", 0)) >= 1)


def _host_word(manifest: dict) -> str | None:
    """The `staticAffected` shorthand word whose selector is the host (`relation: host`), if any."""
    words = manifest["v06"]["selector"]["shorthands"].get("staticAffected", {})
    return next((w for w, sel in sorted(words.items()) if json.loads(sel).get("relation") == "host"), None)


def _host_static(node: str, manifest: dict) -> bool:
    """The engine implements `affected: host` on this static node (`staticNodes.<node>.hostAffected`)
    and the manifest has the word for it."""
    v06 = manifest["v06"]
    return (node in v06["abilityKinds"]["static"]["fields"]["static"]["implemented"]
            and v06["staticNodes"].get(node, {}).get("hostAffected") is True and _host_word(manifest) is not None)


def _keyword_words(vocab: Vocabulary) -> set[str]:
    return {k.replace("cant_", "can't ").replace("_", " ") for k in vocab.keywords}


def _line_kind(line: str, spell: bool, manifest: dict, vocab: Vocabulary) -> str | None:
    """The kind of ability a covered line is ("keyword", "spell", "triggered", "activated",
    "static"), or None when the manifest cannot be shown to express it."""
    kws = set(manifest["keywords"])
    v06 = manifest["v06"]
    kinds = v06["abilityKinds"]
    low = line.strip().rstrip(".").lower()
    if _is_keyword_line(line, vocab):
        return "keyword"
    w = _watcher(low, manifest)
    if w:
        return "triggered" if not watcher_ok(w, manifest) and _triggered_effects_ok(w["rest"], w["event"], manifest) else None
    st_ = self_trigger(low)
    if st_:
        return "triggered" if not trigger_missing(st_["conds"], manifest) and all(
            _triggered_effects_ok(st_["rest"], c["on"], manifest) for c in st_["conds"]) else None
    m = _UPKEEP.fullmatch(low)
    if m:
        event = _EVENT.get(m.group(1), "endStep")
        return "triggered" if _triggered_effects_ok(m.group(2), event, manifest) else None
    if ":" in low:
        cost, eff = low.split(":", 1)
        ak = kinds["activated"]
        toks = [c.strip() for c in cost.split(",")]
        if not all(cost_ok(c, ak, manifest) for c in toks):
            return None
        effs = _effects(eff, manifest)
        if not effs or len(effs) > _max_effects(ak):
            return None
        if sum(t.startswith("target") for _, t in effs) > ak.get("maxTargetedEffects", len(effs)):
            return None
        at = v06["activatedTargets"]
        if all(n in ak["effectsImplemented"] and t in at.get(n, []) for n, t in effs):
            return "activated"
        return None
    if _keyword_ability(low, manifest):
        return "keyword"
    st = kinds["static"]["fields"]["static"]["implemented"]
    # Engine 0.3.5 (AE): "equipped creature ..." is a static whose `affected` has `relation: host`,
    # implemented only for the nodes the manifest marks `staticNodes.<node>.hostAffected`.
    m = re.fullmatch(r"equipped creature gets [+-]\d+/[+-]\d+", low)
    if m and _host_static("modifyPT", manifest):
        return "static"
    m = re.fullmatch(r"equipped creature has ([a-z' ]+)", low)
    if m and _host_static("grantKeyword", manifest):
        words = _keyword_words(vocab)
        if all(p in words for p in m.group(1).split(" and ")):
            return "static"
    m = re.fullmatch(r"other creatures you control get [+-]\d+/[+-]\d+", low)
    if m and "modifyPT" in st and "otherCreaturesYouControl" in manifest["staticTargets"]:
        return "static"
    m = re.fullmatch(r"creatures you control have ([a-z' ]+)", low)
    if (m and "grantKeyword" in st and "creaturesYouControl" in manifest["staticTargets"]
            and m.group(1).replace(" ", "_") in kws):
        return "static"
    return None


def _spell_ok(lines: list[str], manifest: dict) -> bool:
    """One spell ability: the effects of all its lines together fit the manifest's spell limit."""
    sk = manifest["v06"]["abilityKinds"]["spell"]
    triples = {(t["node"], t["target"]) for t in manifest["spellTriples"]}
    effs: list[tuple[str, str]] = []
    for ln in lines:
        e = _effects(ln.strip().rstrip(".").lower(), manifest)
        if e is None:
            return False
        effs += e
    return bool(effs) and len(effs) <= _max_effects(sk) and all(
        n in sk["effectsImplemented"] and (n, t) in triples for n, t in effs)


def _lines(text: str, name: str, manifest: dict, vocab: Vocabulary, type_line: str = "") -> list[str]:
    return [ln.strip() for ln in oracle_clean(text, name, vocab.normalize, type_line).split("\n") if ln.strip()]


def types_ok(type_line: str, manifest: dict) -> bool:
    """Every word of the type line is one the manifest lists: card types (``cardTypes``) and
    supertypes (``supertypes``) before the dash, subtypes (``v06.subtypes``, after
    ``v06.subtypeNormalize``) after it. A card with any other word, such as Artifact or Snow,
    cannot be loaded, whatever its text says. Mirrors the oracle: the card types form a set the
    manifest loads (``type_set_refusal``: one type, or since 0.3.33 any ``v06.cardTypeSets.combinable``
    set), and an Enchantment with a ``v06.unimplementedSubtypes`` subtype is blocked."""
    if " // " in type_line:
        return False                      # faces: not a single-face card
    left, dash, right = type_line.partition(" — ")
    words = left.split()
    card_types, supertypes = set(manifest["cardTypes"]), set(manifest["supertypes"])
    if not any(w in card_types for w in words) or any(w not in card_types | supertypes for w in words):
        return False
    if type_set_refusal([w for w in words if w in card_types], manifest["v06"]) is not None:
        return False                      # the oracle's type-set rule
    if not dash:
        return True
    for a, b in manifest["v06"].get("subtypeNormalize", {}).items():
        right = right.replace(a, b)
    known = set(manifest["v06"]["subtypes"])
    sub = right.split()
    reach = [True] + [False] * len(sub)            # reach[i]: sub[:i] splits into known subtypes
    for i in range(1, len(sub) + 1):
        reach[i] = any(reach[j] and " ".join(sub[j:i]) in known for j in range(max(0, i - 4), i))
    if not (bool(sub) and reach[-1]):
        return False
    if "Enchantment" in words:             # 0.3.6: Aura, Saga, ... are listed subtypes the engine cannot load yet
        unimpl = set(manifest["v06"].get("unimplementedSubtypes", manifest.get("unimplementedSubtypes", [])))
        if unimpl & set(sub) or any(u in right for u in unimpl if " " in u):
            return False
    return True


def _analyse(text: str, name: str, type_line: str, manifest: dict) -> list[str | None]:
    vocab = Vocabulary(manifest)
    spell = any(t in type_line.lower() for t in ("instant", "sorcery"))
    lines = _lines(text, name, manifest, vocab, type_line)
    if not types_ok(type_line, manifest):
        return [None] * len(lines)
    kinds = [_line_kind(ln, spell, manifest, vocab) for ln in lines]
    if spell:
        rest = [i for i, k in enumerate(kinds) if k is None]
        if rest and _spell_ok([lines[i] for i in rest], manifest):
            for i in rest:
                kinds[i] = "spell"
    return kinds


def coverage(text: str, name: str, type_line: str, manifest: dict) -> tuple[int, int]:
    """(covered lines, lines) of the oracle text once reminder text is dropped."""
    kinds = _analyse(text, name, type_line, manifest)
    return sum(k is not None for k in kinds), len(kinds)


def kinds_of(text: str, name: str, type_line: str, manifest: dict) -> frozenset[str]:
    return frozenset(k for k in _analyse(text, name, type_line, manifest) if k)


def select(decks_dir, oracle_paths, manifest: dict, store_dir, overrides_dir, limit: int = LIMIT,
           exclude=(), covered_only: bool = False) -> list[dict]:
    """``exclude``: card names or oracle ids to leave out (the accepted cards of earlier batches).
    An entry that is neither a card of the decks nor an oracle id is an error, so a typo cannot
    silently leave a card in. ``covered_only``: only cards the manifest expresses in full; the list
    is then shorter than ``limit`` rather than padded with partly covered cards."""
    names = {n for d in load_decks(decks_dir) for n in d.names}
    known_ids = set(iv.load_oracle_index([str(p) for p in oracle_paths]))
    unknown = [e for e in exclude if e not in names and e not in known_ids]
    if unknown:
        raise SystemExit("--exclude names no card of the decks or oracle id: " + ", ".join(map(repr, unknown)))
    skip = set(exclude)
    full: dict[tuple, list[dict]] = {}
    rest: list[tuple[float, str, str, dict]] = []
    for r in iv.build_queue([str(p) for p in oracle_paths], store_dir, overrides_dir):
        if r["name"] not in names or is_basic(r["name"]) or r["name"] in skip or r["oracleId"] in skip:
            continue
        kinds = _analyse(r["oracleText"], r["name"], r["typeLine"], manifest)
        if not kinds:
            continue
        done = sum(k is not None for k in kinds)
        if done == len(kinds):
            full.setdefault(tuple(sorted(set(kinds))), []).append(r)
        else:
            rest.append(((len(kinds) - done) / len(kinds), r["name"], r["oracleId"], r))
    # Fully covered cards, one from each kind-of-ability group in turn so the list is varied.
    groups = [sorted(rs, key=lambda r: (r["name"], r["oracleId"])) for _, rs in sorted(full.items())]
    out: list[dict] = []
    for depth in range(max((len(g) for g in groups), default=0)):
        out += [g[depth] for g in groups if len(g) > depth]
    if not covered_only:
        out += [r for *_, r in sorted(rest, key=lambda t: t[:3])]
    return out[:limit]


def paste_text(job_doc: str, card_lines: str) -> str:
    """The one message the user pastes: the job doc without its HTML steps comment, with the card
    list straight after the final ``## CARD LIST`` line."""
    if not job_doc.endswith("\n## CARD LIST\n"):
        raise ValueError("the job doc must end with the line '## CARD LIST'")
    return re.sub(r"<!--.*?-->\n\n?", "", job_doc, count=1, flags=re.S) + card_lines


def write(rows: list[dict], out) -> None:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n" for r in rows),
                   encoding="utf-8", newline="\n")


def build_arg_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--decks", default="data/decks", help="the decks whose cards are listed")
    ap.add_argument("--oracle", nargs="+", default=["data/oracle/corpus-oracle.json", "data/oracle/slow-samurai-oracle.json"])
    ap.add_argument("--capabilities", default=f"capabilities-{ENGINE_VERSION}.json")
    ap.add_argument("--store", default="output/v06/store")
    ap.add_argument("--overrides", default="overrides")
    ap.add_argument("--limit", type=int, default=LIMIT)
    ap.add_argument("--exclude", nargs="+", default=[], metavar="NAME_OR_ID",
                    help="cards to leave out, e.g. the accepted cards of earlier batches")
    ap.add_argument("--covered-only", action="store_true",
                    help="list only cards the manifest expresses in full (may give fewer than --limit)")
    ap.add_argument("--paste", metavar="FILE",
                    help="also write the paste file: docs/PERCHANCE_JOB.md without its steps comment + the list")
    ap.add_argument("--out", default="output/v06/batch-01-cards.txt")
    return ap


def main(argv=None) -> int:
    args = build_arg_parser().parse_args(argv)
    manifest = json.loads(Path(args.capabilities).read_text(encoding="utf-8"))
    rows = select(args.decks, args.oracle, manifest, args.store, args.overrides, args.limit, args.exclude,
                  args.covered_only)
    write(rows, args.out)
    if args.paste:
        job = Path(__file__).resolve().parent.parent / "docs" / "PERCHANCE_JOB.md"
        Path(args.paste).parent.mkdir(parents=True, exist_ok=True)
        Path(args.paste).write_text(paste_text(job.read_text(encoding="utf-8"),
                                               Path(args.out).read_text(encoding="utf-8")), encoding="utf-8")
    full = sum(coverage(r["oracleText"], r["name"], r["typeLine"], manifest)[0]
               == coverage(r["oracleText"], r["name"], r["typeLine"], manifest)[1] for r in rows)
    print(f"{len(rows)} cards ({full} fully expressible by the manifest, excluded {len(args.exclude)}) -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
