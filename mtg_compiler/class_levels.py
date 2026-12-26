"""Classes, ignored dice and a roll that puts a permanent beneath the top X cards (DSL 0.46; manifest `v06.classLevels`,
`v06.wholeStatics`, `v06.abilityShapes`, `v06.exileSelfCost`; CR 716, 706).

P212  <costs>: Level N, over the lines printed under it (a whole text, `read_text`).
P213  If you would roll one or more dice, instead roll that many dice plus one and ignore the lowest roll.
P214  Whenever you roll one or more dice, target creature [you control] gets +N/+N and gains <keyword> until end of turn.
P215  <costs>, Exile this <permanent>: Roll a dN. Put target <types> into its owner's library just beneath the top X cards
      of that library, where X is the result.
"""

from __future__ import annotations

import re
from collections.abc import Callable

from . import batch14, mixed_mana, planeswalkers, token_copy
from .keywords import extract_keywords
from .normalize import split_sentences
from .search import Refused
from .version import dsl_at_least

SINCE = "0.46"
_BAR = re.compile(r"(?P<cost>(?:\{[^{}]+\})+): Level (?P<n>[0-9]+)")
_DICE = re.compile(r"If you would roll one or more dice, instead roll that many dice plus one and ignore the lowest roll\.")
_PUMP = re.compile(r"Whenever you roll one or more dice, target creature(?P<yours> you control)? gets \+(?P<p>[0-9]+)/"
                   r"\+(?P<t>[0-9]+) and gains (?P<kw>[a-z ]+) until end of turn\.")
_PERMANENT = r"(?:artifact|creature|enchantment|land|planeswalker)"
ROLL_BENEATH = re.compile(rf"(?P<costs>\{{[^:\"]*), Exile this {_PERMANENT}: Roll a d(?P<die>[0-9]+)\. Put target "
                          rf"(?P<types>{_PERMANENT}(?:, {_PERMANENT})*,? or {_PERMANENT}) into its owner's library just "
                          r"beneath the top X cards of that library, where X is the result\.")


def read(s: str, man: dict, dsl: str) -> dict | Refused | None:
    """One text of P213-P215 as {"ability": ...}, a refusal, or None."""
    if not dsl_at_least(dsl, SINCE):
        return None
    if _DICE.fullmatch(s):
        return planeswalkers._static("extraDice", man, dsl, {"$n": 1})
    if m := _PUMP.fullmatch(s):
        keyword = m.group("kw").replace(" ", "_")
        if keyword not in man.get("keywords", []):
            return Refused("pump_and_keyword", f"{m.group('kw')} is no keyword of the pinned manifest")
        name = "pumpAndKeywordOnTargetYouControl" if m.group("yours") else "pumpAndKeywordOnTarget"
        effects = mixed_mana.shape(name, man, dsl, {"$nat": 0, "$keyword": keyword})
        if isinstance(effects, Refused):
            return effects
        effects[0].update({"power": int(m.group("p")), "toughness": int(m.group("t"))})
        return {"ability": {"kind": "triggered", "trigger": {"on": "rollsDice", "scope": "you"}, "effects": effects}}
    if m := ROLL_BENEATH.fullmatch(s):
        rule = man.get("v06", {}).get("exileSelfCost")
        if not rule or not dsl_at_least(dsl, rule["since"]):
            return Refused("exile_self_cost", "the pinned manifest cannot exile the source as a cost")
        costs = batch14.parse_costs(m.group("costs"), man, dsl)
        if costs is None or isinstance(costs, Refused):
            return costs
        types = [w.capitalize() for w in re.findall(_PERMANENT, m.group("types"))]
        effects = mixed_mana.shape("rollThenPutBeneath", man, dsl, {"$die": int(m.group("die")), "$cardTypes": types})
        if isinstance(effects, Refused):
            return effects
        return {"ability": {"kind": "activated", "costs": costs + [{"cost": rule["cost"], "selector": {"self": True}}],
                            "effects": effects}}
    return None


def join(marked: list[tuple[str, bool]], dsl: str) -> list[tuple[str, bool]]:
    """The roll and where its result puts the permanent, as one text."""
    return token_copy.joined_runs(marked, (ROLL_BENEATH,)) if dsl_at_least(dsl, SINCE) else marked


def read_text(text: str, man: dict, dsl: str, parse_text: Callable) -> tuple | None:
    """A text with level bars as parse_text's five values, or None. The lines above the first bar are level 1's; each
    bar holds the lines under it. A part that is not read whole, or bars out of order, leaves the card out whole (C4)."""
    rule = man.get("v06", {}).get("classLevels")
    if not dsl_at_least(dsl, SINCE) or not rule or not dsl_at_least(dsl, rule["since"]):
        return None
    parts: list[tuple[re.Match | None, list[str]]] = [(None, [])]
    for line in (text or "").split("\n"):
        if bar := _BAR.fullmatch(line.strip()):
            parts.append((bar, []))
        else:
            parts[-1][1].append(line)
    if len(parts) == 1:
        return None

    def refused(residue: list[str], missing: list[dict]) -> tuple:
        said = [s for line in text.split("\n") for s in split_sentences(line)]
        return [], None, None, residue or said, missing or [
            {"construct": "class_level", "oraclePhrase": said[0] if said else text,
             "proposedNodeShape": {"note": "a Class whose levels are not all read"}}]

    out: list[dict] = []
    for i, (bar, lines) in enumerate(parts):
        body = "\n".join(lines)
        abilities, spell, modes, residue, missing = parse_text(body, dsl)
        if residue or missing or spell is not None or modes is not None:
            return refused(residue, missing)
        if bar is None:
            out.extend(abilities)
            continue
        # A static under a bar lasts while the Class does: the readers' "indefinite" is written in the manifest's word.
        abilities = [{**a, "duration": rule["staticDuration"]}
                     if a.get("kind") == "static" and a.get("duration") == "indefinite" else a for a in abilities]
        keywords = extract_keywords([s for line in lines for s in split_sentences(line)], dsl)[0]
        if (int(bar.group("n")) != rule["firstLevel"] + i - 1 or not abilities or keywords
                or any(a.get("kind") not in rule["kinds"] or set(a) & set(rule["notUnder"]) for a in abilities)
                or any(a["kind"] == "static" and a.get("duration") != rule["staticDuration"] for a in abilities)):
            return refused([], [])
        out.append({"kind": rule["kind"], "level": int(bar.group("n")), "cost": bar.group("cost"),
                    "abilities": abilities})
    return out, None, None, [], []
