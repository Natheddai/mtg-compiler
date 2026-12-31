"""Round-trip for DSL v0.6 cards (docs/V06_INTAKE.md §4).

Two outputs per card:
- an English rendering, one phrase per DSL field, for the reviewer's sample;
- a *qualifier inventory* (another, controller, target, types, numbers, ...)
  built from the DSL fields and, independently, from the oracle text.

A qualifier present on one side only is a **hard** mismatch: "another target
creature" without `other: true` fails, and so does `other: true` on "target
creature". Content words missing from the rendering are **soft** (a review note).

The phrase tables (`roundtrip_selectors.py`, `roundtrip_render.py`) are keyed by manifest vocabulary (selector fields,
effect nodes, cost kinds, condition kinds, static nodes). A name with no row is
*unrenderable*, which is a hard mismatch, so a new manifest entry can never
render as blank; ``tests/test_intake_v06.py`` checks every manifest name has a row.
"""

from __future__ import annotations

import re

from .normalize import strip_reminder_text, substitute_tilde
from .roundtrip_render import _DEST_ZONE, render_ability, render_cost_modifier, render_spell
from .roundtrip_selectors import Unrenderable, _COLOR_WORD, _numbers, selector_keys

# Read elsewhere under this module's name.
from .roundtrip_render import (  # noqa: F401
    CONDITIONS, COSTS, EFFECTS, STATICS, _TRIGGERS, render_amount, render_condition, render_effect)
from .roundtrip_selectors import SELECTOR_FIELDS, render_selector  # noqa: F401


def _cost_keys(m: dict) -> set[str]:
    """What a modifier says that the general selector inventory cannot: direction, mana, count, colours,
    turn, whose spells or abilities."""
    amount = m.get("amount", {})
    keys = {f"cost:{m.get('direction')}"}
    keys.add("cost:total" if "totalManaValue" in amount else f"cost:{amount.get('mana')}")
    if "per" in amount:
        keys.add("cost:per")
    if m.get("turn") in ("casterTurn", "notCasterTurn"):
        keys.add(f"cost:{m['turn']}")
    affected = m.get("affected") or {}
    keys |= {f"cost:colour:{c}" for c in affected.get("colors", []) + affected.get("anyColors", [])}
    if "affected" in m and affected.get("controller"):
        keys.add(f"cost:by:{affected['controller']}")
    if "keywordAbility" in m:
        keys.add(f"kw:{m['keywordAbility']}")
    if "targeting" in m:
        keys.add("target")
    return keys


_COST_SENTENCE = re.compile(r"[^.:]*?\bcosts? ((?:\{[^}]+\})+) (more|less) to (?:cast|activate)\b[^.]*")


def _oracle_cost_keys(low: str) -> tuple[set[str], str]:
    """(cost keys, the text with "you cast" / "you activate" / "your opponents cast" of cost sentences taken
    out, so the general inventory does not read them again)."""
    keys: set[str] = set()
    out = low
    for m in _COST_SENTENCE.finditer(low):
        sentence = m.group(0)
        mana, word = m.group(1).upper(), m.group(2)
        keys.add(f"cost:{'increase' if word == 'more' else 'reduce'}")
        keys.add("cost:total" if "total mana value of" in sentence else f"cost:{mana}")
        if " for each " in sentence:
            keys.add("cost:per")
        if re.search(r"except during (?:its controller|the caster)'s turn|during (?:turns other than yours|"
                     r"an opponent's turn)", sentence):
            keys.add("cost:notCasterTurn")
        elif re.search(r"during (?:your|the caster's) turn", sentence):
            keys.add("cost:casterTurn")
        subject = sentence[:m.start(1) - m.start()]
        keys |= {f"cost:colour:{c}" for c, w in _COLOR_WORD.items() if re.search(rf"\b{w}\b", subject)}
        if re.search(r"\bequip abilities\b", subject):
            keys.add("kw:equip")                  # `keywordAbility`; "equip" is not in the manifest's keywords
        cleaned = sentence
        for phrase, who in ((" your opponents cast", "opponent"), (" you cast", "you"), (" you activate", "you")):
            if phrase in subject:
                keys.add(f"cost:by:{who}")
                cleaned = cleaned.replace(phrase, " ")
        out = out.replace(sentence, cleaned)
    return keys, out


