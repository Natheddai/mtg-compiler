"""An ability or spell no other reader read whole, taken apart: trigger (with its "if"), cost (with its limits) or spell,
then the effects in printed order (608.2c). Each part goes to the reader that knows it, in whatever place that reader was
written for, and the parts are joined. It runs only on a card the other readers left unread (`patterns.parse_text`), so it
changes no card they read. It refuses what is not certain (C4): any word left over, a pronoun that could mean two objects,
a second target, a keyword before a dash. Whether the engine takes the joined ability is `ManifestOracle`'s question.
"""

from __future__ import annotations

import copy
import json
import re

from . import batch2, batch3, batch4, chosen_costs, dice, events, mana_timing, object_phrases, optional, trigger_heads  # noqa: F401  (batch2 first: the batches import each other)
from .search import Refused
from .version import dsl_at_least

SINCE = "0.49"

# 207.2c: ability words, which add no rule. 207.2d: flavor words, each printed on its own card. Any other word before a
# dash may be a keyword that adds a rule (Boast 702.142a, Exhaust 702.177a, Forecast 702.57a) and is refused.
ABILITY_WORDS = (
    "Adamant", "Addendum", "Alliance", "Battalion", "Bloodrush", "Celebration", "Channel", "Chroma", "Cohort",
    "Constellation", "Converge", "Council's dilemma", "Coven", "Delirium", "Descend 4", "Descend 8", "Domain", "Eerie",
    "Eminence", "Enrage", "Fateful hour", "Fathomless descent", "Ferocious", "Flurry", "Formidable", "Grandeur", "Hellbent",
    "Heroic", "Imprint", "Inspired", "Join forces", "Kinship", "Landfall", "Lieutenant", "Magecraft", "Metalcraft",
    "Morbid", "Pack tactics", "Paradox", "Parley", "Radiance", "Raid", "Rally", "Renew", "Revolt", "Secret council",
    "Spell mastery", "Strive", "Survival", "Sweep", "Tempting offer", "Threshold", "Undergrowth", "Valiant", "Void",
    "Will of the council")
FLAVOR_WORDS = ("Stunning Strike", "Sleight of Hand", "Smear Campaign", "Psychic Blades", "Blood Drain", "Chapter Master",
                "Gathered Swarm", "Seismic Takedown", "Combat Inspiration", "Lord of Chaos", "Leap of Faith", "Web Support",
                "Unquestionable Wisdom", "Hunt for Heresy", "Devastating Charge", "Protector")
_FLAVOR = re.compile(rf"(?:{'|'.join(map(re.escape, FLAVOR_WORDS))}) — (?=\S)")

# Any other name in front of "When", "Whenever" or "At" is a flavor word or a newer ability word: a word that adds a rule stands
# before a cost ("Exhaust — {3}:"), or is one of these, each a condition the sentence after it doesn't repeat.
# A chapter number, an anchor word after a bullet and "∞" are no names.
RULE_WORDS = ("Max speed", "Solved", "Boast", "Exhaust", "Power-up", "Forecast", "Visit")
_NAMED = re.compile(r"(?P<name>[A-Z][^\W\d_]*[a-z][^—:•|+∞\"{\d]{0,38}?) — (?=(?:When|Whenever|At)\b)")

_SELF = re.compile(r"(?:\bthis (?:creature|artifact|enchantment|land|Aura|Equipment|Vehicle|token|spell|permanent)\b|~)(?!')")
_PRONOUN = re.compile(r"\b(?:it|its|itself|that|those|they|them|their|he|she|his|her|him|this way|the token|the card)\b", re.I)
_PRONOUN_OK = re.compile(r"\b(?:its owner's|their owners?'?s?'?|of their choice)\b")
_YOU_VERBS = r"(?:gain|lose|draw|discard|scry|create|put|sacrifice)"
_KW = "|".join(sorted(object_phrases.FILTER_KEYWORDS, key=len, reverse=True))
_KWS = rf"(?:{_KW})(?:(?:, and |, | and )(?:{_KW}))*"
_NUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
        "nine": 9, "ten": 10}
_EOT = {"duration": "untilEndOfTurn"}
# 111.10: a predefined token is the artifact the rules describe; the engine has a name for Treasure alone, so the ability
# is written out. 701.16a: to investigate is to create a Clue token.
_YOU = {"controller": "you", "of": "player"}
_PAY_2, _THIS_TOKEN = {"cost": "mana", "amount": "{2}"}, {"cost": "sacrifice", "selector": {"self": True}}
_TOKEN_ABILITIES = {
    "Clue": {"kind": "activated", "costs": [_PAY_2, _THIS_TOKEN], "effects": [{"node": "draw", "count": 1, "target": _YOU}]},
    "Food": {"kind": "activated", "costs": [_PAY_2, {"cost": "tap"}, _THIS_TOKEN],
             "effects": [{"node": "gainLife", "amount": 3, "target": _YOU}]}}
