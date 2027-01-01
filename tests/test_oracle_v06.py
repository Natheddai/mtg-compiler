"""Manifest oracle port (mtg_compiler/oracle_v06.py): ruling repin-0.3.1, commit 2.

(a) examples: the 30 contract examples are pre-0.6 files, so the oracle gives
    them no verdict (the engine's lowering is not in the contract). Their
    compiler-authored v0.6 translations, and the v0.6 behaviours the README
    states in prose, give the verdict the README states.
(b) a seeded 2,000-card random corpus with recorded verdicts (golden). The real
    cross-check needs the engine loader's verdicts on the same files.
(c) mutations: removing a manifest entry flips the verdict, so each table is
    read, not copied.
(d) engine 0.3.2/0.3.3 manifest rules (since, effect limits, cardFields, layout).
(e) schema first (engine F3): a schema-invalid file is Structure.
(f) the engine loader's verdicts on examples-v06 (the contract's lowered examples).
"""

import copy
import hashlib
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from mtg_compiler.oracle_v06 import (ManifestOracle, OracleScopeError, STRUCTURE,  # noqa: E402
                                     schema_first_verdicts)
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402
import oracle_gen  # noqa: E402

MANIFEST_PATH = ROOT / f"capabilities-{ENGINE_VERSION}.json"
MANIFEST = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
ORACLE = ManifestOracle(MANIFEST)
FIXTURE = json.loads((ROOT / "tests" / "fixtures" / "oracle_examples_v06.json").read_text(encoding="utf-8"))
ROWS = [json.loads(line) for line in oracle_gen.GOLDEN.read_text(encoding="utf-8").splitlines()]


def verdict(card, oracle=ORACLE):
    r = oracle.check(card)
    return (r.supported, r.cause)


def v06_file(card):
    return {"schemaVersion": "0.6", "cards": [card]}


def sel(pos, word):
    return json.loads(MANIFEST["v06"]["selector"]["shorthands"][pos][word])


# ============================================================ (a) examples

EXAMPLES = sorted((ROOT / "examples").glob("*.json"))


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.stem)
def test_pre_06_example_gets_no_verdict(path):
    doc = json.loads(path.read_text(encoding="utf-8"))
    with pytest.raises(OracleScopeError):
        ORACLE.check_file(doc)


def test_fixture_covers_every_example():
    assert {c["example"] for c in FIXTURE["cases"]} == {p.name for p in EXAMPLES}


@pytest.mark.parametrize("case", FIXTURE["cases"], ids=lambda c: f"{c['example']}:{c['variant']}")
def test_example_translation_verdict(case):
    want = (case["expect"]["supported"], case["expect"]["cause"])
    assert verdict(case["card"]) == want, case["basis"]
    assert [r.as_dict() for r in ORACLE.check_file(v06_file(case["card"]))][0]["supported"] is want[0]


# The README's v0.6 sections give no v0.6 card examples, only prose rules. Each
# row is one stated rule as a card (line numbers: schema/COMPILER_README.md).
YOU, TC, TA = sel("target", "you"), sel("target", "targetCreature"), sel("target", "targetAny")


def land(*abilities, **extra):
    return {"id": "l", "oracleId": "o-l", "name": "L", "types": ["Land"], "abilities": list(abilities), **extra}


def creature(*abilities, **extra):
    return {"id": "c", "oracleId": "o-c", "name": "C", "types": ["Creature"], "power": 1, "toughness": 1,
            "abilities": list(abilities), **extra}


def activated(costs, effect, **extra):
    return {"kind": "activated", "costs": costs, "effects": [effect], **extra}


DRAW = {"node": "draw", "count": 1, "target": YOU}
PING = {"node": "damage", "amount": 1, "target": TA}

README_RULES = [
    # selector constraint selfExcludes_ref: `self` and `ref` cannot share a selector
    ("selector self + ref", creature(activated([{"cost": "tap"}], {"node": "damage", "amount": 1,
        "target": {"self": True, "ref": "createdByPreviousEffect"}})), (False, "Constraint")),
    # L210-213: non-mana activated abilities use v06.activatedTargets
    ("L212 activated damage targetAny", creature(activated([{"cost": "tap"}], PING)), (True, None)),
    ("L212 activated draw to targetCreature", creature(activated([{"cost": "tap"}], {**DRAW, "target": TC})),
     (False, "Constraint")),
    # L214-216: 1..implementedCostsMax costs, each implemented, no kind twice
    ("L215 two different costs", creature(activated([{"cost": "tap"}, {"cost": "mana", "amount": "{1}"}], DRAW)),
     (True, None)),
    ("L215 the same cost kind twice", creature(activated([{"cost": "tap"}, {"cost": "tap"}], DRAW)),
     (False, "Unimplemented")),
    # L216-217: sacrifice/discard selectors are {self:true}; discard may take count
    ("L216 sacrifice self", creature(activated([{"cost": "sacrifice", "selector": {"self": True}}], DRAW)),
     (True, None)),
    ("L216 sacrifice another creature",
     creature(activated([{"cost": "sacrifice", "selector": {"of": "permanent", "types": ["Creature"]}}], DRAW)),
     (False, "Constraint")),
    ("L217 discard count", creature(activated([{"cost": "discard", "count": 1}], DRAW)), (True, None)),
    # L217-218: a cost the object can't pay where it is still loads (CR 118.3)
    ("L217 tap cost on a hand-zone ability", creature(activated([{"cost": "tap"}], DRAW, zone="hand")),
     (True, None)),
    # L219-220: timing / limit / zone / activateIf controls|controlsCommander
    ("L219 sorcery timing, once per turn", creature(activated([{"cost": "tap"}], DRAW, timing="sorcery",
                                                               limit="oncePerTurn")), (True, None)),
    ("L220 activateIf controlsCommander",
     creature(activated([{"cost": "tap"}], DRAW, activateIf={"condition": "controlsCommander"})), (True, None)),
    ("L220 activateIf controls",
     creature(activated([{"cost": "tap"}], DRAW, activateIf={"condition": "controls", "selector":
                                                            {"of": "permanent", "definition": "grizzly"}})),
     (True, None)),
    # L238-239: target-mode of:any is CR 115.4 "any target"
    ("L238 of:any in target mode is targetAny",
     {"id": "s", "oracleId": "o-s", "name": "S", "types": ["Instant"],
      "spell": {"targets": "targetAny", "effects": [{"node": "damage", "amount": 2, "target": TA}]}}, (True, None)),
    # targetModeNotOnCard: the random corpus regenerated at 0.3.26 no longer draws it
    ("targetModeNotOnCard: a target-mode card selector",
     {"id": "s", "oracleId": "o-s", "name": "S", "types": ["Instant"],
      "spell": {"targets": "targetAny", "effects": [{"node": "damage", "amount": 2,
                                                       "target": {"of": "card", "mode": "target"}}]}},
     (False, "Constraint")),
    # L265-266: x, count, statOf are well-formed but Unimplemented
    ("L265 fixed amount object", creature(activated([{"cost": "tap"}], {**DRAW, "count": {"kind": "fixed", "n": 2}})),
     (True, None)),
    ("L265 x amount", creature(activated([{"cost": "tap"}], {**DRAW, "count": {"kind": "x"}})),
     (False, "Unimplemented")),
    ("L265 count amount",
     creature(activated([{"cost": "tap"}], {**DRAW, "count": {"kind": "count", "of": {"of": "permanent"}}})),
     (False, "Unimplemented")),
    # L270-273: subtypes are a closed table; U+2019 normalizes to U+0027
    ("L272 Urza's (ASCII)", land(subtypes=["Urza's"]), (True, None)),
    ("L273 Urza’s (U+2019)", land(subtypes=["Urza’s"]), (True, None)),
    ("L270 a subtype outside the table", land(subtypes=["Test"]), (False, "Vocabulary")),
    # L274-277: constraints are data; a forbids rule fails whenever its if holds
    ("L276 sorcery timing from hand",
     creature(activated([{"cost": "tap"}], DRAW, timing="sorcery", zone="hand")), (False, "Constraint")),
    # L130-132 / unsupportedCardKeys and layouts
    ("L130 layout split", land(layout="split"), (False, "Unimplemented")),
    ("L132 modes present", land(modes={}), (False, "Unimplemented")),
    # L255-260: cause is the lowest-ranked failure in rejectionCauses order
    ("L256 Structure outranks Unimplemented", land(layout="split", supertypes=[3]), (False, "Structure")),
]