# ------------------------------------------------------------------ DSL inventory

def _walk_keys(o, keys: set[str]) -> None:
    """Qualifiers carried anywhere in an ability/spell body."""
    if isinstance(o, dict):
        if "direction" in o and isinstance(o.get("amount"), dict):
            keys.update(_cost_keys(o))
            # `affected.controller` is "you cast" / "you activate", not "you control": keyed by _cost_keys
            for name in ("affected", "targeting"):
                sel = o.get(name)
                if isinstance(sel, dict):
                    keys.update(selector_keys({k: v for k, v in sel.items() if k != "controller" or name == "targeting"}))
            for sel in (o["amount"].get("per"), o["amount"].get("totalManaValue")):
                if isinstance(sel, dict):
                    keys.update(selector_keys(sel))
            return
        node = o.get("node")
        if o.get("oneOrMore") is True:
            keys.add("oneormore")
        if o.get("combat") is True and o.get("on") == "dealsDamage":
            keys.add("combat")                          # "deals combat damage" (engine 0.3.8, `trigger.combat`)
        if node == "moveZone" and o.get("destination") in _DEST_ZONE:
            keys.add(f"zone:{_DEST_ZONE[o['destination']]}")
        if node == "enterTapped":
            keys.add("tapped")
        if node == "createToken":
            keys.update(f"type:{t.lower()}" for t in o.get("types", []))
            keys.update(f"sub:{t}" for t in o.get("subtypes", []))
            keys.update(f"kw:{k}" for k in o.get("keywords", []))
        if (o.get("static") in ("grantKeyword", "removeKeyword") or node == "grantKeyword") and o.get("keyword"):
            keys.add(f"kw:{o['keyword']}")
        if node == "grantKeyword":
            keys.update(f"kw:{k}" for k in o.get("keywords", []))
        if o.get("static") == "changeTypes":
            for f in ("addTypes", "removeTypes"):
                keys.update(f"type:{t.lower()}" for t in o.get(f, []))
            for f in ("addSubtypes", "removeSubtypes"):
                keys.update(f"sub:{t}" for t in o.get(f, []))
        if o.get("zone") == "hand" and o.get("kind") == "activated":
            keys.add("zone:hand")
        if "except" in o and isinstance(o["except"], dict):
            keys.update(f"kw:{k}" for k in o["except"].get("keywords", []))
            keys.update(f"type:{t.lower()}" for t in o["except"].get("types", []))
        for name, v in o.items():
            if name in ("target", "source", "affected", "selector", "attachment", "to", "recipient") and isinstance(v, dict) \
                    and ("of" in v or "self" in v or "relation" in v or "ref" in v or "definition" in v):
                keys.update(selector_keys(v))
            _walk_keys(v, keys)
    elif isinstance(o, list):
        for x in o:
            _walk_keys(x, keys)


def unit_keys(body: dict) -> set[str]:
    keys: set[str] = set()
    _walk_keys(body, keys)
    return keys


# ------------------------------------------------------------------ oracle inventory

class Vocabulary:
    """Words the oracle-side extraction looks for, read from the manifest."""

    def __init__(self, manifest: dict):
        v = manifest["v06"]
        sel_types = v["selector"]["fields"]["types"].get("values") or []
        self.types = sorted({t.lower() for t in list(manifest["cardTypes"]) + list(sel_types)})
        self.subtypes = sorted(v["subtypes"])
        self.keywords = sorted(manifest["keywords"])
        self.normalize = dict(v.get("subtypeNormalize", {}))


_SELF_REF = re.compile(r"\b[Tt]his (creature|land|artifact|enchantment|permanent|spell|card|Equipment|Aura)\b")


def _legendary(type_line: str) -> bool:
    return "Legendary" in type_line.partition("—")[0].split()


def oracle_clean(text: str, name: str, normalize: dict | None = None, type_line: str = "") -> str:
    """Reminder text dropped, the card's own name and "this creature"-style
    self-references (current Oracle templating) replaced by ~."""
    t = _SELF_REF.sub("~", substitute_tilde(strip_reminder_text(text), name, _legendary(type_line)))
    for a, b in (normalize or {}).items():
        t = t.replace(a, b)
    return t