_HOST = {"of": "permanent", "relation": "host"}
_TRIGGER_OBJECT = {"of": "permanent", "ref": "triggerObject"}
_HOST_ACTS = re.compile(r"Whenever (?:enchanted|equipped) creature (?:attacks|blocks|becomes blocked|blocks or becomes blocked|becomes tapped)")
# 605.1b: mana from one of these triggers uses the stack; a trigger on tapping for mana would be a mana ability.
_MANA_EVENTS = ("entersBattlefield", "dies", "attacks", "beginningOfCombat", "upkeep", "firstMainPhase")
_MOVED = re.compile(rf"return (?P<hand>.+) to its owner's hand|exile (?P<exile>.+?)(?P<until> until {_SELF.pattern} leaves the battlefield)?",
                    re.I)
_CANT = {"block": "cant_block", "be blocked": "cant_be_blocked", "attack": "cant_attack"}


def unlabelled(line: str) -> str:
    """The line without the flavor word, or the ability word this module has no list entry for, in front of it."""
    m = _FLAVOR.match(line) or _NAMED.match(line)
    return line if m is None or m.groupdict().get("name") in ABILITY_WORDS + RULE_WORDS else line[m.end():]


def _number(word: str) -> int | None:
    return _NUM.get(word.lower()) or (int(word) if word.isdigit() and int(word) else None)