# A constraint of a later DSL, judged at the stamp it exists in (the random corpus regenerated at 0.3.27 no longer
# draws isDealtAndDealsDamage).
LATE_WITNESSES = [
    ({"id": "s", "oracleId": "o-s", "name": "S", "types": ["Creature"], "power": 1, "toughness": 1,
      "abilities": [{"kind": "triggered", "trigger": {"on": "isDealtDamage", "orOn": ["dealsDamage"],
                                                      "source": {"self": True}},
                     "effects": [{"node": "draw", "count": 1, "target": {"controller": "you", "of": "player"}}]}]},
     "0.23", (False, "Constraint")),
    # damageWatcherNotInOrOn: the random corpus regenerated at 0.3.30 no longer draws it.
    ({"id": "s2", "oracleId": "o-s2", "name": "S2", "types": ["Creature"], "power": 1, "toughness": 1,
      "abilities": [{"kind": "triggered", "trigger": {"on": "attacks", "orOn": ["dealsDamage"],
                                                      "source": {"of": "permanent", "controller": "you",
                                                                 "types": ["Creature"]}},
                     "effects": [{"node": "draw", "count": 1, "target": {"controller": "you", "of": "player"}}]}]},
     "0.23", (False, "Constraint")),
] + [
    # Engine 0.3.37 (v0.26): selfExcludes_anyOf / selfExcludes_attachedBy, the nested selectors' own constraints.
    ({"id": f"s-{f}", "oracleId": f"o-s-{f}", "name": f"S {f}", "types": ["Creature"], "power": 1, "toughness": 1,
      "abilities": [{"kind": "triggered", "trigger": {"on": "attacks", "source": {"self": True, f: v}},
                     "effects": [{"node": "draw", "count": 1, "target": {"controller": "you", "of": "player"}}]}]},
     "0.26", (False, "Constraint"))
    for f, v in (("anyOf", [{"types": ["Creature"]}, {"subtypes": ["Vehicle"]}]),
                 ("attachedBy", {"subtypes": ["Equipment"]}))
] + [
    # orOnDealsAndIsDealtDamage: the random corpus regenerated at 0.3.38 no longer draws it.
    ({"id": "s3", "oracleId": "o-s3", "name": "S3", "types": ["Creature"], "power": 1, "toughness": 1,
      "abilities": [{"kind": "triggered", "trigger": {"on": "attacks", "orOn": ["dealsDamage", "isDealtDamage"],
                                                      "source": {"self": True}},
                     "effects": [{"node": "draw", "count": 1, "target": {"controller": "you", "of": "player"}}]}]},
     "0.27", (False, "Constraint")),
    # dealsAndIsDealtDamage: the random corpus regenerated at 0.3.42 no longer draws it.
    ({"id": "s4", "oracleId": "o-s4", "name": "S4", "types": ["Creature"], "power": 1, "toughness": 1,
      "abilities": [{"kind": "triggered", "trigger": {"on": "dealsDamage", "orOn": ["isDealtDamage"],
                                                      "source": {"self": True}, "combat": True},
                     "effects": [{"node": "draw", "count": 1, "target": {"controller": "you", "of": "player"}}]}]},
     "0.37", (False, "Constraint")),
] + [
    # Engine 0.3.46 (v0.30): the `eventAmount` and `triggerPlayer` constraints, which the regenerated random corpus no
    # longer draws (each witness makes only the named constraint, or one more than the others, fire).
    ({"id": f"e{i}", "oracleId": f"o-e{i}", "name": f"E{i}", "types": ["Creature"], "power": 1, "toughness": 1,
      "abilities": [ab]}, "0.37", (False, "Constraint"))
    for i, ab in enumerate([
        {"kind": "triggered", "trigger": {"on": "attacks", "source": {"self": True}},                   # NeedsDamageEvent
         "effects": [{"node": "damage", "amount": {"kind": "eventAmount"}, "target": {"mode": "target", "of": "any"}}]},
        {"kind": "activated", "costs": [{"cost": "tap"}],                                              # NeedsTrigger
         "effects": [{"node": "damage", "amount": {"kind": "eventAmount"}, "target": {"mode": "target", "of": "any"}}]},
        {"kind": "triggered", "trigger": {"on": "dealsDamage", "source": {"self": True}},              # IsDamage
         "effects": [{"node": "gainLife", "amount": {"kind": "eventAmount"},
                      "target": {"controller": "you", "of": "player"}}]},
        {"kind": "triggered", "trigger": {"on": "dealsDamage", "orOn": ["attacks"], "source": {"self": True}},
         "effects": [{"node": "damage", "amount": {"kind": "eventAmount"},                              # NotWithOrOn
                      "target": {"mode": "target", "of": "any"}}]},
        {"kind": "triggered", "trigger": {"on": "dealsDamage", "orOn": ["dies"], "source": {"self": True}},
         "effects": [{"node": "damage", "amount": 1, "target": {"of": "player", "ref": "triggerPlayer"}}]},
    ])
]


@pytest.mark.parametrize("card,dsl,want", LATE_WITNESSES,
                         ids=["isDealtAndDealsDamage", "damageWatcherNotInOrOn", "selfExcludesAnyOf",
                              "selfExcludesAttachedBy", "orOnDealsAndIsDealtDamage", "dealsAndIsDealtDamage",
                              "eventAmountNeedsDamageEvent", "eventAmountNeedsTrigger", "eventAmountIsDamage",
                              "eventAmountNotWithOrOn", "triggerPlayerNotWithOrOn"])
def test_late_constraint_witness(card, dsl, want):
    r = ORACLE.check(card, dsl)
    assert (r.supported, r.cause) == want


@pytest.mark.parametrize("name,card,want", README_RULES, ids=[r[0] for r in README_RULES])
def test_readme_v06_rule(name, card, want):
    assert verdict(card) == want


# ============================================================ (b) random corpus golden

META = json.loads(oracle_gen.META.read_text(encoding="utf-8"))
SCHEMA_V06_DEFAULT = json.loads(oracle_gen.SCHEMA.read_text(encoding="utf-8"))


def test_corpus_is_pinned_to_the_vendored_manifest():
    assert META["manifest"] == MANIFEST_PATH.name
    assert META["manifestSha256"] == hashlib.sha256(MANIFEST_PATH.read_bytes()).hexdigest()
    assert (META["seed"], META["count"], len(ROWS)) == (oracle_gen.SEED, oracle_gen.COUNT, oracle_gen.COUNT)


def test_corpus_regenerates_byte_identically():
    files = oracle_gen.generate(MANIFEST)
    assert [r["file"] for r in ROWS] == files


def test_corpus_verdicts_match_golden():
    delta = []
    for r in ROWS:
        sv, got = schema_first_verdicts(ORACLE, r["file"], SCHEMA_V06_DEFAULT)
        got = got[0].as_dict()
        if (sv, got) != (r["schemaValid"], r["verdict"]):
            delta.append(f"#{r['n']}: {r['verdict']} -> {got}")
    assert not delta, "oracle verdict delta (regenerate with tests/oracle_gen.py --write):\n" + "\n".join(delta[:20])


def test_corpus_exercises_every_cause():
    causes = {r["verdict"]["cause"] for r in ROWS}
    assert set(MANIFEST["rejectionCauses"]) <= causes
    # 0.3.6 adds Enchantment to the types the generator can draw, so fewer random cards are single-typed.
    # 0.3.11 re-pin (schema v0.12) shifts the same seed's draws again (238 supported, was 251); no new
    # recognisers are responsible for the drop -- see the re-pin slice's coverage-delta report.
    # 0.3.30 re-pin (schema v0.23) adds `rollDice` to the effect lists the generator draws from, so the same seed
    # draws 222 supported (was 230+); the per-card corpus line did not change (re-pin alone, masked: 0 records).
    # 0.3.31 re-pin (schema v0.24): 221 supported (was 222); the one that flipped is the oracle's new delayed-trigger /
    # prevention check (manifest `delayedTriggers`, `prevention`), ported from the C# mirror.
    # 0.3.35 re-pin: 213 supported (was 226). `pump` joins the spell effects and two spellTriples rows join the
    # lists the generator draws from, so the same seed draws other cards: the 2000 cards of the 0.3.33 corpus
    # re-judged by this oracle flip none (checked in the re-pin's report).
    # 0.3.38 re-pin (schema v0.27): 196 supported (was 223). The generator draws from the new lists (transform, the
    # dfc layout, hybrid symbols, the new selector fields), so the same seed draws other cards; the 2000 cards of the
    # 0.3.37 corpus re-judged by this oracle at their 0.26 stamp flip none (I13; checked in the re-pin's report).
    # 0.3.51 re-pin (schema v0.35, C6): 169 supported (was 196). The generator draws from the new nodes, slots and
    # lists (discard, scry, results tables, additional costs, zone returns), so the same seed draws other cards; the 2000
    # cards of the 0.3.46 corpus re-judged by this oracle at their 0.30 stamp flip none (I13; checked in the report).
    # 0.3.54 re-pin (schema v0.37): 133 supported (was 143). The generator draws from the new lists, so the same seed
    # draws other cards; the 2000 cards of the 0.3.53 corpus re-judged by this oracle at their 0.36 stamp flip none, in
    # support or cause (I13; checked in the re-pin's report).
    # 0.3.58 re-pin (schema v0.41): 124 supported (was 133): the generator draws from the new lists.
    # 0.3.65 re-pin (schema v0.43): 115 supported (was 124): the generator draws from the new lists, so the same seed
    # draws other cards; the 2000 cards of the 0.3.60 corpus re-judged by this oracle at their 0.42 stamp flip none, in
    # support or cause (I13).
    assert sum(r["verdict"]["supported"] for r in ROWS) >= 115


def test_cross_check_is_still_pending():
    # Flip this when the engine's verdicts on the same files are recorded.
    assert META["engineVerdicts"] is None


# ============================================================ (c) mutations

SUPPORTED = [r["file"]["cards"][0] for r in ROWS if r["verdict"]["supported"]]
SUPPORTED += [c["card"] for c in FIXTURE["cases"] if c["expect"]["supported"]]
SUPPORTED += [card for _, card, want in README_RULES if want[0]]
# Hand witnesses for entries the random corpus rarely reaches.
SUPPORTED += [{"id": "kw", "oracleId": "o-kw", "name": "KW", "types": ["Creature"], "power": 1, "toughness": 1,
               "keywords": [k]} for k in ("menace", "shroud")]
