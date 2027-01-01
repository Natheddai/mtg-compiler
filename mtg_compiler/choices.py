"""Choices a card prints: bulleted modes, a bulleted word chosen as it enters, and "Gift a card" (DSL 0.43).

P160  Choose one — <bullets>  (a spell, or "<costs>: Choose one —") -> `modes`, each bullet read on its own
P160  Choose one or both — <two bullets>  (a spell) -> `least` 1, `most` 2 (700.2d)
P161  "... If you control a commander as you cast this spell, you may choose both instead." -> `mostIf`
P162  As ~ enters, choose <word> or <word>. <bullets "Word — ability"> -> entry `choose word` + `ifChosen`
P163  Gift a card. <spell> -> `spell.gift`

A mode is what it would be as a whole spell or ability (manifest `v06.modes`); any bullet that is not read in full
leaves the whole card unread (C4).
"""

from __future__ import annotations

import re

from . import batch10, batch14, exile_play, x_costs
from .search import Refused
from .version import dsl_at_least

SINCE = "0.43"
_HEADER = re.compile(r"(?:(?P<costs>[^:\n]+): )?Choose one(?P<both>\. If you control a commander as you cast this spell, "
                     r"you may choose both instead\.| or both —| —)\s*")
_WORD = re.compile(r"As (?:~|this (?:artifact|creature|enchantment)) enters, choose (?P<a>[A-Z][a-z]+) or "
                   r"(?P<b>[A-Z][a-z]+)\.\s*")
_BULLET = re.compile(r"• (?:(?P<name>[A-Z][A-Za-z' ]+?) — )?(?P<text>.+)")
_GIFT = re.compile(r"Gift a card\s*")
_JITTE_MODE = re.compile(r"Equipped creature gets \+(?P<p>\d+)/\+(?P<t>\d+) until end of turn\.")
_COURAGE = re.compile(r"Target creature gets \+(?P<p>\d+)/\+(?P<t>\d+) and gains (?P<kw>indestructible) until end of turn\. "
                      r"All creatures your opponents control able to block that creature this turn do so\.")
_RUN = "Prevent all combat damage that would be dealt to you and creatures you control this turn."
_GRAVE = "Exile target card from a graveyard."
_HOST_CHARGE = re.compile(r"Whenever equipped creature deals combat damage, put (?P<n>a|one|two|three) "
                          r"(?P<kind>[a-z]+) counters on ~\.")
_HEXPROOF = ["You and permanents you control gain hexproof until end of turn.",
             "If the gift was promised, permanents you control also gain indestructible until end of turn."]
_N = {"a": 1, "one": 1, "two": 2, "three": 3}


def _ok(man: dict, dsl: str, key: str) -> dict | None:
    spec = man.get("v06", {}).get(key)
    return spec if spec and dsl_at_least(dsl, str(spec.get("since", "99"))) else None


def _refused(construct: str, phrase: str, reason: str):
    return [], None, None, [phrase], [{"construct": construct, "oraclePhrase": phrase,
                                       "proposedNodeShape": {"note": reason}}]


def _lines(text: str) -> list[str]:
    return [ln.strip() for ln in text.replace("\r\n", "\n").split("\n") if ln.strip()]


def _mode(text: str, man: dict, dsl: str, parse) -> dict | Refused | None:
    """One bullet as {targets, effects}; None when it is not read in full."""
    built = None
    if m := _JITTE_MODE.fullmatch(text):
        built = batch14.shape(man, dsl, "pumpEquipped", "activated", power=int(m.group("p")),
                              toughness=int(m.group("t")))
        return built if isinstance(built, Refused) else {"effects": built}
    if text == _RUN:
        built = batch14.shape(man, dsl, "preventCombatDamageToYours", "spell")
        return built if isinstance(built, Refused) else {"targets": "none", "effects": built}
    if m := _COURAGE.fullmatch(text):
        built = batch14.shape(man, dsl, "pumpAllMustBlock", "spell", power=int(m.group("p")),
                              toughness=int(m.group("t")), keyword=m.group("kw"))
        return built if isinstance(built, Refused) else {"targets": "targetCreature", "effects": built}
    if text == _GRAVE:
        built = batch14.shape(man, dsl, "exileGraveyardCard", "spell",
                              target={"of": "card", "zone": "graveyard", "mode": "target"})
        return built if isinstance(built, Refused) else {"targets": "targetCardInGraveyard", "effects": built}
    x = x_costs.spell_body(text, man, dsl, parse)
    if x is not None:
        return x
    abilities, spell, modes, residue, missing = parse(text, dsl)
    if abilities or modes or residue or missing or spell is None or set(spell) - {"targets", "effects"}:
        return None
    return spell


def _modes(header: re.Match, bullets: list[re.Match], man: dict, dsl: str, parse) -> dict | Refused | None:
    """-> the `modes` block with each mode's effects (targets kept for a spell, dropped for an ability)."""
    spec = _ok(man, dsl, "modes")
    if spec is None:
        return Refused("modal_modes", "the pinned manifest has no modes at this stamp")
    activated = header.group("costs") is not None
    either = header.group("both") == " or both —"
    if either and (activated or len(bullets) != 2):
        return None
    listed = []
    for b in bullets:
        mode = _mode(b.group("text"), man, dsl, parse)
        if mode is None or isinstance(mode, Refused):
            return mode
        if activated:
            mode = {"effects": mode["effects"]}
        if b.group("name"):
            mode = {"name": b.group("name"), **mode}
        listed.append(mode)
    modes = {"least": 1, "most": 2 if either else 1, "list": listed}
    if header.group("both") not in (" —", " or both —"):
        if "controlsCommander" not in spec.get("mostIfConditions", []) or len(listed) != 2:
            return Refused("modal_modes", "the pinned manifest has no mostIf for this condition")
        modes["mostIf"] = {"most": 2, "if": {"condition": "controlsCommander"}}
    return modes


