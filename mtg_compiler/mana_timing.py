"""Compiler-only side job (ruling COMPILER-2026-12-12-87975a7-compiler-only; engine 0.3.37, DSL v0.26): wordings whose
keys the pinned manifest already declares, which the compiler could not read.

  P076  <costs>: Add one mana of any color.        one `addMana`: `color` W, `orColors` [U, B, R, G], in that order (C5).
                                                    Never C: there are five colours (105.1), colorless is not one (106.1b).
  P077  <costs>: Add {A}{A}. | <costs>: Add {A}{B}. {A}{A} -> one `addMana` with `amount` 2; A != B -> two `addMana`
                                                    effects in one ability (`implementedEffectsMax`). Any of W U B R G C.
        restriction (bound by `patterns._bind_activation_restriction`, like `_bind_second_effect`; not a sentence pattern):
        "Activate only as a sorcery." -> `timing` sorcery; "Activate only once each turn." -> `limit` oncePerTurn;
        "Activate only as a sorcery and only once each turn." -> both. It joins the activated ability before it on its line
        only when that ability compiles alone; otherwise both stay residue (C4).
  (P075 in `batch2.py` also reads "enters tapped unless you control a|an <noun>" -> `atLeast` 1.)

Both patterns are fallbacks: `patterns._read_sentence` calls `read` only after every older pattern (P001, P040, P044, P045 ...)
and `batch2.read` leave a sentence unread, so every older output is unchanged; and only at DSL 0.26 or later (I13).

Refused by name (C4): `mana_any_color` (the manifest's `addMana` cannot say all five colours as an activated effect on you),
`mana_symbols` (three or more symbols, an `amount` the manifest lacks, or more effects than `implementedEffectsMax`),
`activation_restriction` (a `timing` / `limit` value the manifest does not implement, or the restricted ability breaks a
`v06.constraints` entry, e.g. sorcery timing on an ability activated from the hand).

Gated on (C3): `v06.effects.addMana.slots` (`color`, `amount`, `orColors`: values and `since`),
`v06.abilityKinds.activated` (`effectsImplemented`, `implementedEffectsMax`, `fields.timing` / `fields.limit` `implemented`),
`v06.activatedTargets.addMana`, `v06.constraints`.
"""

from __future__ import annotations

import re

from . import events
from .oracle_v06 import _holds
from .search import Refused
from .version import dsl_at_least

SINCE = "0.26"
ANY_COLOR_ID = "P076_mana_any_color"
SYMBOLS_ID = "P077_mana_symbols"
IDS = (ANY_COLOR_ID, SYMBOLS_ID)

# The five colours in WUBRG order (105.1); the first is `color`, the rest `orColors`. Fixed for C5.
FIVE = ("W", "U", "B", "R", "G")

# Costs as `patterns._COSTS` reads them (mana, {T}, sacrifice the source, pay N life); kept in step by the caller, which
# passes its own cost parser.
_COST_PART = r'(?:(?:\{(?:[0-9]+|[WUBRGCT])\})+|Sacrifice [^,:"]+|Pay [1-9][0-9]* life)'
_COSTS = rf"({_COST_PART}(?:, {_COST_PART})*)"
ANY_COLOR_REGEX = rf"^{_COSTS}: Add one mana of any color\.$"
SYMBOLS_REGEX = rf"^{_COSTS}: Add ((?:\{{[WUBRGC]\}}){{2,}})\.$"

RESTRICTION = re.compile(r"^Activate only (?:(?P<sorcery>as a sorcery)|(?P<once>once each turn)"
                         r"|(?P<both>as a sorcery and only once each turn))\.$", re.IGNORECASE)

_YOU = {"controller": "you", "of": "player"}


def _activated(man: dict) -> dict:
    return man["v06"]["abilityKinds"]["activated"]


def _slot(man: dict, name: str) -> dict | None:
    return man["v06"]["effects"].get("addMana", {}).get("slots", {}).get(name)


def _slot_ok(slot: dict | None, dsl: str, values=()) -> bool:
    if slot is None or (slot.get("since") and not dsl_at_least(dsl, str(slot["since"]))):
        return False
    return all(v in slot.get("values", values) for v in values)


def _base_refusal(man: dict, dsl: str, construct: str) -> Refused | None:
    """`addMana` on you is an implemented activated effect at this stamp."""
    if "addMana" not in _activated(man).get("effectsImplemented", []):
        return Refused(construct, "addMana is not an implemented activated effect")
    if "you" not in man["v06"].get("activatedTargets", {}).get("addMana", []):
        return Refused(construct, "addMana on you is not in v06.activatedTargets")
    return None