SUPPORTED += [
    {"id": "w1", "oracleId": "o-w1", "name": "W1", "types": ["Sorcery"],
     "spell": {"targets": "targetPlayer", "effects": [{"node": "loseLife", "amount": 1,
                                                      "target": sel("target", "targetPlayer")}]}},
    # spellTriples[damage/eachPlayer/none] and [damage/targetPlayer/targetPlayer]: the random corpus
    # rarely draws a damage-to-player(s) spell shape, so hand-witness both.
    {"id": "w2", "oracleId": "o-w2", "name": "W2", "types": ["Sorcery"],
     "spell": {"targets": "none", "effects": [{"node": "damage", "amount": 1,
                                                "target": sel("target", "eachPlayer")}]}},
    {"id": "w3", "oracleId": "o-w3", "name": "W3", "types": ["Instant"],
     "spell": {"targets": "targetPlayer", "effects": [{"node": "damage", "amount": 1,
                                                        "target": sel("target", "targetPlayer")}]}},
    # spellTriples[damage/targetOpponent/targetOpponent] and [damage/you/none]: the random corpus regenerated
    # at 0.3.21 no longer draws these two either.
    {"id": "w4", "oracleId": "o-w4", "name": "W4", "types": ["Sorcery"],
     "spell": {"targets": "targetOpponent", "effects": [{"node": "damage", "amount": 1,
                                                          "target": sel("target", "targetOpponent")}]}},
    {"id": "w10", "oracleId": "o-w10", "name": "W10", "types": ["Sorcery"],
     "spell": {"targets": "targetOpponent", "effects": [{"node": "loseLife", "amount": 1,
                                                          "target": sel("target", "targetOpponent")}]}},
    {"id": "w5", "oracleId": "o-w5", "name": "W5", "types": ["Sorcery"],
     "spell": {"targets": "none", "effects": [{"node": "damage", "amount": 1,
                                                "target": sel("target", "you")}]}},
    # spellTriples[loseLife/eachPlayer/none]: the random corpus regenerated at 0.3.22 no longer draws it.
    {"id": "w6", "oracleId": "o-w6", "name": "W6", "types": ["Sorcery"],
     "spell": {"targets": "none", "effects": [{"node": "loseLife", "amount": 1,
                                                "target": sel("target", "eachPlayer")}]}},
    # spellTriples[createToken/eachPlayer/none]: the random corpus regenerated at 0.3.29 no longer draws it.
    {"id": "w11", "oracleId": "o-w11", "name": "W11", "types": ["Sorcery"],
     "spell": {"targets": "none", "effects": [{"node": "createToken", "name": "T", "power": 1, "toughness": 1,
                                                "types": ["Creature"], "target": sel("target", "eachPlayer")}]}},
    # spellTriples[createToken/you/none] and activated addCounters/targetCreature: the random corpus regenerated at
    # 0.3.30 no longer draws them.
    {"id": "w12", "oracleId": "o-w12", "name": "W12", "types": ["Sorcery"],
     "spell": {"targets": "none", "effects": [{"node": "createToken", "name": "T", "power": 1, "toughness": 1,
                                                "types": ["Creature"], "target": sel("target", "you")}]}},
    {"id": "w13", "oracleId": "o-w13", "name": "W13", "types": ["Creature"], "power": 1, "toughness": 1,
     "abilities": [{"kind": "activated", "costs": [{"cost": "tap"}],
                    "effects": [{"node": "addCounters", "kind": "p1p1", "count": 1,
                                 "target": sel("target", "targetCreature")}]}]},
    # shorthands.triggerSource.you: the random corpus regenerated at 0.3.25 no longer draws it.
    {"id": "w7", "oracleId": "o-w7", "name": "W7", "types": ["Creature"], "power": 1, "toughness": 1,
     "abilities": [{"kind": "triggered", "trigger": {"on": "upkeep", "source": sel("triggerSource", "you")},
                    "effects": [{"node": "draw", "count": 1, "target": {"controller": "you", "of": "player"}}]}]},
    # triggered `search` (effectsImplemented) and staticAffected.equippedCreature: the random corpus regenerated at
    # 0.3.26 no longer draws them.
    {"id": "w8", "oracleId": "o-w8", "name": "W8", "types": ["Creature"], "power": 1, "toughness": 1,
     "abilities": [{"kind": "triggered", "trigger": {"on": "upkeep", "source": sel("triggerSource", "you")},
                    "effects": [{"node": "search", "filter": {"of": "card", "types": ["Land"]},
                                 "destination": "hand", "shuffle": "after"}]}]},
    {"id": "w9", "oracleId": "o-w9", "name": "W9", "types": ["Artifact"], "subtypes": ["Equipment"],
     "abilities": [{"kind": "static", "static": "modifyPT", "power": 1, "toughness": 1, "duration": "indefinite",
                    "affected": sel("staticAffected", "equippedCreature")}]},
    creature({"kind": "triggered", "trigger": {"on": "upkeep", "source": sel("triggerSource", "each")},
              "effects": [{"node": "loseLife", "amount": 1, "target": sel("target", "eachPlayer")}]}),
    creature(activated([{"cost": "tap"}], {"node": "loseLife", "amount": 1, "target": sel("target", "eachOpponent")})),
    # spellTriples[loseLife/you/none]: the random corpus regenerated at 0.3.35 no longer draws it.
    {"id": "w16", "oracleId": "o-w16", "name": "W16", "types": ["Sorcery"],
     "spell": {"targets": "none", "effects": [{"node": "loseLife", "amount": 1, "target": sel("target", "you")}]}},
    # Engine 0.3.35: spellTriples[pump/targetCreature/targetCreature] (and spell effectsImplemented pump) and
    # [grantKeyword/targetCreature/targetCreature]; new, so no corpus row is pinned to them yet.
    {"id": "w14", "oracleId": "o-w14", "name": "W14", "types": ["Instant"],
     "spell": {"targets": "targetCreature", "effects": [{"node": "pump", "power": 3, "toughness": 3,
                                                         "duration": "untilEndOfTurn",
                                                         "target": sel("target", "targetCreature")}]}},
    {"id": "w15", "oracleId": "o-w15", "name": "W15", "types": ["Instant"],
     "spell": {"targets": "targetCreature", "effects": [{"node": "grantKeyword", "keywords": ["indestructible"],
                                                         "duration": "untilEndOfTurn",
                                                         "target": sel("target", "targetCreature")}]}},
    # Engine 0.3.52: `scry` is in the spell effectsImplemented (new; no corpus row is pinned to it yet).
    {"id": "w16", "oracleId": "o-w16", "name": "W16", "types": ["Sorcery"],
     "spell": {"targets": "none", "effects": [{"node": "scry", "target": {"controller": "you", "of": "player"}, "count": 2}]}},
]
# Engine 0.3.65 (v0.43): entries the random corpus no longer draws (two keywords), a spell `exileTop`, and the spell
# target word targetArtifactOrEnchantment.
SUPPORTED += [creature(keywords=["trample", "storied"]), creature(keywords=["cant_block"]),
              {"id": "w24", "oracleId": "o-w24", "name": "W24", "types": ["Sorcery"],
               "spell": {"targets": "none", "effects": [{"node": "exileTop", "count": 1, "target": YOU,
                                                         "play": "untilEndOfTurn"}]}},
              {"id": "w25", "oracleId": "o-w25", "name": "W25", "types": ["Sorcery"], "manaCost": "{X}{G}",
               "spell": {"targets": "targetArtifactOrEnchantment", "effects": [
                   {"node": "destroy", "target": {"mode": "target", "of": "permanent",
                                                  "anyTypes": ["Artifact", "Enchantment"],
                                                  "quantity": {"kind": "upTo", "n": {"kind": "x"}}}}]}}]
SUPPORTED += [creature(activated([{"cost": "tap"}], {"node": n, "amount": 1, "target": sel("target", w)}))
              for n in ("damage", "gainLife", "loseLife") for w in MANIFEST["v06"]["activatedTargets"][n]]
# Engine 0.3.30 (v0.23): `rollDice` in an activated ability, one witness per word it lists.
SUPPORTED += [creature(activated([{"cost": "tap"}], {"node": "rollDice", "sides": 20, "target": sel("target", w)}))
              for w in MANIFEST["v06"]["activatedTargets"].get("rollDice", [])]
# Engine 0.3.5 (AE) entries the random corpus does not reach: the loseLife trigger shapes, the equip
# keyword with each implemented keyword cost, and `attach` with each of its targets.
# Engine 0.3.28: a triggered `attach` has two slots, a chosen `attachment` and the `to` word the manifest lists.
_TRIGGER_ATTACH = {"of": "permanent", "mode": "target", "controller": "you", "subtypes": ["Equipment"]}
# E10 (engine 0.3.59, manifest eventReferences): "it" needs an event that supplies it, from a source that is not self.
_IT_EVENT = {"on": "entersBattlefield", "source": {"of": "permanent", "types": ["Creature"]}}
SUPPORTED += [creature({"kind": "triggered", "trigger": _IT_EVENT,
                        "effects": [{"node": "attach", "attachment": _TRIGGER_ATTACH, "to": sel("target", w)}]})
              for w in MANIFEST["v06"]["triggerShapes"].get("attach", [])]
# Engine 0.3.37 (v0.26): spellTriples[damage/targetCreature/targetCreature] (the random corpus regenerated at 0.3.37
# no longer draws it) and the triggered damage `source` word `triggerObject` (v06.selector.shorthands.effectSource).
SUPPORTED += [
    {"id": "w17", "oracleId": "o-w17", "name": "W17", "types": ["Instant"],
     "spell": {"targets": "targetCreature", "effects": [{"node": "damage", "amount": 2,
                                                         "target": sel("target", "targetCreature")}]}},
    creature({"kind": "triggered", "trigger": {"on": "isDealtDamage", "source": {"of": "permanent", "types": ["Creature"]}},
              "effects": [{"node": "damage", "amount": 1, "source": sel("effectSource", "triggerObject"),
                           "target": sel("target", "you")}]}),
]
# Engine 0.3.51 (v0.35, C6): entries the regenerated random corpus no longer draws: an activated `destroy` on each of its
# words and an activated `search`, a triggered `moveZone` (a card in your graveyard, zoneReturns.graveyardCard), a spell
# grantKeyword on `targetArtifactOrCreature`, and the blink pair with `movedByPreviousEffect` (zoneReturns.returnMoved).
SUPPORTED += [creature(activated([{"cost": "tap"}], {"node": "destroy", "target": sel("target", w)}))
              for w in MANIFEST["v06"]["activatedTargets"].get("destroy", [])]