_HOST_PHRASE = re.compile(r"\b(?:enchanted|equipped) (?:creature|permanent|land)\b")


def host_only_types(text: str, vocab: Vocabulary) -> set[str]:
    """`type:` keys of types that the line names only inside "equipped creature" / "enchanted land" phrases. The
    engine's host selector (`{of: permanent, relation: host}`, shorthand `equippedCreature`) carries no `types`, so
    such a type is not a qualifier the DSL must repeat; any other mention of the type still is."""
    low = text.lower()
    rest = _HOST_PHRASE.sub(" ", low)
    return {f"type:{t}" for t in vocab.types
            if re.search(rf"\b{re.escape(t)}s?\b", low) and not re.search(rf"\b{re.escape(t)}s?\b", rest)}


_STAT_RE = re.compile(r"\b(power|toughness|mana value) (\d+) or (less|greater)\b")

_STAT_EQ_RE = re.compile(r"\bwith (power|toughness|mana value) (\d+)\b(?! or)")


def oracle_keys(text: str, vocab: Vocabulary) -> set[str]:
    """Qualifier inventory of already-cleaned oracle text (one line or the whole card)."""
    low = text.lower()
    keys, low = _oracle_cost_keys(low)
    if re.search(r"\b(another|other)\b", low):
        keys.add("another")
    if re.search(r"\byou control\b", low):
        keys.add("ctl:you")
    opp_ctl = re.compile(r"\b(an opponent|your opponents|opponents?) controls?\b")
    if opp_ctl.search(low):
        keys.add("ctl:opp")
    if re.search(r"\bopponents?\b", opp_ctl.sub("", low)):
        keys.add("opponent")
    if re.search(r"\btarget\b", low):
        keys.add("target")
    if "any target" in low:
        keys.add("anytarget")
    for t in vocab.types:
        if re.search(rf"\b{re.escape(t)}s?\b", low):
            keys.add(f"type:{t}")
    for s in vocab.subtypes:
        if re.search(rf"\b{re.escape(s)}(s|es)?\b", text):
            keys.add(f"sub:{s}")
    for m in re.finditer(r"\bnon-?([a-z]+)\b", low):
        keys.add(f"non:{m.group(1)}")
    for sup in ("legendary", "basic"):
        if re.search(rf"\b{sup}\b", low):
            keys.add(f"super:{sup}")
    for st in ("tapped", "untapped"):
        if re.search(rf"\b{st}\b", low):
            keys.add(st)
    if re.search(r"\battacking\b", low):
        keys.add("attacking")
    if "up to" in low:
        keys.add("upto")
    if re.search(r"\bwhenever one or more\b", low):
        keys.add("oneormore")                 # a trigger's "one or more", not the same words inside an effect
    if re.search(r"\b(?:when|whenever)\b[^,]*\bdeals? combat damage\b", low):
        keys.add("combat")                    # a trigger's "deals combat damage", not "prevent all combat damage"
    if re.search(r"\b(enchanted|equipped) (creature|permanent|land)\b", low):
        keys.add("host")
    for m in _STAT_RE.finditer(low):
        keys.add(f"stat:{m.group(1).replace('mana value', 'manaValue')}{'<=' if m.group(3) == 'less' else '>='}{m.group(2)}")
    for m in _STAT_EQ_RE.finditer(low):
        keys.add(f"stat:{m.group(1).replace('mana value', 'manaValue')}={m.group(2)}")
    for z, rx in (("graveyard", r"\bgraveyards?\b"), ("hand", r"\bhands?\b"), ("library", r"\blibrar(y|ies)\b"),
                  ("exile", r"\bexiled?\b|\bexiles\b")):
        if re.search(rx, low):
            keys.add(f"zone:{z}")
    for k in vocab.keywords:
        words = k.replace("cant_", "can't ").replace("_", " ")
        if re.search(rf"\b{re.escape(words)}\b", low):
            keys.add(f"kw:{k}")
    return keys