class _Reader:
    def __init__(self, dsl: str, inner):
        self.dsl, self.inner, self.man = dsl, inner, events._manifest()
        self.asks_once = dsl_at_least(dsl, "0.51") and bool(self.man["v06"].get("composedEffects", {}).get("sameTarget"))

    # ---------------------------------------------------------------- parts other readers know
    def _whole(self, text: str) -> tuple[list[dict], dict | None] | None:
        """`text` read in full by the other readers -> (abilities, spell)."""
        abilities, spell, modes, residue, missing = self.inner(text, self.dsl)
        return None if residue or missing or modes is not None else (abilities, spell)

    def _one(self, text: str, kind: str) -> dict | None:
        got = self._whole(text)
        if got is None or got[1] is not None or len(got[0]) != 1 or got[0][0].get("kind") != kind \
                or "effects" not in got[0][0] or "modes" in got[0][0]:
            return None
        return copy.deepcopy(got[0][0])

    def head(self, head: str, condition: str, tail: str) -> dict | None:
        """"Whenever ..., [if ..., ]" -> the triggered ability without its effects, read with an effect every reader knows.
        An "if" clause has to change the ability: it is checked twice (603.4) and never dropped. An Aura's host is the same
        relation as an Equipment's, whose triggers the readers know (`auras.wrong_host` checks the Aura)."""
        if re.search(r"\benchanted creature\b", head):
            return None if "equipped" in head else self.head(head.replace("enchanted creature", "equipped creature"), condition, tail)
        for known in ("draw a card.", "you gain 3 life.", "put a +1/+1 counter on ~."):
            if self._one(f"{head}, {known}{tail}", "triggered") is None:
                head = _SELF.sub("~", head)
            plain = self._one(f"{head}, {known}{tail}", "triggered")
            if plain is None or len(plain["effects"]) != 1:
                continue
            if tail:
                without = self._one(f"{head}, {known}", "triggered")
                if without is None or without == plain:
                    continue
            if condition:
                full = self._one(f"{head}, {condition}, {known}{tail}", "triggered")
                if full is None or full["effects"] != plain["effects"] or full == plain:
                    continue
                plain = full
            plain.pop("effects")
            return plain
        return self._new_head(head, condition, tail)

    def _new_head(self, head: str, condition: str, tail: str) -> dict | None:
        """A phrase of `trigger_heads`. Its "if" clause is the one the readers know at the beginning of an upkeep, and may
        not speak of the trigger's own object."""
        trigger = None if tail else trigger_heads.read(head, self.man)
        if trigger is None:
            return None
        ability = {"kind": "triggered", "trigger": trigger}
        if condition:
            known = None if _PRONOUN.search(condition) else self.head("At the beginning of your upkeep", condition, "")
            if known is None or set(known) != {"kind", "trigger", "interveningIf"}:
                return None
            ability["interveningIf"] = known["interveningIf"]
        return ability

    def cost(self, costs: str) -> dict | None:
        """The cost list -> the activated ability without its effects: the costs the readers know, and those of
        `chosen_costs` put back in their places."""
        known = self._known_cost(costs)
        if known is not None:
            return known
        mine, rest = chosen_costs.split(costs, self.man)
        if not mine:
            return None
        host = self._known_cost(", ".join(rest)) if rest else {"kind": "activated", "costs": []}
        if host is None or set(host) != {"kind", "costs"} or len(host["costs"]) != len(rest):
            return None
        for i, c in mine:
            host["costs"].insert(i, c)
        return host if len({c["cost"] for c in host["costs"]}) == len(host["costs"]) else None      # no cost kind twice

    def _known_cost(self, costs: str) -> dict | None:
        for known in ("Draw a card.", "You gain 3 life.", "~ gets +1/+1 until end of turn."):
            got = self._one(f"{costs}: {known}", "activated") or self._one(f"{_SELF.sub('~', costs)}: {known}", "activated")
            if got is not None and len(got["effects"]) == 1 and got.get("costs"):
                got.pop("effects")
                return got
        return None

    def known_effects(self, text: str) -> list[dict] | None:
        """An effect some reader knows as a spell, on an entering creature or on "{T}:" -> its effects. A pronoun is only
        read where it can mean nothing but the one target named before it."""
        clean = _PRONOUN_OK.sub("", text)
        pronoun = _PRONOUN.search(clean)
        capital = text[:1].upper() + text[1:]
        # "~ deals ..." means the source in every place; any other word for the source means another object in a spell.
        as_spell = re.sub(rf"^{_SELF.pattern} (?=deals )", "", text)
        if not _SELF.search(as_spell) and (not pronoun or "target" in clean[: pronoun.start()].lower()):
            got = self._whole(capital if as_spell == text else "~ " + as_spell)
            if got is not None and got[1] is not None and not got[0] and set(got[1]) <= {"targets", "effects"}:
                return copy.deepcopy(got[1]["effects"])
        if pronoun:
            return None
        said = text[:1].lower() + text[1:]
        got = self._one(f"When ~ enters, {said}", "triggered")
        if got is not None and got.get("trigger") == {"on": "entersBattlefield", "source": {"self": True}} \
                and set(got) == {"kind", "trigger", "effects"}:
            return got["effects"]
        got = self._one("{T}: " + capital, "activated")
        if got is not None and set(got) == {"kind", "costs", "effects"} and got["costs"] == [{"cost": "tap"}]:
            return got["effects"]
        return None

    # ---------------------------------------------------------------- effects
    def _subject(self, text: str, ctx: dict, prev: list[dict]) -> dict | None:
        """The object an effect acts on: the source, the trigger's object, the one target before, or a phrase."""
        text = text.strip()
        low = text.lower()
        if _SELF.fullmatch(text[:1].lower() + text[1:]):                                     # "This creature" opens a sentence
            return None if ctx["place"] == "spell" else {"self": True}
        if low in ("it", "that creature", "that permanent"):
            before = _target_of(prev)
            if before is not None:
                # The same target again. One described by its power or state may no longer fit after the first effect; from
                # 0.51 the engine doesn't ask again (608.2c, `composedEffects.sameTarget`).
                changed = set(before) & {"stats", "state", "anyKeywords", "notKeywords", "anyOf"} and not self.asks_once
                return None if changed or before.get("of") != "permanent" else before
            named = [t for e in prev for t in [e.get("target")] if t in ({"self": True}, _TRIGGER_OBJECT)]
            if low == "it" and {"self": True} in named:
                # "Put a +1/+1 counter on this creature. It gains flying": the source, not the land that entered.
                return None if _TRIGGER_OBJECT in named else {"self": True}
            if low != "it" and ctx["it"] == {"self": True}:
                return None
            return ctx["it"]
        if low in ("he", "she"):                # only a card's own name is spoken of so, and no target may stand before it
            own = ctx["it"] == {"self": True} or any(e.get("target") == {"self": True} for e in prev)
            return {"self": True} if own and _target_of(prev) is None and ctx["place"] != "spell" else None
        got = object_phrases.objects(text, self.man)
        if got is None or (got.get("other") and not _other_is_source(got, ctx)) or (got["mode"] == "target" and _target_of(prev)):
            return None
        return got

    def _grants(self, words: str, target: dict) -> dict | None:
        keys = [object_phrases.FILTER_KEYWORDS[k] for k in re.split(r", and |, | and ", words)]
        if len(set(keys)) != len(keys):
            return None
        key = {"keyword": keys[0]} if len(keys) == 1 else {"keywords": keys}
        return {"node": "grantKeyword", **key, "target": copy.deepcopy(target), **_EOT}

    def clause(self, text: str, ctx: dict, prev: list[dict]) -> list[dict] | None:
        """One effect clause without its period."""
        text = text.strip()
        if any(e["node"] == "createToken" for e in prev) and _PRONOUN.search(_PRONOUN_OK.sub("", text)):
            return None           # "Create a Fractal token. Put three +1/+1 counters on it": the token, which no target names
        may = re.match(r"you may (?=\S)", text, re.I)
        if may:
            if ctx["place"] == "spell":
                return None
            got = self.clause(text[may.end():], ctx, prev)
            if got is None or any(e.get("optional") for e in got):
                return None
            made = optional.make_optional({"ability": {"kind": ctx["place"], "effects": got}}, self.man, self.dsl)
            return None if isinstance(made, Refused) else made["ability"]["effects"]
        return self._own(text, ctx, prev) or self._it_deals(text, ctx, prev) or self._elsewhere(text, ctx, prev)

    def _it_deals(self, text: str, ctx: dict, prev: list[dict]) -> list[dict] | None:
        """"Whenever enchanted creature attacks, it deals 2 damage to any target": the creature deals it, not the Aura
        (119.3a), so the effect of "~ deals ..." names the trigger's object as its source."""
        if prev or not ctx.get("doer") or not re.match(r"it deals ", text, re.I) or _PRONOUN.search(text[3:]):
            return None
        said = "~ " + text[3:]
        got = self._own(said, {**ctx, "it": None}, prev) or self.known_effects(said + ".")
        if got is None or len(got) != 1 or got[0]["node"] != "damage" or "source" in got[0]:
            return None
        return [{**got[0], "source": dict(_TRIGGER_OBJECT)}]

    def _elsewhere(self, text: str, ctx: dict, prev: list[dict]) -> list[dict] | None:
        if re.search(r"\bother\b|\banother\b", text, re.I) and not ctx["another"]:
            return None
        if ctx["place"] == "spell" and _SELF.search(text):
            return None
        if "target" in text.lower() and _target_of(prev):
            return None
        said = text
        if ctx["it"] == {"self": True} and not _target_of(prev):
            said = re.sub(r"^it (?=deals )|(?<= on )it$", lambda m: "~ " if m[0] != "it" else "~", text, flags=re.I)
        if prev and re.search(_PRONOUN, _PRONOUN_OK.sub("", said)):
            return None
        got = self.known_effects(said + ".")
        if got is None or dice.has_roll([{"effects": got}]):
            return None
        return got

    def _own(self, text: str, ctx: dict, prev: list[dict]) -> list[dict] | None:
        """The effect families this module joins with any described object or player."""
        m = re.fullmatch(r"enchanted creature gets (?P<p>[+-]\d+)/(?P<t>[+-]\d+) until end of turn", text, re.I)
        if m:
            return [{"node": "pump", "power": int(m["p"]), "toughness": int(m["t"]), "target": dict(_HOST), **_EOT}] \
                if ctx["place"] == "activated" else None
        m = re.fullmatch(rf"(?P<np>.+?) gets? (?P<p>[+-]\d+)/(?P<t>[+-]\d+)(?: and gains? (?P<k>{_KWS}))? until end of turn", text)
        if m:
            target = self._subject(m["np"], ctx, prev)
            if target is None or (m["k"] and not self.asks_once and _refilters(target)):
                return None
            gains = self._grants(m["k"], target) if m["k"] else None
            if m["k"] and gains is None:
                return None
            out = [{"node": "pump", "power": int(m["p"]), "toughness": int(m["t"]), "target": target, **_EOT}]
            return out + ([gains] if gains else [])
        m = re.fullmatch(rf"(?P<np>.+?) gains? (?P<k>{_KWS}) until end of turn", text)
        if m:
            target = self._subject(m["np"], ctx, prev)
            gains = target and self._grants(m["k"], target)
            return gains and [gains]
        m = re.fullmatch(r"(?P<np>.+?) can't (?P<w>block|be blocked|attack) this turn", text)
        if m:
            target = self._subject(m["np"], ctx, prev)
            return target and [{"node": "grantKeyword", "keyword": _CANT[m["w"]], "target": target, **_EOT}]
        m = re.fullmatch(r"(?P<who>.+?) deals (?P<n>[1-9]\d*) damage to (?P<to>.+)", text)
        if m:
            source = _SELF.fullmatch(m["who"]) or (m["who"].lower() == "it" and ctx["it"] == {"self": True}
                                                   and not _target_of(prev))
            if not source:
                return None
            if m["to"] in ("it", "that creature"):
                target = self._subject(m["to"], ctx, prev) if ctx["it"] != {"self": True} else None
            else:
                target = object_phrases.damage_recipient(m["to"], self.man)
                if target and ((target.get("other") and not ctx["another"])
                               or (target.get("mode") == "target" and _target_of(prev))):
                    return None
            return target and [{"node": "damage", "amount": int(m["n"]), "target": target}]
        m = re.fullmatch(r"(?P<who>.+?) (?P<v>gains?|loses?|draws?|discards?) (?P<n>\w+) (?P<what>life|cards?)", text, re.I)
        if not m:
            bare = re.fullmatch(r"(?P<v>gain|lose|draw|discard) (?P<n>\w+) (?P<what>life|cards?)", text, re.I)
            m = bare if bare and bare["v"].lower() in ("draw", "discard") else None
        if m:
            who = object_phrases.player(m.groupdict().get("who") or "you")
            n, verb = _number(m["n"]), m["v"].lower().rstrip("s")
            if who is None or n is None or (verb in ("gain", "lose")) != (m["what"] == "life") \
                    or (who.get("mode") == "target" and _target_of(prev)):
                return None
            node = {"gain": "gainLife", "lose": "loseLife"}.get(verb, verb)
            return [{"node": node, ("amount" if m["what"] == "life" else "count"): n, "target": who}]
        m = re.fullmatch(r"put (?P<n>\w+) \+1/\+1 counters? on (?P<np>.+)", text, re.I)
        if m and _number(m["n"]):
            target = self._subject(m["np"], ctx, prev)
            return target and [{"node": "addCounters", "kind": "p1p1", "count": _number(m["n"]), "target": target}]
        m = re.fullmatch(r"(?P<v>tap|untap|destroy) (?P<np>.+)", text, re.I)
        if m:
            target = self._subject(m["np"], ctx, prev)
            if target is None:
                return None
            node = m["v"].lower()
            if node == "destroy" and target.get("mode") == "each":
                node = "destroyAll"
            return [{"node": node, "target": target}]
        m = _MOVED.fullmatch(text)
        if m and not re.search(r"\bcards?\b", text, re.I):       # a card is in no battlefield; "graveyard" no phrase reads
            target = self._subject(m["hand"] or m["exile"], ctx, prev)
            if target and (target.get("mode") == "target" or m["hand"] and target == {"self": True}):
                return [{"node": "moveZone", "destination": "hand" if m["hand"] else "exile", "target": target,
                         **({"until": "sourceLeaves"} if m["until"] else {})}]
            return None
        made = self._token(text) or self._mana(text, ctx)
        if made:
            return made
        m = re.fullmatch(r"return (?P<np>target .+) from your graveyard to (?P<to>your hand|the battlefield)", text, re.I)
        if m and not _target_of(prev):
            target = object_phrases.graveyard_card(m["np"], self.man)
            return target and [{"node": "moveZone", "destination": "hand" if m["to"] == "your hand" else "battlefield",
                                "target": target}]
        # Only an Equipment: engine 0.3.96 takes "attach this Aura to that creature" and leaves the Aura where it is.
        if re.fullmatch(r"attach this Equipment to (?:it|that creature)", text, re.I) and ctx["it"] == _TRIGGER_OBJECT and not prev:
            return [{"node": "attach", "attachment": {"self": True}, "to": dict(_TRIGGER_OBJECT)}]
        m = re.fullmatch(r"attach (?:" + _SELF.pattern + r"|it) to (?P<np>target .+ you control)", text, re.I)
        if m and ctx["place"] != "spell" and not _target_of(prev) and (_SELF.search(text) or ctx["it"] == {"self": True}):
            target = object_phrases.objects(m["np"], self.man)
            return target and [{"node": "attach", "attachment": {"self": True}, "to": target}]
        if re.fullmatch(r"sacrifice (?:it|" + _SELF.pattern + ")", text, re.I) and ctx["place"] != "spell" \
                and not _target_of(prev) and (text[-3:] != " it" or ctx["it"] == {"self": True}):
            return [{"node": "sacrifice", "target": {"self": True}}]
        return None

    def _token(self, text: str) -> list[dict] | None:
        """"Investigate", "create two Food tokens" -> the token with its ability written out. "Create a tapped <token>": the
        token the readers know, entering tapped."""
        m = re.fullmatch(r"create (a|an|two|three) tapped ([^\"]+ creature tokens?)", text, re.I)
        if m:
            got = self.known_effects(f"create {m[1]} {m[2]}.")
            return [{**got[0], "tapped": True}] if got and len(got) == 1 and got[0]["node"] == "createToken" \
                and "tapped" not in got[0] else None
        m = re.fullmatch(r"investigate|create (?:an? (?P<one>Clue|Food) token|(?P<n>two|three) (?P<more>Clue|Food) tokens)", text, re.I)
        if m is None:
            return None
        name = (m["one"] or m["more"] or "Clue").title()
        return [{"node": "createToken", "name": name, "types": ["Artifact"], "subtypes": [name], "target": dict(_YOU),
                 **({"count": _number(m["n"])} if m["n"] else {}), "abilities": [copy.deepcopy(_TOKEN_ABILITIES[name])]}]

    def _mana(self, text: str, ctx: dict) -> list[dict] | None:
        """"Add {C}{C}{C}" behind a cost -> one `addMana` for each colour, two at most, in printed order. In a trigger that
        uses the stack (`_MANA_EVENTS`), one colour."""
        m = re.fullmatch(r"add ((?:\{[WUBRGC]\})+)", text, re.I)
        symbols = re.findall(r"[WUBRGC]", m[1]) if m and (ctx["place"] == "activated" or ctx.get("mana")) else []
        colours = list(dict.fromkeys(symbols))
        if not 1 <= len(colours) <= (2 if ctx["place"] == "activated" else 1):
            return None
        return [{"node": "addMana", "color": c, **({"amount": symbols.count(c)} if symbols.count(c) > 1 else {}),
                 "target": dict(_YOU)} for c in colours]

    def _joined(self, text: str, ctx: dict, prev: list[dict]) -> list[dict] | None:
        """"A, then B" and "A and B", each part read alone. "You may A and B" and "you may A, then B" are one choice over
        two effects, and are refused."""
        got = self.clause(text, ctx, prev)
        if got is not None:
            return got
        if re.match(r"you may\b", text, re.I) or text.count('"'):
            return None
        for m in re.finditer(r", then | and ", text):
            first, second = text[: m.start()], text[m.end():]
            if re.match(r"you may\b|if\b|when\b|for each\b", second, re.I):
                continue
            subject = re.match(r"you (?=\w)", first, re.I)
            dealt = re.match(rf"({_SELF.pattern} deals) [1-9]\d* damage to ", first, re.I)
            if dealt and re.match(r"[1-9]\d* damage to ", second):          # "4 damage to any target and 2 damage to you"
                second = f"{dealt[1]} {second}"
            elif re.match(rf"{_YOU_VERBS}\b", second) and subject:
                second = "you " + second if re.match(r"(?:gain|lose|draw|discard)\b", second) else second
            elif re.match(r"(?:gains?|loses?)\b", second):
                continue
            a = self.clause(first, ctx, prev)
            if a is None or (_split_target(a) and not re.match(r", then", m[0]) and not dealt and not _own_subject(second)):
                continue
            gone = a == [{"node": "sacrifice", "target": {"self": True}}]      # "sacrifice ~ and it deals ...": it is ~
            b = self._joined(second, {**ctx, "it": {"self": True}} if gone else ctx, prev + a)
            if b is not None:
                return a + b
        return None

    def effects(self, body: str, ctx: dict) -> list[dict] | None:
        """All the sentences of an ability or spell, in printed order. One target word at most (601.2c: each picks its own)."""
        if len(re.findall(r"\btargets?\b", body, re.I)) > 1 or '"' in body or "•" in body:
            return None
        whole = self._elsewhere(body.rstrip("."), ctx, [])
        out: list[dict] = []
        if whole is not None and "you may" not in body.lower():
            return whole
        may = False
        for sentence in re.split(r"(?<=\.)\s+", body.strip()):
            s = sentence.strip().rstrip(".")
            if not s or may and re.match(r"(?:if|when) you do\b", s, re.I) or re.match(
                    r"(?:if|when|whenever|until|then|for each|instead|activate|spend|this ability|otherwise|at)\b", s, re.I):
                return None
            got = self._joined(s, ctx, out)
            if got is None:
                return None
            may = may or any(e.get("optional") for e in got)
            out += got
        return out or None

    # ---------------------------------------------------------------- one line
    def line(self, line: str) -> dict | None:
        """A line that is a triggered or activated ability -> the joined ability."""
        label = re.match(r"([^—:\"{]{1,40}) — (?=\S)", line)
        if label:
            if label[1] not in ABILITY_WORDS + FLAVOR_WORDS:
                return None
            line = line[label.end():]
        if re.match(r"(?:When|Whenever|At)\b", line):
            return self._triggered(line)
        return self._activated(line, label[1] if label else "")

    def _triggered(self, line: str) -> dict | None:
        tail = ""
        m = re.search(r" This ability triggers only once each turn\.$", line)
        if m:
            tail, line = m[0], line[: m.start()]
        for m in re.finditer(r", ", line):
            head, rest, condition = line[: m.start()], line[m.end():], ""
            if rest.startswith("if "):
                cut = rest.find(", ")
                if cut < 0:
                    return None
                condition, rest = rest[:cut], rest[cut + 2:]
            ability = self.head(head, condition, tail)
            if ability is None:
                continue
            trigger = ability.get("trigger", {})
            alone = trigger.get("source") == {"self": True}
            several = "_selfOrAnother" in trigger or " or another " in head
            named = trigger.get("on") in self.man["v06"]["eventReferences"]["objectEvents"] and not several \
                and not alone and trigger.get("source", {}).get("of") == "permanent" and "orOn" not in trigger \
                and not re.search(r"\b(?:one or more|two or more)\b", head) and trigger["on"] in ("entersBattlefield", "attacks")
            named = named or _HOST_ACTS.fullmatch(head) and trigger.get("source") == _HOST
            phase = "source" not in trigger or re.match(r"At the beginning\b", head)
            lands = trigger.get("on") == "entersBattlefield" and trigger.get("source", {}).get("types") == ["Land"]
            ctx = {"place": "triggered", "another": bool(alone or phase or trigger.get("on") == "castSpell"),
                   "land": lands and "orOn" not in trigger,
                   "it": {"self": True} if alone and not re.search(r" to an? | by an? ", head) else
                   dict(_TRIGGER_OBJECT) if named else None,
                   # "~ or another Hero enters, it deals ...": the one that entered
                   "doer": bool(named) or several and trigger.get("on") == "entersBattlefield" and "orOn" not in trigger,
                   "mana": trigger.get("on") in _MANA_EVENTS and "orOn" not in trigger}
            effects = self.effects(rest, ctx)
            return None if effects is None else {**ability, "effects": effects}
        return None

    def _activated(self, line: str, label: str) -> dict | None:
        m = re.match(r"([^:\"]+): (.+)$", line)
        if not m or not re.search(r"\{|\b(?:Sacrifice|Discard|Pay|Exile|Tap|Untap|Remove|Return)\b", m[1]):
            return None
        costs, body = m[1], m[2]
        host = self.cost(costs)
        if host is None or label == "Channel" and host.get("zone") != "hand":
            return None
        limits = []
        while True:
            last = re.search(r"(?:^|(?<=\. ))(Activate only [^.]*\.)\s*$", body)
            if not last:
                break
            limits.insert(0, last[1])
            body = body[: last.start()].strip()
        if not body:
            return None
        # "It" is the source only when the cost names no other object ("Sacrifice this artifact: It deals ...").
        others = re.sub(r"\{[^}]*\}|" + _SELF.pattern + r"|\b(?:Sacrifice|Pay|\d+|life|Remove|counters?|from|Discard|Exile|card)\b",
                        "", costs)
        only = (_SELF.search(costs) or "Discard this card" in costs) and not re.search(r"\b(?:an?other|creature|artifact|land|permanent)\b", others)
        only = only and not chosen_costs.takes_an_object(host["costs"])
        effects = self.effects(body, {"place": "activated", "another": True, "it": {"self": True} if only else None})
        if effects is None:
            return None
        ability = {**host, "effects": effects}
        for limit in [x for y in limits for x in _limits(y)]:
            more = self._limit(limit, ability)
            if more is None:
                return None
            ability = {**ability, **more}
        return ability

    def _limit(self, sentence: str, host: dict) -> dict | None:
        fields = mana_timing.restriction_fields(sentence)
        if fields is not None:
            return fields if mana_timing.restriction_refusal(host, fields, self.man, self.dsl) is None else None
        for reader in (batch3, batch4):
            got = reader.follow(sentence, host, self.dsl)
            if got is not None:
                return None if isinstance(got, Refused) else got
        return None

    def spell(self, text: str) -> dict | None:
        effects = self.effects(text, {"place": "spell", "another": False, "it": None})
        if effects is None:
            return None
        return {"targets": self.target_word(effects), "effects": effects}

    def target_word(self, effects: list[dict]) -> str:
        """The spell's `targets` word: the manifest's word for that selector, else its word for the kind of object."""
        target = _target_of(effects)
        if target is None:
            return "none"
        words = {w: json.loads(x) for w, x in self.man["v06"]["selector"]["shorthands"]["target"].items()}
        for size in (len(target), 0):
            for word, sel in sorted(words.items(), key=lambda kv: (-len(kv[1]), kv[0])):
                if sel.get("mode") == "target" and (sel == target if size else all(target.get(k) == v for k, v in sel.items())):
                    return word
        return "targetCardInGraveyard" if target.get("of") == "card" else "targetAny"