SUPPORTED += [
    creature(activated([{"cost": "tap"}], {"node": "search", "filter": {"of": "card", "types": ["Land"]},
                                           "destination": "hand", "shuffle": "after"})),
    creature({"kind": "triggered", "trigger": {"on": "upkeep", "source": sel("triggerSource", "you")},
              "effects": [{"node": "moveZone", "destination": "hand",
                           "target": {"of": "card", "mode": "target", "controller": "you", "zone": "graveyard",
                                      "types": ["Creature"]}}]}),
    {"id": "w21", "oracleId": "o-w21", "name": "W21", "types": ["Instant"],
     "spell": {"targets": "targetArtifactOrCreature", "effects": [
         {"node": "grantKeyword", "keyword": "hexproof", "duration": "untilEndOfTurn",
          "target": sel("target", "targetArtifactOrCreature")}]}},
    {"id": "w22", "oracleId": "o-w22", "name": "W22", "types": ["Instant"],
     "spell": {"targets": "targetCreatureYouControl", "effects": [
         {"node": "moveZone", "destination": "exile", "target": sel("target", "targetCreatureYouControl")},
         {"node": "moveZone", "destination": "battlefield", "under": "owner", "delayUntil": "endStep",
          "target": sel("target", "movedByPreviousEffect")}]}},
]
# Engine 0.3.37 (v0.26): `triggerPlayer` needs a player event (constraint triggerPlayerNeedsPlayerEvent), so its
# witness fires on castSpell (manifest castSource); `addCounters` takes a counter `kind` and a `count`.
SUPPORTED += [creature({"kind": "triggered",
                        "trigger": ({"on": "castSpell", "source": {"of": "spell"}} if w == "triggerPlayer" else
                                    _IT_EVENT),
                        "effects": [{"node": n, **({"power": 1, "toughness": 1} if n == "pump" else
                                                   {"kind": "p1p1", "count": 1} if n == "addCounters" else
                                                   {"name": "T", "power": 1, "toughness": 1, "types": ["Creature"]}
                                                   if n == "createToken" else
                                                   {} if n in ("sacrifice", "destroy", "transform", "untap") else
                                                   # 0.3.42 (v0.28): mustBlock names the attacker it must block
                                                   {"attacker": {"of": "permanent", "ref": "triggerObject"}}
                                                   if n == "mustBlock" else
                                                   {"keyword": "flying"} if n == "grantKeyword" else
                                                   {"sides": 20} if n == "rollDice" else
                                                   {"from": "hand", "optional": True} if n == "castFree" else   # 0.44
                                                   {("count" if n in ("draw", "scry", "exileTop") else "amount"): 1}),   # scry: `count` from 0.3.50; exileTop from 0.3.61
                                    **({"color": "R"} if n == "addMana" else {}), "target": sel("target", w)}]})
              for n, words in MANIFEST["v06"]["triggerShapes"].items() if n != "attach" for w in words]
# Engine 0.3.8 (E2): one witness per `damageRecipient` word, judged at the manifest's own DSL (0.10).
SUPPORTED += [creature({"kind": "triggered", "trigger": {"on": "dealsDamage", "source": {"self": True}, "combat": True,
                                                         "recipient": json.loads(j)}, "effects": [DRAW]})
              for j in MANIFEST["v06"]["selector"]["shorthands"]["damageRecipient"].values()]


def _cost_object(kind):
    """A cost object with its required params filled by an example of the right type."""
    obj = {"cost": kind}
    for name, prm in MANIFEST["v06"]["costs"]["kinds"][kind]["params"].items():
        if prm.get("required"):
            t = prm["type"]
            obj[name] = ("{1}" if t == "mana" else {"self": True} if t == "selector"
                         else prm.get("min", 1) if t == "int" else prm["values"][0] if t == "enum" else "x")
    return obj


EQUIPMENT = {"id": "e", "oracleId": "o-e", "name": "E", "types": ["Artifact"], "subtypes": ["Equipment"]}
SUPPORTED += [{**EQUIPMENT, "abilities": [{"kind": "keyword", "keyword": "equip", "costs": [_cost_object(k)]}]}
              for k in MANIFEST["v06"]["abilityKinds"]["keyword"]["costsImplemented"]]
SUPPORTED += [{**EQUIPMENT, "abilities": [activated([{"cost": "mana", "amount": "{2}"}],
                                                    {"node": "attach", "attachment": sel("attachment", "self"),
                                                     "to": sel("target", w)})]}
              for w in MANIFEST["v06"]["activatedTargets"]["attach"]]
# Nodes with `since` (engine 0.3.2: pump, grantKeyword, gainControl) exist only in
# files stamped 0.7+, so every witness is judged at the manifest's own DSL.
LATEST = MANIFEST["dsl"]
_SINCE_ARGS = {"pump": {"power": 1, "toughness": 1}, "grantKeyword": {"keyword": "flying"}, "gainControl": {}}
SUPPORTED += [creature(activated([{"cost": "tap"}], {"node": n, "target": sel("target", w), **_SINCE_ARGS[n]}))
              for n in _SINCE_ARGS for w in MANIFEST["v06"]["activatedTargets"].get(n, [])]
# Engine 0.3.38 (v0.27): an activated `tap` on its target word (the regenerated random corpus no longer draws it), and
# a double-faced card (layout dfc, manifest v06.dfc: each face judged as a card; the back has no mana cost).
SUPPORTED += [creature(activated([{"cost": "tap"}], {"node": "tap", "target": sel("target", w)}))
              for w in MANIFEST["v06"]["activatedTargets"].get("tap", [])]
SUPPORTED += [{"id": "w18", "oracleId": "o-w18", "name": "W18", "layout": "dfc", "colorIdentity": ["R"], "faces": [
    {"name": "W18 Front", "manaCost": "{R}", "types": ["Enchantment"]},
    {"name": "W18 Back", "types": ["Land"], "abilities": [{"kind": "activated", "costs": [{"cost": "tap"}],
                                                           "effects": [{"node": "addMana", "color": "R",
                                                                        "target": {"of": "player", "controller": "you"}}]}]}]}]
# Engine 0.3.42 (v0.28): entries the regenerated random corpus no longer draws: an activated `preventDamage` on its
# target word, a triggered `additionalCombatPhase` and `castFromGraveyard` (a chosen card in your graveyard, manifest
# triggerTarget.graveyardCard), and spellTriples[createToken/eachOpponent/none].
SUPPORTED += [creature(activated([{"cost": "tap"}], {"node": "preventDamage", "amount": 1, "target": sel("target", w)}))
              for w in MANIFEST["v06"]["activatedTargets"].get("preventDamage", [])]
SUPPORTED += [creature({"kind": "triggered", "trigger": {"on": "attacks", "source": {"self": True}},
                        "effects": [{"node": "additionalCombatPhase"}]}),
              creature({"kind": "triggered", "trigger": {"on": "attacks", "source": {"self": True}},
                        "effects": [{"node": "castFromGraveyard", "duration": "untilEndOfTurn",
                                     "target": {"of": "card", "mode": "target", "controller": "you",
                                                "zone": "graveyard", "types": ["Enchantment"]}}]}),
              {"id": "w19", "oracleId": "o-w19", "name": "W19", "types": ["Sorcery"],
               "spell": {"targets": "none", "effects": [{"node": "createToken", "target": sel("target", "eachOpponent"),
                                                         "name": "T", "power": 1, "toughness": 1,
                                                         "types": ["Creature"]}]}}]
_bad = [(c.get("name"), ORACLE.check(c, LATEST).cause) for c in SUPPORTED if not ORACLE.check(c, LATEST).supported]
# Engine 0.3.46 (v0.30): entries the regenerated random corpus no longer draws: an activated `chooseSource` on its target word,
# and the spell shorthand `targetController` (the second effect of an effect list: Swords to Plowshares).
SUPPORTED += [creature(activated([{"cost": "tap"}], {"node": "chooseSource", "target": sel("target", w)}))
              for w in MANIFEST["v06"]["activatedTargets"].get("chooseSource", [])]
SUPPORTED += [{"id": "w20", "oracleId": "o-w20", "name": "W20", "types": ["Instant"],
               "spell": {"targets": "targetCreature", "effects": [
                   {"node": "moveZone", "target": sel("target", "targetCreature"), "destination": "exile"},
                   {"node": "gainLife", "target": sel("target", "targetController"),
                    "amount": {"kind": "statOf", "stat": "power", "of": "target"}}]}}]
# Engine 0.3.55 (v0.38): entries the regenerated random corpus no longer draws: an activated `createToken` for you, and a
# spell `search` of your library.
SUPPORTED += [creature(activated([{"cost": "tap"}], {"node": "createToken", "target": YOU, "name": "T", "power": 1,
                                                     "toughness": 1, "types": ["Creature"]})),
              {"id": "w23", "oracleId": "o-w23", "name": "W23", "types": ["Sorcery"],
               "spell": {"targets": "none", "effects": [{"node": "search", "filter": {"of": "card", "types": ["Land"]},
                                                         "destination": "hand", "shuffle": "beforePlacing"}]}}]
_bad = [(c.get("name"), ORACLE.check(c, LATEST).cause) for c in SUPPORTED if not ORACLE.check(c, LATEST).supported]
assert not _bad, _bad