def _is_keyword_line(line: str, vocab: Vocabulary) -> bool:
    if re.search(r"\babilities\b", line.lower()):              # "Equip abilities you activate cost ..."
        return False
    parts = [p.strip().lower() for p in line.split(",") if p.strip()]
    words = [k.replace("cant_", "can't ").replace("_", " ") for k in vocab.keywords]
    return bool(parts) and all(any(p == w or p.startswith(w + " ") for w in words) for p in parts)


# ------------------------------------------------------------------ comparison

SOFT_WORDS = ("draw", "destroy", "counter", "life", "damage", "token", "add", "exile", "gain", "lose",
              "sacrifice", "discard", "return", "copy", "attach", "prevent", "create")


# Oracle phrases the DSL must carry or the card is wrong (ruling 2026-11-19, F7). A phrase is
# added only when a batch shows a real miss, each with a test and a negative. The renderer
# never emits these, so a card whose oracle text has one is a hard mismatch until the
# renderer learns the construct. {reason label: regex over the lower-cased oracle text}.
HARD_PHRASES = {
    "additional cost": r"\badditional costs?\b",
}


def roundtrip(card: dict, oracle_text: str, vocab: Vocabulary, type_line: str = "") -> dict:
    """{rendered, hard: [..], soft: [..], perCardFallback: bool}."""
    name = card.get("name", "~")
    text = oracle_clean(oracle_text, name, vocab.normalize, type_line)
    hard: list[str] = []
    units: list[tuple[str, dict, str]] = []  # (rendered, body, label)
    keyword_units: list[str] = [str(k) for k in card.get("keywords", [])]
    try:
        for i, a in enumerate(card.get("abilities", []) or []):
            if a.get("kind") in ("keyword", "ward"):
                keyword_units.append(render_ability(a))
                continue
            units.append((render_ability(a), a, f"ability {i}"))
        if isinstance(card.get("spell"), dict):
            units.append((render_spell(card["spell"]), card["spell"], "spell"))
    except Unrenderable as e:
        return {"rendered": "", "hard": [f"unrenderable {e}"], "soft": [], "perCardFallback": False}
    rendered = "\n".join([", ".join(keyword_units)] if keyword_units else []) \
        + ("\n" if keyword_units and units else "") + "\n".join(r for r, _, _ in units)

    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    kw_lines = [ln for ln in lines if _is_keyword_line(ln, vocab)]
    body_lines = [ln for ln in lines if ln not in kw_lines]

    # Keywords compare at card level.
    kw_dsl = {f"kw:{k.lower().replace('-', '_')}" for k in card.get("keywords", []) if isinstance(k, str)}
    kw_dsl |= {"kw:ward" for a in card.get("abilities", []) or [] if a.get("kind") == "ward"}
    kw_or = set().union(*(oracle_keys(ln, vocab) for ln in kw_lines)) if kw_lines else set()
    kw_or = {k for k in kw_or if k.startswith("kw:")}
    for k in sorted(kw_or - kw_dsl):
        hard.append(f"{k}: keyword line only")
    for k in sorted(kw_dsl - kw_or - _unit_kw(units)):
        hard.append(f"{k}: DSL keywords only")
    kw_nums = set().union(*(_numbers(ln) for ln in kw_lines)) if kw_lines else set()
    kw_render_nums = _numbers(", ".join(keyword_units))
    for n in sorted(kw_nums - kw_render_nums):
        hard.append(f"number {n}: keyword line only")

    if isinstance(card.get("costModifier"), dict):
        try:
            own = render_cost_modifier("this spell", card["costModifier"], "cast")
        except Unrenderable as e:
            return {"rendered": rendered, "hard": [f"unrenderable {e}"], "soft": [], "perCardFallback": False}
        at = next((i for i, ln in enumerate(body_lines) if "this spell cost" in ln.lower()), len(units))
        units.insert(min(at, len(units)), (own, card["costModifier"], "card costModifier"))
        rendered = "\n".join(([", ".join(keyword_units)] if keyword_units else []) + [r for r, _, _ in units])

    grouped = _group_units(body_lines, units)
    fallback = grouped is None or bool(card.get("spell") and card.get("abilities") and len(units) > 1)
    pairs = list(zip(body_lines, grouped)) if not fallback else [(" ".join(body_lines), ("\n".join(r for r, _, _ in units),
                                                                                       {"_": [b for _, b, _ in units]},
                                                                                       "card"))]
    hard += _enters_or_attacks(body_lines, units)
    for oline, (r, body, label) in pairs:
        o_keys = {k for k in oracle_keys(oline, vocab) if not k.startswith("kw:")}
        d_keys = {k for k in unit_keys(body) if not k.startswith("kw:")}
        o_kw = {k for k in oracle_keys(oline, vocab) if k.startswith("kw:")}
        d_kw = {k for k in unit_keys(body) if k.startswith("kw:")}
        where = "card" if fallback else label
        for k in sorted(o_keys - d_keys - host_only_types(oline, vocab)):
            hard.append(f"{k}: oracle only ({where})")
        for k in sorted(d_keys - o_keys):
            hard.append(f"{k}: DSL only ({where})")
        for k in sorted(o_kw - d_kw):
            hard.append(f"{k}: oracle only ({where})")
        for k in sorted(d_kw - o_kw):
            hard.append(f"{k}: DSL only ({where})")
        o_nums, r_nums = _numbers(oline), _numbers(r)
        for n in sorted(o_nums - r_nums):
            hard.append(f"number {n}: oracle only ({where})")
        for n in sorted(r_nums - o_nums - {"1"}):
            hard.append(f"number {n}: DSL only ({where})")
    for label, pat in HARD_PHRASES.items():
        if re.search(pat, " ".join(body_lines).lower()) and not re.search(pat, rendered.lower()):
            hard.append(f"phrase '{label}': oracle only")
    o_words = set(re.findall(r"[a-z]+", " ".join(body_lines).lower()))
    r_words = set(re.findall(r"[a-z]+", rendered.lower()))
    soft = []
    def has(words, w):
        return any(re.fullmatch(rf"{w}(s|es|ed|d|ing)?", x) for x in words)
    for w in SOFT_WORDS:
        if has(o_words, w) and not has(r_words, w):
            soft.append(f"'{w}' not rendered")
    return {"rendered": rendered, "hard": hard, "soft": soft, "perCardFallback": fallback}