def _merge(parts: list[tuple]) -> tuple:
    abilities, spell, residue, missing = [], None, [], []
    for a, s, _m, r, miss in parts:
        abilities += a
        residue += r
        missing += miss
        if s is not None:
            if spell is not None:
                residue.append("two spell bodies")
            spell = s
    return abilities, spell, None, residue, missing


def read_text(oracle_text: str, man: dict, dsl: str, parse, parse_mode=None) -> tuple | None:
    """`parse_text`'s result for a text holding one of these choices, or None for any other text. `parse_mode` reads one
    mode: a mode may be a joined text (`joined_parts.py`)."""
    if not dsl_at_least(dsl, SINCE):
        return None
    lines = _lines(oracle_text)
    if not lines:
        return None
    if _GIFT.fullmatch(lines[0]):
        return _gift(lines[1:], man, dsl)
    for i, line in enumerate(lines):
        header, word = _HEADER.fullmatch(line), _WORD.fullmatch(line)
        if header is None and word is None:
            if header := _HEADER.match(line):
                header = header if header.end() == len(line) else None
        if header is None and word is None:
            continue
        j = i + 1
        while j < len(lines) and lines[j].startswith("•"):
            j += 1
        bullets = [_BULLET.fullmatch(ln) for ln in lines[i + 1:j]]
        if len(bullets) < 2 or not all(bullets):
            return None
        block = (_modal_block(header, bullets, lines[i:j], man, dsl, parse_mode or parse) if header
                 else _word_block(word, bullets, lines[i:j], man, dsl, parse))
        if block is None:
            return None
        parts = [parse("\n".join(lines[:i]), dsl)] if i else []
        parts.append(block)
        if j < len(lines):
            parts.append(parse("\n".join(lines[j:]), dsl))
        return _merge(parts)
    return None


def _modal_block(header, bullets, lines, man, dsl, parse) -> tuple | None:
    modes = _modes(header, bullets, man, dsl, parse)
    if modes is None:
        return None
    if isinstance(modes, Refused):
        return _refused(modes.construct, lines[0], modes.reason)
    if header.group("costs") is None:
        return [], {"modes": modes}, None, [], []
    costs = batch14.parse_costs(header.group("costs"), man, dsl)
    if costs is None:
        return None
    if isinstance(costs, Refused):
        return _refused(costs.construct, lines[0], costs.reason)
    return [{"kind": "activated", "costs": costs, "modes": modes}], None, None, [], []


def _word_block(word, bullets, lines, man, dsl, parse) -> tuple | None:
    spec = (man.get("entryReplacements") or {}).get("chooseWord")
    words = [word.group("a"), word.group("b")]
    if [b.group("name") for b in bullets] != words:
        return None
    if not spec or not dsl_at_least(dsl, str(spec.get("since", "99"))):
        return _refused("choose_word", lines[0], "the pinned manifest has no word choice on entry at this stamp")
    abilities = [{"kind": "replacement", "replaces": {"event": "entersBattlefield", "scope": "self"},
                  "instead": {"node": "choose", "choose": spec["choose"], "options": words}, "duration": "indefinite"}]
    for bullet in bullets:
        text = bullet.group("text")
        got, spell, modes, residue, missing = parse(text, dsl)
        if len(got) != 1 or got[0]["kind"] not in spec["kinds"] or spell or modes or residue or missing:
            return _refused("choose_word", text, "a word's bullet must be one triggered ability read in full")
        abilities.append({**got[0], spec["field"]: bullet.group("name")})
    return abilities, None, None, [], []


def _gift(rest: list[str], man: dict, dsl: str) -> tuple | None:
    from .normalize import split_sentences
    spec = _ok(man, dsl, "modes")
    if split_sentences("\n".join(rest)) != _HEXPROOF:
        return None
    if spec is None or "card" not in spec.get("gifts", []):
        return _refused("gift", "Gift a card.", "the pinned manifest has no gift at this stamp")
    effects = batch14.shape(man, dsl, "youAndYoursHexproof", "spell", keyword="indestructible")
    if isinstance(effects, Refused):
        return _refused(effects.construct, "Gift a card.", effects.reason)
    return [], {"gift": "card", "targets": "none", "effects": effects}, None, [], []


def read_trigger(s: str, man: dict, dsl: str) -> dict | Refused | None:
    """P164: the equipped creature's combat damage puts named counters on the Equipment itself."""
    if not dsl_at_least(dsl, SINCE) or not (m := _HOST_CHARGE.fullmatch(s)):
        return None
    kind = batch10.counter_name(m.group("kind"), man, dsl, "triggered")
    if isinstance(kind, Refused):
        return kind
    return {"kind": "triggered",
            "trigger": {"on": "dealsDamage", "source": {"of": "permanent", "relation": "host"}, "combat": True},
            "effects": [{"node": "addCounters", "kind": kind, "count": _N[m.group("n")], "target": {"self": True}}]}