# Engine 0.3.67 (v0.44): the new nodes and the new spell word, and entries the regenerated corpus no longer draws.
_CAST = {"node": "castFree", "from": "hand", "optional": True, "target": YOU}
_EXILE = {"node": "exileTop", "count": 1, "target": YOU}
_FOR_LAND = next(x for x in MANIFEST["v06"]["abilityShapes"]["shapes"] if x["name"] == "exileTargetForLand")
SUPPORTED += [creature(activated([{"cost": "tap"}], _CAST)), creature(activated([{"cost": "tap"}], _EXILE)),
              {"id": "w24", "oracleId": "o-w24", "name": "W24", "types": ["Sorcery"],
               "spell": {"targets": "none", "effects": [_CAST]}},
              {"id": "w25", "oracleId": "o-w25", "name": "W25", "types": ["Sorcery"],
               "spell": {"targets": _FOR_LAND["targets"], "effects": _FOR_LAND["effects"]}},
              {**creature(), "keywords": ["first_strike"]}, {**creature(), "keywords": ["flash"]},
              {"id": "w26", "oracleId": "o-w26", "name": "W26", "types": ["Sorcery"], "manaCost": "{4}{G}",
               "keywords": ["convoke"], "spell": {"targets": "none", "effects": [
                   {"node": "draw", "count": 1, "target": YOU}]}}]
_bad = [(c.get("name"), ORACLE.check(c, LATEST).cause) for c in SUPPORTED if not ORACLE.check(c, LATEST).supported]
assert not _bad, _bad

# Engine 0.3.13: the adventure layout is only supported on a card that carries the `adventure` object.
SUPPORTED += [{**creature(), "layout": "adventure", "adventure": {
    "name": "A", "manaCost": "{W}", "types": ["Instant"], "subtypes": ["Adventure"],
    "spell": {"targets": "none", "effects": [{"node": "gainLife", "amount": 1,
                                               "target": {"controller": "you", "of": "player"}}]}}}]
# Entries the 0.3.3 oracle does not read, so no removal can flip a verdict: the
# C# judges every activated node, addMana included, by activatedTargets only.
# 0.3.76: the word is used only by a spell group, which is judged whole by its shape, not by the shorthand table.
NOT_READ = {'v06.selector.shorthands.target.targetArtifactEnchantmentOrTappedCreature',
            'activatedShapes[{"cost": "tap", "node": "addMana", "target": "you"}]',
            # Engine 0.3.53: a triggered damage on a chosen target is also a list of one (`triggerListTarget`), so
            # removing the `triggerShapes` word alone refuses nothing.
            'v06.triggerShapes.damage["targetAny"]',
            'v06.triggerShapes.damage["targetCreature"]',
            # Engine 0.3.52: `scry` is in the spell effectsImplemented, but its only spell shape (`scry.you`) is in
            # `effectLists.singles`, so a scry spell is judged as a list of one and the entry is never consulted.
            'v06.abilityKinds.spell.effectsImplemented["scry"]',
            # Engine 0.3.65: the same for `exileTop` (its spell shape is in `effectLists`), and the spell word
            # targetArtifactOrEnchantment is only the `targets` of the destroyUpToX shape, whose selector carries a
            # quantity and so is not the shorthand.
            'v06.abilityKinds.spell.effectsImplemented["exileTop"]',
            'v06.selector.shorthands.target.targetArtifactOrEnchantment',
            # Engine 0.3.67: the same for a spell `castFree` (`effectLists.singles`) and for the spell word
            # targetCreatureYouDontControl, which is only the `targets` of the exileTargetForLand shape.
            'v06.abilityKinds.spell.effectsImplemented["castFree"]',
            'v06.selector.shorthands.target.targetCreatureYouDontControl',
            # Engine 0.3.38 (v0.27): `eachCreatureOpponentsControl` is an alias (v06.selector.aliases) of the `each`
            # selector, which `v06.eachTarget` reads with no word from 0.27; the word and its spell triple are read only
            # in older files (README "Alias"), so removing them flips nothing at the manifest's own DSL.
            'v06.selector.shorthands.target.eachCreatureOpponentsControl',
            'spellTriples[{"node": "damage", "target": "eachCreatureOpponentsControl", "targets": "none"}]',
            # A dfc card is judged by `v06.dfc` (C# Dfc) before the card's `layout` is read; the `layouts` entry is
            # read only by a dfc card stamped before dfc's `since` (Unimplemented, not Vocabulary).
            'layouts["dfc"]',
            # Engine 0.3.49 (manifest v06.zoneReturns): a triggered moveZone is a zone return, judged whole by
            # `v06.zoneReturns` before the effectsImplemented table is read (C# order), and no other triggered moveZone has
            # a shape (triggerShapes lists none), so removing the entry flips nothing at the manifest's own DSL.
            'v06.abilityKinds.triggered.effectsImplemented["moveZone"]'}


def _entries(m):
    """(label, remover) for every entry of every permissive table the oracle reads."""
    V = m["v06"]

    def from_list(label, get):
        for i, x in enumerate(get(m)):
            yield f"{label}[{json.dumps(x)}]", lambda mm, i=i, get=get: get(mm).pop(i)

    yield from from_list("cardTypes", lambda d: d["cardTypes"])
    yield from from_list("keywords", lambda d: d["keywords"])
    yield from from_list("layouts", lambda d: d["layouts"])
    yield from from_list("spellTriples", lambda d: d["spellTriples"])
    yield from from_list("activatedShapes", lambda d: d["activatedShapes"])
    for n in V["triggerShapes"]:
        yield from from_list(f"v06.triggerShapes.{n}", lambda d, n=n: d["v06"]["triggerShapes"][n])
    for n in V["activatedTargets"]:
        yield from from_list(f"v06.activatedTargets.{n}", lambda d, n=n: d["v06"]["activatedTargets"][n])
    for k, spec in V["abilityKinds"].items():
        for key in ("effectsImplemented", "costsImplemented"):
            yield from from_list(f"v06.abilityKinds.{k}.{key}",
                                 lambda d, k=k, key=key: d["v06"]["abilityKinds"][k][key])
    for p, words in V["selector"]["shorthands"].items():
        for w in words:
            yield f"v06.selector.shorthands.{p}.{w}", lambda mm, p=p, w=w: mm["v06"]["selector"]["shorthands"][p].pop(w)


# Engine 0.3.53 (v0.36): entries the regenerated random corpus no longer draws, witnessed by cards from the previous
# corpus plus the new triggered tap and targeted damage.
SUPPORTED += json.loads((ROOT / "tests" / "fixtures" / "oracle_v06_witnesses.json").read_text(encoding="utf-8"))


# Engine 0.3.60: the regenerated random corpus no longer draws this keyword.
SUPPORTED += [{**creature(), "keywords": ["cant_be_blocked"]}]
# Engine 0.3.78: nor these two.
SUPPORTED += [{**creature(), "keywords": [k]} for k in ("changeling", "lifelink")]


# Engine 0.3.76 (0.46): entries the regenerated random corpus does not draw, and the planeswalker card rules.
_LOYAL = [{"cost": "loyalty", "amount": 1}]
PLANESWALKER = {"id": "pw", "oracleId": "o-pw", "name": "PW", "types": ["Planeswalker"], "loyalty": 3, "abilities": [
    activated(_LOYAL, DRAW), activated(_LOYAL, {"node": "proliferate"})]}
SUPPORTED += [PLANESWALKER,
              creature(activated([{"cost": "exile", "selector": {"self": True}}], DRAW)),
              creature(activated([{"cost": "tap"}], {"node": "proliferate"})),
              creature({"kind": "static", "static": "removeAllAbilities", "duration": "whileSourceRemains",
                        "affected": sel("staticAffected", "otherCreaturesYouControl")})]
SUPPORTED += [{"id": "w28", "oracleId": "o-w28", "name": "W28", "types": ["Sorcery"], "spell": {
    "targets": "targetArtifactEnchantmentOrTappedCreature", "effects": [
        {"node": "destroy", "target": {"mode": "target", "of": "permanent", "quantity": {"kind": "upTo", "n": 1},
                                       "anyOf": [{"types": ["Artifact"]}, {"types": ["Enchantment"]},
                                                 {"types": ["Creature"], "state": ["tapped"]}]}},
        {"node": "createToken", "name": "T", "types": ["Creature"], "subtypes": ["Spirit"], "power": 1, "toughness": 1,
         "colors": ["W"], "keywords": ["flying"], "count": 1, "target": YOU,
         "if": {"condition": "controlsEach", "types": ["Artifact"]}}]}}]
PW_WITH_SPELL = {"id": "pws", "oracleId": "o-pws", "name": "PWS", "types": ["Planeswalker"], "loyalty": 3,
                 "spell": {"targets": "none", "effects": [{"node": "gainLife", "amount": 1,
                                                           "target": {"controller": "you", "of": "player"}}]}}


# Engine 0.3.78 (D112-D114): an equip ability's own discount, a granted one, mana values of spells, and sneak.
_OFF = {"direction": "reduce", "amount": {"mana": "{3}"}, "ifMonarch": True}
_EQUIP_OFF = {**EQUIPMENT, "abilities": [{"kind": "keyword", "keyword": "equip", "costs": [_cost_object("mana")],
                                          "costModifier": _OFF}]}
_BY_MANA_VALUE = creature({"kind": "static", "static": "castFromGraveyard", "players": "you", "during": "yourTurn",
                           "withCounter": "finality", "duration": "whileSourceRemains",
                           "spells": {"of": "spell", "anyOf": [{"stats": [{"stat": s, "op": "<=", "value": 1}]}
                                                              for s in ("power", "manaValue")]}})
E378_WITNESSES = [
    (_EQUIP_OFF, True),
    ({**EQUIPMENT, "abilities": [{**_EQUIP_OFF["abilities"][0], "costModifier": {**_OFF, "direction": "sideways"}}]},
     False),
    ({**creature(), "sneak": "{2}{W}"}, True),
    ({**creature(), "sneak": "{X}{W}"}, False),
    ({**creature(), "types": ["Artifact"], "sneak": "{2}{W}"}, False),
    (_BY_MANA_VALUE, False),
]