def _target_of(effects: list[dict]) -> dict | None:
    for e in effects:
        t = e.get("target")
        if isinstance(t, str) and t.startswith("target") and t != "targetController":
            words = events._manifest()["v06"]["selector"]["shorthands"]["target"]
            return json.loads(words[t]) if t in words else {"of": "unknown"}
        for v in (t, e.get("to")):
            if isinstance(v, dict) and v.get("mode") == "target":
                return v
    return None


def _limits(sentence: str) -> list[str]:
    """"Activate only if ... and only once each turn." is two limits; every other sentence is one."""
    m = re.fullmatch(r"(Activate only if .+) and only once each turn\.", sentence)
    return [m[1] + ".", "Activate only once each turn."] if m else [sentence]


def _refilters(target: dict) -> bool:
    """A description the first effect can change, so that the second would ask it of a changed object."""
    return any(set(t) & {"stats", "anyKeywords", "notKeywords"} for t in (target, *target.get("anyOf", [])))


def _split_target(effects: list[dict]) -> bool:
    return _target_of(effects) is not None


def _other_is_source(sel: dict, ctx: dict) -> bool:
    """"Another" and "other" mean other than the source. Where the trigger names an object too, it could mean that one, unless
    a land entered and the phrase is about creatures ("Landfall — ... another target creature you control")."""
    return ctx["another"] or bool(ctx.get("land")) and sel.get("types") == ["Creature"]


