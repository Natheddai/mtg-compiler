"""Pattern parser, one part: rows that name a construct the schema has no node for. See `patterns.py`."""

from __future__ import annotations

import re

from . import amounts, batch4, dice, grants, prevention, spell_targets
from .version import dsl_at_least

# Missing-construct detectors: schema has NO node for these -> unparseable.
MISSING_PATTERNS: list[dict] = [
    {
        "id": "M01_x_cost",
        "regex": r"\bX\b",
        "construct": "variable_x",
        # From 0.17 this one form goes on to P053 (ruling f2076dc item 3); every other bare X stays here.
        "excepts": [
            # (regex, first DSL minor). P053's one counted cost form (ruling f2076dc item 3) ...
            (r"\A(?:(?!\bX\b)[^.])*?\bcosts? \{X\} less to cast, where X is the total mana value of "
             r"(?:(?!\bX\b)[^.,])+\.\Z", "0.17"),
            # ... and P054-P056's "where X is <computed amount>" forms (ruling 4e19593 item 2).
            (amounts.X_FORM, "0.18"),
        ],
        "proposedNodeShape": {
            "param": "xAmount",
            "params": {"x": "integer-or-variable"},
            "note": "needs variable/X cost + amount binding on costs and effects",
        },
    },
    {
        "id": "M02_kicker",
        "regex": r"\bKicker\b",
        "construct": "additional_cost_kicker",
        "proposedNodeShape": {
            "cost": "additionalCost",
            "params": {"kind": "kicker", "amount": "{...}"},
        },
    },
    {
        "id": "M03_replacement",
        "regex": r"\binstead\b",
        "regex02": r"\A(?!If ~ would die, exile it instead\.\Z).*\binstead\b",
        # Card batch 4 (DSL 0.28): the damage replacements and the redirect that `batch4.py` reads.
        "excepts": [(batch4.ADD_DAMAGE_REGEX, "0.28"), (batch4.LIFE_FLOOR_REGEX, "0.28"),
                    (batch4.CHOOSE_SOURCE_REGEX, "0.28")],
        "construct": "replacement_effect",
        "proposedNodeShape": {
            "node": "replaceEvent",
            "params": {"original": "<event>", "replacement": "<effect>"},
        },
    },
    {
        "id": "M04_would_replacement",
        "regex": r"\bwould\b.{0,40}\b(enters|enter|die|be destroyed|gain life)\b",
        "regex02": r"\A(?!If ~ would die, exile it instead\.\Z).*?\bwould\b.{0,40}\b(enters|enter|die|be destroyed|gain life)\b",
        "construct": "replacement_effect_would",
        "proposedNodeShape": {
            "node": "replaceEvent",
            "params": {"trigger": "<would-event>", "replacement": "<effect>"},
        },
    },
    {
        "id": "M05_commander",
        "regex": r"if you control (your |a )?commander",
        "regex02": r"(?<!enters the battlefield, )if you control (your |a )?commander",
        "construct": "condition_commander",
        "proposedNodeShape": {
            "condition": "controlsCommander",
            "params": {},
            "note": "schema 'controls' needs only permanent id; commander is a property",
        },
    },
    {
        "id": "M06_protection",
        "regex": r"[Pp]rotection from",
        "construct": "keyword_protection",
        # 0.25 (engine 0.3.36): P066/P067 read protection from colours and the commander quality; others refused there.
        "excepts": [(grants.STATIC_REGEX, "0.25"), (grants.KEYWORD_LINE_REGEX, "0.25")],
        "proposedNodeShape": {
            "keyword": "protection",
            "params": {"from": "<quality>"},
        },
    },
    {
        "id": "M07_sacrifice_cost",
        "regex": r"[Ss]acrifice (a|an|~|target)",
        "construct": "cost_sacrifice",
        # "When|Whenever ~ <event>, sacrifice ~." is a triggered `sacrifice` on self (0.20, P058), not a cost
        "excepts": [(r"^(?:When|Whenever) ~ [^,.\"]+, sacrifice ~\.?$", "0.20"),
                    # "~" as the only thing sacrificed, in an activated ability's cost, is the source (batch 8, 0.35)
                    (r"^(?![^\"]*[Ss]acrifice (?!~[,:]))[^:\"]*\bSacrifice ~(?:, [^:\"]*)?: [^\"]*$", "0.35")],
        "proposedNodeShape": {"cost": "sacrifice", "params": {"what": "<object>"}},
    },
    {
        "id": "M08_discard_cost",
        "regex": r"[Dd]iscard (a|~|your)",
        # Card batch 7 (DSL 0.35): a triggered sentence whose "discard a card" is an effect clause ("..., then discard a card.")
        # goes on to `batch6.read`; any other discard stays a missing cost.
        "excepts": [(r"^(?:When|Whenever|At the beginning)\b[^:\"]*, (?:then )?discard (?:a|one|two|three) cards?\.?$", "0.35")],
        "construct": "cost_discard",
        "proposedNodeShape": {"cost": "discard", "params": {"what": "<card>"}},
    },
    {
        "id": "M09_paylife_cost",
        "regex": r"[Pp]ay (\d+|X) life",
        "construct": "cost_payLife",
        "until": "0.15",     # parse_activation_costs reads "Pay N life" from 0.15 (P050); other sentences stay residue
        "proposedNodeShape": {"cost": "payLife", "params": {"amount": 0}},
    },
    {
        "id": "M10_single_pump_eot",
        "regex": r"[Tt]arget creature gets \+\d+/\+\d+ until end of turn",
        "construct": "effect_single_pump",
        # The whole sentence "Target creature gets +N/+M until end of turn." goes on to P065, which reads it where the
        # manifest has the spell row and refuses it by name (`spell_target_creature`) where not (ruling 26360b0).
        "excepts": [(spell_targets.REGEX, "0.14")],
        "proposedNodeShape": {
            "node": "pump",
            "params": {"target": "targetCreature", "power": 0, "toughness": 0,
                        "duration": "untilEndOfTurn"},
        },
    },
    {
        "id": "M11_fight",
        "regex": r"\bfights?\b (target|another)",
        "construct": "effect_fight",
        "proposedNodeShape": {
            "node": "fight",
            "params": {"first": "self", "second": "targetCreature"},
        },
    },
    {
        "id": "M12_search_library",
        "regex": r"[Ss]earch your library",
        "construct": "effect_tutor",
        "until": "0.15",     # the manifest declares `search` from 0.15 (P049-P051): not a missing node any more
        "proposedNodeShape": {
            "node": "searchLibrary",
            "params": {"destination": "hand|battlefield|...", "shuffle": True},
        },
    },
    {
        "id": "M13_tap_effect",
        "regex": "[Tt]ap (up to .*? )?target",
        "construct": "effect_tap",
        # 0.25 (engine 0.3.36): P073 reads "<costs>: Tap target <noun>.", alone or quoted in a P066 grant.
        "excepts": [(grants.TAP_REGEX, "0.25"), (grants.STATIC_REGEX, "0.25")],
        "proposedNodeShape": {"node": "tap", "params": {"target": "targetPermanent"}},
    },
    {
        "id": "M14_destroy_all",
        "regex": r"[Dd]estroy all",
        "regex02": r"[Dd]estroy all (?!creatures\.)",
        "construct": "effect_destroy_all",
        "proposedNodeShape": {
            "node": "destroyAll",
            "params": {"target": "eachCreature"},
        },
    },
    {
        "id": "M15_exile_all",
        "regex": r"[Ee]xile all",
        "construct": "effect_exile_all",
        "proposedNodeShape": {"node": "exileAll", "params": {"target": "eachCreature"}},
    },
    {
        # A die's result (CR 706.2-706.3): a results-table row, a trigger on a result, "the result", "the roll was".
        # Not in the engine (its O-32): a named refusal, never a guess (ruling ee377f7 item 2). `dice.RESULT`.
        "id": "M16_dice_result",
        "regex": dice.RESULT.pattern,
        "construct": "dice_result",
        "proposedNodeShape": {"note": "a die's result (results table, 'if the result is', 706.3) is not in the engine"},
    },
    {
        # "prevent all [combat] damage ..." in any wording, except the one sentence P062 reads (from 0.24). Named, never
        # guessed (ruling 6d18ab9 item 2). `prevention.NEIGHBOUR_REGEX`.
        "id": "M17_damage_prevention",
        "regex": prevention.NEIGHBOUR_REGEX,
        "excepts": [(prevention.SENTENCE_REGEX, "0.24")],
        "construct": "damage_prevention",
        "proposedNodeShape": {"note": prevention.NOTE},
    },
]


def match_missing(sentence: str, dsl: str = "0.1") -> dict | None:
    for pat in MISSING_PATTERNS:
        if "until" in pat and dsl_at_least(dsl, pat["until"]):
            continue                     # the engine has the node from this DSL minor on
        rx = pat["regex02"] if "regex02" in pat and dsl_at_least(dsl, "0.2") else pat["regex"]
        if any(dsl_at_least(dsl, since) and re.search(rx_, sentence.strip(), re.IGNORECASE)
               for rx_, since in pat.get("excepts", [])):
            continue
        if re.search(rx, sentence, re.IGNORECASE):
            return {
                "construct": pat["construct"],
                "oraclePhrase": sentence.strip(),
                "proposedNodeShape": pat["proposedNodeShape"],
            }
    return None