@pytest.mark.parametrize("card,supported", E378_WITNESSES,
                         ids=["equipOff", "equipOffBadDirection", "sneak", "sneakX", "sneakArtifact", "manaValue"])
def test_engine_0378_witness(card, supported):
    assert ORACLE.check(card, LATEST).supported is supported, ORACLE.check(card, LATEST).cause


# Engine 0.3.81/0.3.82 (D118, D119): Sagas, and a creature with a prepare spell.
_CHAPTER = {"kind": "chapter", "chapters": [1], "effects": [DRAW]}
_SAGA = {"id": "sg", "oracleId": "o-sg", "name": "SG", "types": ["Enchantment"], "subtypes": ["Saga"],
         "abilities": [_CHAPTER]}
_COUNT = {"condition": "graveyardCount", "selector": {"of": "card", "zone": "graveyard", "controller": "you"},
          "atLeast": 3}
_PREPARES = {"kind": "triggered", "trigger": {"on": "upkeep", "source": {"controller": "you", "of": "any"}},
             "interveningIf": _COUNT, "effects": [{"node": "becomePrepared", "target": {"self": True}}]}
_HALF = {"name": "Half", "manaCost": "{1}", "types": ["Sorcery"], "spell": {"targets": "none", "effects": [DRAW]}}
_PREPARED = {**creature(_PREPARES), "layout": "prepare", "prepare": _HALF}
SUPPORTED += [_SAGA, _PREPARED]
# Engine 0.3.91 (0.50): nor these two, a spell `cantCast` and grantKeywordsNotActivated (lifted at 0.50).
SUPPORTED += [{"id": "w29", "oracleId": "o-w29", "name": "W29", "types": ["Instant"], "spell": {
    "targets": "none", "effects": [{"node": "cantCast", "players": "opponents", "duration": "untilEndOfTurn"}]}}]
_KEYS = creature(activated([{"cost": "tap"}], {"node": "grantKeyword", "keywords": ["flying", "haste"],
                                               "duration": "untilEndOfTurn", "target": {"self": True}}))
# The regenerated random corpus no longer draws leavesGraveyardHasNoTriggerObject.
_LEFT = creature({"kind": "triggered", "trigger": {"on": "leavesGraveyard", "source": {"of": "card", "controller": "you"}},
                  "effects": [{"node": "moveZone", "destination": "exile", "target": {"ref": "triggerObject"}}]})
E382_WITNESSES = [
    (_SAGA, True),
    ({**_SAGA, "abilities": [{**_CHAPTER, "chapters": [2]}]}, False),
    ({**_SAGA, "subtypes": []}, False),
    (_PREPARED, True),
    ({**_PREPARED, "prepare": {**_HALF, "manaCost": "{X}"}}, False),
    ({**_PREPARED, "types": ["Land"]}, False),
]


@pytest.mark.parametrize("card,supported", E382_WITNESSES,
                         ids=["saga", "sagaGap", "noSubtype", "prepare", "prepareX", "prepareLand"])
def test_engine_0382_witness(card, supported):
    assert ORACLE.check(card, LATEST).supported is supported, ORACLE.check(card, LATEST).cause


def test_removing_any_permissive_entry_flips_a_supported_card():
    unwitnessed, before = [], [c for c in SUPPORTED if ORACLE.check(c, "0.49").supported]
    for label, remove in _entries(MANIFEST):
        m = copy.deepcopy(MANIFEST)
        remove(m)
        o = ManifestOracle(m)
        # At 0.49 too: since 0.50 `describedTargets` takes a card an older entry stops taking (D127).
        if not any(o.check(c, v).supported is False for v, cards in ((LATEST, SUPPORTED), ("0.49", before)) for c in cards):
            unwitnessed.append(label)
    assert set(unwitnessed) == NOT_READ & {label for label, _ in _entries(MANIFEST)}


def _unreachable(c, m) -> bool:
    """A selector `forbids` rule whose `if` fields are all `present` but share no
    position can never fire: a field outside its position fails Position first."""
    if c["scope"] != "selector" or c["kind"] != "forbids":
        return False
    if any(x["op"] != "present" or "." in x["path"] or "[" in x["path"] for x in c["if"]):
        return False
    fields = m["v06"]["selector"]["fields"]
    sets = [set(fields[x["path"]]["positions"]) for x in c["if"] if x["path"] in fields]
    return len(sets) == len(c["if"]) and not set.intersection(*sets)


def _watch(on, source, **trig):
    return creature({"kind": "triggered", "trigger": {"on": on, "source": source, **trig}, "effects": [DRAW]})


# Engine 0.3.7 (E1) constraints, checked at their own stamp (`token` and `oneOrMore` exist from 0.9): hand
# witnesses, so the check below does not depend on what the random corpus happens to draw.
E1_WITNESSES = [
    _watch("dies", {"of": "player"}),                                   # watcherEventSourceIsPermanent
    _watch("upkeep", {"of": "permanent"}),                              # watcherSourceNeedsWatcherEvent
    _watch("dies", {"self": True}, oneOrMore=True),                     # oneOrMoreNeedsWatcherSource
    _watch("dies", {"self": True, "token": False}),                     # selfExcludes_token
]

# Engine 0.3.8 (E2) constraints, checked at "0.10" (`combat` and `recipient` exist from v0.10). selfScopedTriggerNeedsSelfSource
# was retired in 0.3.8, so its witness is gone with it.
YOURS = {"of": "permanent", "controller": "you"}
E2_WITNESSES = [
    _watch("dealsDamage", YOURS),                                       # damageWatcherNeedsCombat
    _watch("attacks", YOURS, combat=True),                              # combatNeedsDealsDamage
    _watch("attacks", YOURS, recipient={"of": "player"}),               # recipientNeedsDealsDamage
]


def _ab(trigger, effect):
    return creature({"kind": "triggered", "trigger": trigger, "effects": [effect]})


_HURT = {"on": "dealsDamage", "source": {"of": "permanent", "controller": "opponent"}, "recipient": "you", "amountAtLeast": 1}
_SAC = {"node": "sacrifice", "target": {"of": "permanent", "mode": "chosen", "controller": "triggerPlayer"}}
_TAP = {"node": "tap", "target": {"mode": "target", "of": "permanent", "types": ["Creature"], "controller": "eachOpponent",
                                  "quantity": {"kind": "upTo", "n": 1}}}
# 0.3.58 (E9b): playerSacrificeNeedsDamageFrom, perOpponentTargetNotOptional, playerSacrificeNotOptional.
E9B_WITNESSES = [_ab({"on": "dealsDamage", "source": {"self": True}}, _SAC),
                 _ab({"on": "attacks", "source": {"self": True}}, {**_TAP, "optional": True}),
                 _ab(_HURT, {**_SAC, "optional": True}),
                 # selfExcludes_attackedThisTurn (the random corpus regenerated at 0.3.60 no longer draws it)
                 _ab({"on": "attacks", "source": {"self": True}},
                     {"node": "destroy", "target": {"self": True, "attackedThisTurn": True}}),
                 # selfExcludes_sharesWithHost (the corpus regenerated at 0.3.78 no longer draws it)
                 creature({"kind": "static", "static": "modifyPT", "power": 1, "toughness": 1, "duration": "whileSourceRemains",
                           "affected": {"self": True, "of": "permanent", "sharesWithHost": "color"}})]


def test_removing_any_reachable_constraint_changes_a_verdict():
    cards = [(r["file"]["cards"][0], r["file"]["schemaVersion"]) for r in ROWS] \
        + [(card, "0.6") for _, card, _ in README_RULES] + [(c, "0.9") for c in E1_WITNESSES] + [(c, "0.10") for c in E2_WITNESSES] \
        + [(c, v) for c, v, _ in LATE_WITNESSES] \
        + [(c, "0.46") for c in E9B_WITNESSES + [PW_WITH_SPELL]] \
        + [(_LEFT, LATEST), (_KEYS, "0.49")]
    base = [ORACLE.check(c, v) for c, v in cards]
    dead, unwitnessed = [], []
    for i, c in enumerate(MANIFEST["v06"]["constraints"]):
        if _unreachable(c, MANIFEST):
            dead.append(i)
            continue
        m = copy.deepcopy(MANIFEST)
        del m["v06"]["constraints"][i]
        o = ManifestOracle(m)
        if all(o.check(card, v) == b for (card, v), b in zip(cards, base)):
            unwitnessed.append(i)
    assert unwitnessed == []
    # 0.3.1 had one (selfExcludes_definition); engine 0.3.3 (F4) removed it and
    # now generates selfExcludes_* only for fields that can share a position.
    assert len(dead) == 0


def test_constraint_table_is_data_not_code():
    parts = sorted((ROOT / "mtg_compiler").glob("oracle_*.py"))
    assert len(parts) > 10
    src = "\n".join(p.read_text(encoding="utf-8") for p in parts)
    ids = [c["id"] for c in MANIFEST["v06"]["constraints"]]
    assert ids and [i for i in ids if i in src] == []