_ENTERS_OR_ATTACKS = re.compile(r"(?:when|whenever) (?:~|this permanent) enters(?: the battlefield)? or attacks\b")


def _is_enters_or_attacks(line: str) -> bool:
    return bool(_ENTERS_OR_ATTACKS.match(line.strip().lower()))


def _group_units(body_lines: list[str], units: list) -> list | None:
    """One unit per oracle line, or None when the counts cannot be matched. "Whenever ~ enters or attacks" is one
    line and two abilities (engine COMPILER_README: one `entersBattlefield`, one `attacks`), so such a line takes the
    next two units, joined; every other line takes one."""
    out, j = [], 0
    for line in body_lines:
        n = 2 if _is_enters_or_attacks(line) else 1
        if j + n > len(units):
            return None
        chunk = units[j:j + n]
        j += n
        out.append(chunk[0] if n == 1 else ("\n".join(r for r, _, _ in chunk), {"_": [b for _, b, _ in chunk]},
                                            "+".join(lbl for _, _, lbl in chunk)))
    return out if j == len(units) else None


def _enters_or_attacks(body_lines: list[str], units: list) -> list[str]:
    """Hard mismatches for an "enters or attacks" line: the card must carry an `entersBattlefield` and an `attacks`
    ability, both about the card itself, with the same effects."""
    if not any(_is_enters_or_attacks(ln) for ln in body_lines):
        return []
    mine: dict[str, list] = {}
    for _, body, _ in units:
        t = body.get("trigger") if isinstance(body, dict) else None
        if isinstance(t, dict) and t.get("source") == {"self": True} and t.get("on") in ("entersBattlefield", "attacks"):
            mine.setdefault(t["on"], []).append(body.get("effects"))
    msg = "enters or attacks: needs two abilities, `entersBattlefield` and `attacks`, both with source self and the same effects"
    ok = all(mine.get(k) for k in ("entersBattlefield", "attacks")) and any(
        e == a for e in mine["entersBattlefield"] for a in mine["attacks"])
    return [] if ok else [msg]


def _unit_kw(units) -> set[str]:
    out: set[str] = set()
    for _, body, _ in units:
        out |= {k for k in unit_keys(body) if k.startswith("kw:")}
    return out