def _own_subject(text: str) -> bool:
    """The part after "and" says who does it, or is an order to you: it does not go on about the target."""
    return bool(re.match(r"(?:you|each|target|it|~|this|scry|draw|create|put|creatures|sacrifice|tap|untap)\b", text, re.I))


def _torn(line: str, got: tuple | None) -> bool:
    """A triggered or activated ability whose later sentence was read as a spell of its own: "When ~ enters, <A>. You gain
    1 life." is one ability (603.1, 602.1)."""
    return got is not None and got[1] is not None and bool(got[0]) \
        and bool(re.match(r"(?:[^—:\"{]{1,40} — )?(?:(?:When|Whenever|At)\b|[^\"]+: )", line))


def torn(text: str, dsl: str, inner) -> bool:
    """Some line of the text was torn into an ability and a spell."""
    if not dsl_at_least(dsl, SINCE):
        return False
    reader = _Reader(dsl, inner)
    return any(_torn(x, reader._whole(x)) for x in text.split("\n") if ". " in x)


def read(text: str, dsl: str, inner) -> tuple[list[dict], dict | None] | None:
    """The whole text of a card the other readers left unread -> (abilities, spell), or None. `inner(text, dsl)` is their
    reading of a text."""
    if not dsl_at_least(dsl, SINCE) or "•" in text:
        return None
    reader = _Reader(dsl, inner)
    printed = [x.strip() for x in text.split("\n") if x.strip()]
    lines = [unlabelled(x) for x in printed]
    alone = [None if _torn(x, got) else got for x in lines for got in [reader._whole(x)]]
    spells = [i for i, got in enumerate(alone) if got is not None and got[1] is not None]
    joined: dict[int, dict] = {}
    unread = []
    for i, got in enumerate(alone):
        if got is None:
            ability = reader.line(lines[i])
            if ability is not None:
                joined[i] = ability
            elif re.match(r"(?:When|Whenever|At)\b", lines[i]) or ":" in lines[i] or " — " in lines[i]:
                return None
            else:
                unread.append(i)
    spell, taken = None, set()
    if unread or len(spells) > 1:
        taken = set(unread) | set(spells)
        spell = reader.spell(" ".join(lines[i] for i in sorted(taken)))
        if spell is None:
            return None
    if not joined and spell is None and lines == printed:
        return None
    rest = [i for i in range(len(lines)) if i not in joined and i not in taken]
    other = reader._whole("\n".join(lines[i] for i in rest)) if rest else ([], None)
    if other is None or (spell is not None and other[1] is not None):
        return None
    abilities = list(other[0])
    # Printed order: before a joined line stand the abilities of the lines before it.
    counts = [len(alone[i][0]) if i in rest else 0 for i in range(len(lines))]
    if sum(counts) != len(abilities):
        return None
    for n, i in enumerate(sorted(joined)):
        abilities.insert(sum(counts[:i]) + n, joined[i])
    return abilities, spell if spell is not None else other[1]