@pytest.mark.parametrize("mutate,card,want", [
    # supertypes / subtypes / subtypeNormalize
    (lambda m: m["supertypes"].remove("Basic"), land(supertypes=["Basic"]), (False, "Vocabulary")),
    (lambda m: m["v06"]["subtypes"].remove("Plains"), land(subtypes=["Plains"]), (False, "Vocabulary")),
    (lambda m: m["v06"].pop("subtypeNormalize"), land(subtypes=["Urza’s"]), (False, "Vocabulary")),
    # ward.maxPerCard
    (lambda m: m["ward"].update(maxPerCard=0),
     creature({"kind": "ward", "costs": [{"cost": "mana", "amount": "{1}"}]}), (False, "Unimplemented")),
    # amount kind support flag and implementedCostsMax
    (lambda m: m["v06"]["amount"]["kinds"]["fixed"].update(supported=False),
     creature(activated([{"cost": "tap"}], {**DRAW, "count": {"kind": "fixed", "n": 1}})), (False, "Unimplemented")),
    (lambda m: m["v06"]["abilityKinds"]["activated"].update(implementedCostsMax=1),
     creature(activated([{"cost": "tap"}, {"cost": "mana", "amount": "{1}"}], DRAW)), (False, "Unimplemented")),
    # condition support flag
    (lambda m: m["v06"]["conditions"]["kinds"]["controlsCommander"].update(supported=False),
     creature(activated([{"cost": "tap"}], DRAW, activateIf={"condition": "controlsCommander"})),
     (False, "Unimplemented")),
    # manaPattern
    # (0.3.38: a symbol neither pattern reads is named first, `manaSymbolUnknown`; Parameter only when none was named)
    (lambda m: m["v06"].update(manaPattern="^$"),
     creature(activated([{"cost": "mana", "amount": "{1}"}], DRAW)), (False, "Unimplemented")),
    # a selector field's positions
    (lambda m: m["v06"]["selector"]["fields"]["controller"]["positions"].remove("target"),
     creature(activated([{"cost": "tap"}], DRAW)), (False, "Position")),
    # effect slot table
    (lambda m: m["v06"]["effects"]["draw"]["slots"].pop("count"),
     creature(activated([{"cost": "tap"}], DRAW)), (False, "Structure")),
    # rejectionCauses order decides the reported cause
    (lambda m: m["rejectionCauses"].reverse(), land(layout="split", supertypes=[3]), (False, "Unimplemented")),
    # adding to a table is the mirror image: a new subtype is accepted
    (lambda m: m["v06"]["subtypes"].append("Test"), land(subtypes=["Test"]), (True, None)),
], ids=["supertypes", "subtypes", "subtypeNormalize", "ward.maxPerCard", "amount.fixed.supported",
        "implementedCostsMax", "condition.supported", "manaPattern", "selector.positions", "effect.slots",
        "rejectionCauses.order", "subtypes.add"])
def test_mutation_flips_verdict(mutate, card, want):
    before = verdict(card)
    assert before != want
    m = copy.deepcopy(MANIFEST)
    mutate(m)
    assert verdict(card, ManifestOracle(m)) == want


def test_oracle_does_not_mutate_its_manifest():
    m = copy.deepcopy(MANIFEST)
    o = ManifestOracle(m)
    m["cardTypes"].clear()
    assert verdict(land(), o) == (True, None)


def test_strict_json_rejects_nan():
    with pytest.raises(ValueError):
        ORACLE.check_json('{"id":"x","types":["Land"],"power":NaN}')


def test_scope_needs_a_06_or_later_accepted_stamp():
    for stamp in ("0.5", "1.0", "1.6", "0.x", None):
        with pytest.raises(OracleScopeError):
            ORACLE.check_file({"schemaVersion": stamp, "cards": [land()]})
    for stamp in ("0.6.3", "0.7", "0.8", "0.9", "0.10"):
        assert ORACLE.check_file({"schemaVersion": stamp, "cards": [land()]})[0].supported


# ============================================================ (d) engine 0.3.2 / 0.3.3 rules
# Ported from the README prose (no 0.3.3 C# reference was delivered). Each rule
# is read from a manifest key, so each test adds or changes that key on a copy:
# the tests hold under the 0.3.1 pin and under 0.3.3, which ships the keys.

def _with(mutate):
    m = copy.deepcopy(MANIFEST)
    mutate(m)
    return ManifestOracle(m)


def _accept(m, *versions):
    m["dslAccepted"] = sorted(set(m["dslAccepted"]) | set(versions))


GAIN = {"node": "gainLife", "amount": 1, "target": YOU}
TWO = creature({"kind": "activated", "costs": [{"cost": "tap"}], "effects": [DRAW, GAIN]})
TWO_TARGETED = creature({"kind": "activated", "costs": [{"cost": "tap"}],
                         "effects": [PING, {"node": "addCounters", "kind": "p1p1", "count": 1, "target": TC}]})


def test_implemented_effects_max_allows_one_to_max_effects():
    o = _with(lambda m: m["v06"]["abilityKinds"]["activated"].update(implementedEffectsMax=2))
    assert verdict(TWO, o) == (True, None)
    assert verdict(creature(activated([{"cost": "tap"}], DRAW)), o) == (True, None)
    # without the key the exact count implementedEffects (1) still decides
    assert verdict(TWO, _with(lambda m: m["v06"]["abilityKinds"]["activated"].pop("implementedEffectsMax", None))) \
        == (False, "Unimplemented")


def test_max_targeted_effects_counts_target_words_only():
    def two_max(m):
        m["v06"]["abilityKinds"]["activated"].update(implementedEffectsMax=2, maxTargetedEffects=1)
    o = _with(two_max)
    assert verdict(TWO_TARGETED, o) == (False, "Unimplemented")
    assert verdict(TWO, o) == (True, None)  # `you` is not a target-mode selector
    one_targeted = creature({"kind": "activated", "costs": [{"cost": "tap"}], "effects": [PING, GAIN]})
    assert verdict(one_targeted, o) == (True, None)
    assert verdict(TWO_TARGETED, _with(lambda m: m["v06"]["abilityKinds"]["activated"].update(
        implementedEffectsMax=2, maxTargetedEffects=2))) == (True, None)


def test_since_on_a_node_is_vocabulary_below_that_version():
    def since(m):
        m["v06"]["effects"]["draw"]["since"] = "0.7"
        _accept(m, "0.7", "0.8")
    o = _with(since)
    card = creature(activated([{"cost": "tap"}], DRAW))
    assert verdict(card, o) == (False, "Vocabulary")  # check() defaults to a 0.6 file
    assert o.check_file({"schemaVersion": "0.6", "cards": [card]})[0].cause == "Vocabulary"
    assert o.check_file({"schemaVersion": "0.7", "cards": [card]})[0].supported
    assert o.check_file({"schemaVersion": "0.8.1", "cards": [card]})[0].supported


def test_since_on_a_slot_is_structure_below_that_version():
    # The shape of 0.3.3's addMana amount/orColors: an optional slot with since 0.7.
    def since(m):
        m["v06"]["effects"]["draw"]["slots"]["bonus"] = {"type": "int", "required": False, "min": 1,
                                                         "nonEmpty": False, "since": "0.7"}
        _accept(m, "0.7")
    o = _with(since)
    card = creature(activated([{"cost": "tap"}], {**DRAW, "bonus": 2}))
    assert o.check_file({"schemaVersion": "0.6", "cards": [card]})[0].cause == "Structure"
    assert o.check_file({"schemaVersion": "0.7", "cards": [card]})[0].supported
    # an absent slot is not checked against its version
    plain = creature(activated([{"cost": "tap"}], DRAW))
    assert o.check_file({"schemaVersion": "0.6", "cards": [plain]})[0].supported


def test_card_fields_reject_any_other_card_key():
    o = _with(lambda m: m["v06"].update(cardFields=sorted(land()) + ["text"]))
    assert verdict(land(text="x"), o) == (True, None)
    assert verdict(land(bogusField=1), o) == (False, "Structure")
    # without the key an unknown card-level key is not the oracle's business
    assert verdict(land(bogusField=1), _with(lambda m: m["v06"].pop("cardFields", None))) == (True, None)


def test_layout_is_matched_exactly():
    assert verdict(land(layout="normal")) == (True, None)
    assert verdict(land(layout="NORMAL")) == (False, "Vocabulary")
    assert verdict(land(layout="Split")) == (False, "Vocabulary")
    assert verdict(land(layout="split")) == (False, "Unimplemented")


def test_add_mana_through_activated_targets():
    mana = {"node": "addMana", "color": "G", "target": YOU}
    paid = creature(activated([{"cost": "mana", "amount": "{1}"}], mana))
    without = _with(lambda m: m["v06"]["activatedTargets"].pop("addMana", None))
    assert verdict(paid, without) == (False, "Constraint")
    # the legacy tap triple in activatedShapes no longer rescues it (C# line 435)
    assert verdict(land(activated([{"cost": "tap"}], mana)), without) == (False, "Constraint")
    o = _with(lambda m: m["v06"]["activatedTargets"].update(addMana=["you"]))
    assert verdict(paid, o) == (True, None)


def test_check_rejects_a_malformed_stamp():
    with pytest.raises(ValueError):
        ORACLE.check(land(), "0.x")


# ============================================================ (e) schema first (engine 0.3.3 F3)

def test_schema_invalid_is_structure_even_when_the_oracle_alone_says_supported():
    # The pre-0.3.3 bug: these files are schema-invalid, the manifest oracle alone
    # calls them supported, and the loader rejects them.
    masked = [r for r in ROWS if not r["schemaValid"] and ORACLE.check_file(r["file"])[0].supported]
    assert len(masked) == META["schemaInvalidOracleAloneSupported"] > 0
    for r in masked:
        assert schema_first_verdicts(ORACLE, r["file"], SCHEMA_V06_DEFAULT) == (False, [STRUCTURE])
    assert all(r["verdict"]["cause"] == "Structure" for r in ROWS if not r["schemaValid"])


def test_schema_first_needs_the_stamps_own_schema():
    f = {"schemaVersion": "0.6", "cards": [land()]}
    with pytest.raises(OracleScopeError):
        schema_first_verdicts(ORACLE, f, SCHEMA_V06_DEFAULT)
    v06 = json.loads((ROOT / "schema" / "card-dsl.v0.6.json").read_text(encoding="utf-8"))
    assert schema_first_verdicts(ORACLE, f, v06) == (True, [ORACLE.check(land())])