# ------------------------------------------------------------------------------------------------- P076
def build_any_color(m: re.Match, man: dict, dsl: str, parse_costs) -> dict | Refused | None:
    """P076: "<costs>: Add one mana of any color." -> one activated ability with one `addMana` (W, orColors U B R G)."""
    costs = parse_costs(m.group(1))
    if costs is None:
        return None
    refusal = _base_refusal(man, dsl, "mana_any_color")
    if refusal is not None:
        return refusal
    if not _slot_ok(_slot(man, "color"), dsl, FIVE[:1]) or not _slot_ok(_slot(man, "orColors"), dsl, FIVE[1:]):
        return Refused("mana_any_color", "the pinned manifest's addMana color/orColors cannot name all five colours")
    return {"kind": "activated", "costs": costs,
            "effects": [{"node": "addMana", "color": FIVE[0], "orColors": list(FIVE[1:]), "target": dict(_YOU)}]}


# ------------------------------------------------------------------------------------------------- P077
def build_symbols(m: re.Match, man: dict, dsl: str, parse_costs) -> dict | Refused | None:
    """P077: "<costs>: Add {A}{A}." -> one `addMana` with `amount` 2; "<costs>: Add {A}{B}." -> two `addMana` effects."""
    costs = parse_costs(m.group(1))
    if costs is None:
        return None
    symbols = [s.upper() for s in re.findall(r"\{([WUBRGC])\}", m.group(2), re.IGNORECASE)]
    if len(symbols) != 2:
        return Refused("mana_symbols", f"{len(symbols)} mana symbols: only two are read")
    refusal = _base_refusal(man, dsl, "mana_symbols")
    if refusal is not None:
        return refusal
    if not _slot_ok(_slot(man, "color"), dsl, tuple(symbols)):
        return Refused("mana_symbols", "a symbol is not an addMana color in the pinned manifest")
    first, second = symbols
    if first == second:
        amount = _slot(man, "amount")
        if not _slot_ok(amount, dsl) or amount.get("min", 1) > 2:
            return Refused("mana_symbols", "the pinned manifest's addMana has no amount 2 at this stamp")
        effects = [{"node": "addMana", "color": first, "amount": 2, "target": dict(_YOU)}]
    else:
        if _activated(man).get("implementedEffectsMax", 1) < 2:
            return Refused("mana_symbols", "the pinned manifest implements fewer than two effects on an activated ability")
        effects = [{"node": "addMana", "color": c, "target": dict(_YOU)} for c in (first, second)]
    return {"kind": "activated", "costs": costs, "effects": effects}


# ------------------------------------------------------------------------------------------------- restriction
def restriction_fields(sentence: str) -> dict | None:
    """"Activate only as a sorcery." -> {"timing": "sorcery"}; "... once each turn." -> {"limit": "oncePerTurn"}; the
    joined sentence -> both. None for any other sentence (e.g. "Activate only if ...", which stays residue)."""
    m = RESTRICTION.match(sentence.strip())
    if m is None:
        return None
    if m.group("both"):
        return {"timing": "sorcery", "limit": "oncePerTurn"}
    return {"timing": "sorcery"} if m.group("sorcery") else {"limit": "oncePerTurn"}


def restriction_refusal(host: dict, fields: dict, man: dict, dsl: str) -> Refused | None:
    """The gate for putting `fields` on the activated ability `host`: each value implemented for an activated ability, no
    field already set, and no `v06.constraints` entry broken by the result."""
    def no(why: str) -> Refused:
        return Refused("activation_restriction", why)

    if not dsl_at_least(dsl, SINCE):
        return no("DSL is older than this reading")
    spec = _activated(man).get("fields", {})
    for field, value in fields.items():
        if value not in spec.get(field, {}).get("implemented", []):
            return no(f"{field} {value} is not implemented for an activated ability in the pinned manifest")
        if field in host:
            return no(f"the ability already has a {field}")
    restricted = {**host, **fields}
    for c in man["v06"].get("constraints", []):
        if c.get("scope") != "ability":
            continue
        every = all(_holds(x, restricted) for x in c.get("if", []))
        broken = every if c.get("kind") == "forbids" else every and not all(_holds(x, restricted) for x in c.get("then", []))
        if broken:
            return no(f"the restricted ability breaks the manifest constraint {c.get('id')}")
    return None


# ------------------------------------------------------------------------------------------------- dispatch
def _missing(ref: Refused, sentence: str) -> dict:
    return {"missing": {"construct": ref.construct, "oraclePhrase": sentence.strip(),
                        "proposedNodeShape": {"note": ref.reason}}}


def read(sentence: str, dsl: str, parse_costs) -> tuple[str, dict] | None:
    """A sentence no older pattern read -> (pattern id, fragment), or None. Only at DSL 0.26 or later."""
    if not dsl_at_least(dsl, SINCE):
        return None
    s = sentence.strip()
    for pid, regex, build in ((ANY_COLOR_ID, ANY_COLOR_REGEX, build_any_color),
                              (SYMBOLS_ID, SYMBOLS_REGEX, build_symbols)):
        m = re.match(regex, s, re.IGNORECASE)
        if m is None:
            continue
        built = build(m, events._manifest(), dsl, parse_costs)
        if built is None:
            return None
        return pid, (_missing(built, s) if isinstance(built, Refused) else {"ability": built})
    return None