def test_corpus_is_stamped_with_its_schema_version():
    assert {r["file"]["schemaVersion"] for r in ROWS} == {"0.52"}
    assert META["schema"] == oracle_gen.SCHEMA.name
    assert META["schemaSha256"] == hashlib.sha256(oracle_gen.SCHEMA.read_bytes()).hexdigest()


# ============================================================ (f) engine verdicts: examples-v06
# The engine's own lowering of the 30 contract examples, stamped 0.12 (restamped by engine 0.3.11; verdicts as at 0.3.3), with the
# loader's verdict per card (examples-v06/expected.json, engine 0.3.3). This is
# the one engine-produced cross-check in the contract.

EXPECTED_V06 = json.loads((ROOT / "examples-v06" / "expected.json").read_text(encoding="utf-8"))


def test_examples_v06_cover_the_frozen_examples():
    assert set(EXPECTED_V06) == {p.name for p in EXAMPLES}


@pytest.mark.parametrize("name", sorted(EXPECTED_V06))
def test_examples_v06_match_the_engine_loader(name):
    want = EXPECTED_V06[name]
    doc = json.loads((ROOT / "examples-v06" / name).read_text(encoding="utf-8"))
    if "cards" not in doc:  # single-card shape
        doc = {"schemaVersion": doc["schemaVersion"], "cards": [{k: v for k, v in doc.items() if k != "schemaVersion"}]}
    sv, got = schema_first_verdicts(ORACLE, doc, SCHEMA_V06_DEFAULT)
    assert sv is want["schemaValid"]
    assert [(c.get("id"), r.supported, r.cause) for c, r in zip(doc["cards"], got)] == \
        [(v["id"], v["supported"], v.get("cause")) for v in want["verdicts"]]


def test_max_targeted_effects_one_cause_per_effect_over_the_limit():
    # C# line 430: counted inline, so three targeted effects with a limit of one
    # add two Unimplemented causes, after the effects' own checks.
    def three(m):
        ak = m["v06"]["abilityKinds"]["activated"]
        ak.update(maxEffects=3, implementedEffectsMax=3, maxTargetedEffects=1)
    o = _with(three)
    card = creature({"kind": "activated", "costs": [{"cost": "tap"}], "effects": [PING, PING, PING]})
    assert o.check(card).causes == ("Unimplemented", "Unimplemented")


def test_max_targeted_effects_skips_effects_that_fail_their_own_checks():
    # The second effect is a targeted node the ability kind does not implement:
    # it is Unimplemented for that reason and is not counted as targeted.
    def lim(m):
        ak = m["v06"]["abilityKinds"]["activated"]
        ak.update(implementedEffectsMax=2, maxTargetedEffects=1)
        ak["effectsImplemented"] = [x for x in ak["effectsImplemented"] if x != "addCounters"]
    o = _with(lim)
    assert o.check(TWO_TARGETED).causes == ("Unimplemented",)


def test_since_slot_present_is_flagged_in_document_order():
    # C# flags a newer slot in the unknown-key pass, so its Structure comes in
    # document order, ahead of the sorted per-slot checks: "extra" sorts after
    # "count" (Parameter), so a per-slot check would put Structure second.
    def since(m):
        m["v06"]["effects"]["draw"]["slots"]["extra"] = {"type": "int", "required": False, "min": 1,
                                                         "nonEmpty": False, "since": "0.7"}
    o = _with(since)
    card = creature(activated([{"cost": "tap"}], {"node": "draw", "extra": 2, "count": 0, "target": YOU}))
    assert o.check(card).causes == ("Structure", "Parameter")


def test_since_slot_absent_and_required_is_skipped_below_its_version():
    def since(m):
        m["v06"]["effects"]["draw"]["slots"]["bonus"] = {"type": "int", "required": True, "min": 1,
                                                         "nonEmpty": False, "since": "0.7"}
        _accept(m, "0.7")
    o = _with(since)
    card = creature(activated([{"cost": "tap"}], DRAW))
    assert o.check_file({"schemaVersion": "0.6", "cards": [card]})[0].supported
    assert o.check_file({"schemaVersion": "0.7", "cards": [card]})[0].cause == "Structure"


def test_card_fields_come_after_layout_in_causes():
    # C# order: types, supertypes, subtypes, keywords, layout, then unknown card keys.
    o = _with(lambda m: m["v06"].update(cardFields=sorted(land(layout="normal"))))
    card = {"bogusField": 1, **land(layout="NORMAL")}
    assert o.check(card).causes == ("Vocabulary", "Structure")


def _forbid(*matches):
    return lambda m: m["v06"]["constraints"].append(
        {"id": "testForbid", "scope": "card", "kind": "forbids", "if": list(matches), "then": []})


def test_constraint_numbers_compare_by_decimal_value():
    # C# Same/Scalar (0.3.3, F5): 2, 2.0 and 2E0 are one number.
    o = _with(_forbid({"path": "power", "op": "eq", "value": 2.0}))
    assert "Constraint" in o.check(creature(power=2)).causes
    assert "Constraint" in o.check_json(json.dumps(creature(power=1)).replace('"power": 1', '"power": 2E0')).causes
    assert "Constraint" not in o.check(creature(power=3)).causes


def test_constraint_objects_compare_canonically():
    # C# Same compares Canon: object key order does not matter.
    o = _with(_forbid({"path": "abilities[*].effects[*].target", "op": "eq",
                       "value": {"of": "player", "controller": "you"}}))
    card = creature(activated([{"cost": "tap"}], {"node": "draw", "count": 1,
                                                  "target": {"controller": "you", "of": "player"}}))
    assert "Constraint" in o.check(card).causes


# Engine 0.3.76: each card-wide refusal the checker added, beside the card it takes.
_LORD = {"kind": "static", "static": "noLegendRule", "duration": "whileSourceRemains",
         "affected": {"of": "permanent", "mode": "each", "controller": "you", "token": True}}
_CLASS = {"id": "cl", "oracleId": "o-cl", "name": "CL", "types": ["Enchantment"], "subtypes": ["Class"], "abilities": [
    {"kind": "classLevel", "level": 2, "cost": "{1}{G}",
     "abilities": [{"kind": "triggered", "trigger": {"on": "attacks", "source": {"self": True}}, "effects": [DRAW]}]}]}


def _level(**kw):
    return {**_CLASS, "abilities": [{**_CLASS["abilities"][0], **kw}]}


@pytest.mark.parametrize("good,bad", [
    (PLANESWALKER, {k: v for k, v in PLANESWALKER.items() if k != "loyalty"}),
    (PLANESWALKER, creature(activated(_LOYAL, DRAW))),
    (creature(_LORD), creature({**_LORD, "affected": {**_LORD["affected"], "mode": "target"}})),
    (_CLASS, _level(level=3)),
    (_CLASS, {**_CLASS, "subtypes": []}),
    (creature(activated([{"cost": "exile", "selector": {"self": True}}], DRAW)),
     creature(activated([{"cost": "exile", "selector": {"self": True}}],
                        {"node": "addMana", "color": "R", "target": {"of": "player", "controller": "you"}}))),
])
def test_0_3_76_card_rules(good, bad):
    assert ORACLE.check(good, LATEST).supported
    assert not ORACLE.check(bad, LATEST).supported


# Engine 0.3.79 (0.48, D116): the rows of "roll and add, then new targets (and a copy)" are a shape of their own.
def test_the_rows_of_a_retargeting_roll_are_checked():
    hit = {"mode": "target", "of": "spellOrAbility", "withTargets": True}
    aim = {"node": "chooseNewTargets", "target": hit}
    dup = {"node": "copySpell", "newTargets": "choose", "target": hit}

    def spell(*rows):
        return {"id": "r", "oracleId": "o-r", "name": "R", "types": ["Instant"], "spell": {
            "targets": "targetSpellOrAbilityWithTargets", "effects": [{
                "node": "rollDice", "sides": 20, "target": {"controller": "you", "of": "player"},
                "plus": {"kind": "greatest", "stat": "power",
                         "of": {"of": "permanent", "controller": "you", "types": ["Creature"]}},
                "results": list(rows)}]}}
    good = spell({"min": 1, "max": 14, "effects": [aim]}, {"min": 15, "effects": [aim, dup]})
    assert ORACLE.check(good, LATEST).supported
    for bad in (spell({"min": 1, "max": 14, "effects": [dup]}, {"min": 15, "effects": [aim, dup]}),
                spell({"min": 1, "max": 14, "effects": [aim]}, {"min": 15, "effects": [aim, aim]})):
        assert not ORACLE.check(bad, LATEST).supported


# Engine 0.3.80 (0.49): a whole static added after its family (`wholeStatics.laterSince`), and Chaos Dragon's roll.
def test_a_later_whole_static_waits_for_its_own_version():
    must = {"kind": "static", "static": "attacksIfAble", "affected": {"self": True}, "duration": "whileSourceRemains"}
    assert ORACLE.check(creature(must), "0.50").supported
    assert not ORACLE.check(creature(must), "0.48").supported
    assert not ORACLE.check(creature({**must, "affected": {"of": "permanent", "types": ["Creature"]}}), "0.50").supported


def test_the_roll_to_bar_attacks_shape_is_checked():
    roll = {"node": "rollDice", "sides": 20, "target": {"mode": "each", "of": "player"}}
    bar = {"node": "cantAttack", "players": "highestRollingOpponents", "target": {"self": True},
           "duration": "thisCombat"}

    def dragon(*effects):
        return creature({"kind": "triggered",
                         "trigger": {"on": "beginningOfCombat", "source": {"controller": "you", "of": "any"}},
                         "effects": list(effects)})
    assert ORACLE.check(dragon(roll, bar), "0.50").supported
    assert not ORACLE.check(dragon(roll, bar), "0.48").supported
    for bad in (dragon(bar), dragon(roll, {**bar, "duration": "untilEndOfTurn"}), dragon(bar, roll)):
        assert not ORACLE.check(bad, "0.50").supported
