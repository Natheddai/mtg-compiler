"""Dice (ruling COMPILER-2026-12-04-ee377f7 items 2-4; engine 0.3.30, DSL v0.23; CR 706): `mtg_compiler/dice.py`,
P060 / P061 / M16, the "you may have ~ deal N damage to itself" reading in `optional.py`, and "~ deals N damage to
itself" in `watchers.py`.

Every form is checked for the exact DSL it emits, its refusal by name when the text depends on a die's result, and an
ablation per manifest gate: the same sentence with the gating entry removed stops compiling by a named refusal (C3,
C4), never a guess. Vrondiss, Brazen Dwarf and Feywild Trickster are judged by the real engine checker.
"""

import copy
import gzip
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mtg_compiler import dice, events, optional, patterns, watchers  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.search import Refused  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402
from deck_report import compile_card, judge_card  # noqa: E402
from conftest import require_checker_or_skip  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((ROOT / "schema" / "card-dsl.v0.24.json").read_text(encoding="utf-8"))
DSL = MANIFEST["dsl"]
ORACLE = ManifestOracle(MANIFEST)


def scry(text, name="Probe", type_line="Creature — Dwarf"):
    return {"oracle_id": "dice-" + name.lower().replace(" ", "-"), "name": name, "mana_cost": "{2}{R}",
            "type_line": type_line, "oracle_text": text, "color_identity": ["R"], "layout": "normal", "set": "tst",
            "set_type": "expansion", "games": ["paper"], "power": "2", "toughness": "2",
            "legalities": {"commander": "legal"}}


def compiled(text, **kw):
    return compile_card(scry(text, **kw), DSL, MANIFEST)


def abilities(text, **kw):
    card, residue = compiled(text, **kw)
    assert residue == [], residue
    return card["abilities"]


def parsed(text, dsl=DSL):
    a, spell, modes, residue, missing = patterns.parse_text(text, dsl)
    return a, residue, [m["construct"] for m in missing]


ROLL = lambda sides, **kw: {"node": "rollDice", "target": "you", "sides": sides, **kw}  # noqa: E731


# ------------------------------------------------------------------------------------------------- rollDice
@pytest.mark.parametrize("text,effect", [
    ("{T}: Roll a d20.", ROLL(20)),
    ("{2}, {T}: Roll two d6.", ROLL(6, count=2)),
    ("{1}: Roll 3 d4.", ROLL(4, count=3)),
])
def test_an_activated_roll_is_one_rollDice(text, effect):
    a, residue, missing = parsed(text)
    assert residue == [] and missing == []
    assert [x["effects"] for x in a] == [[effect]] and a[0]["kind"] == "activated"


def test_a_self_trigger_can_roll():
    a, residue, _ = parsed("Whenever ~ attacks, roll a d20.")
    assert residue == []
    assert a == [{"kind": "triggered", "trigger": {"on": "attacks", "scope": "self"}, "effects": [ROLL(20)]}]


@pytest.mark.parametrize("text", ["Roll a d20.", "{2}{G}: Roll a six-sided die.", "{T}: Roll X d6.",
                                  "{T}: Roll a d4 and create a Treasure token."])
def test_other_roll_wordings_are_not_read(text):
    a, residue, _ = parsed(text)
    assert a == [] and residue


def test_a_one_sided_die_is_refused_by_name():
    a, residue, missing = parsed("{T}: Roll a d1.")
    assert a == [] and residue and missing == ["dice_roll"]


# ------------------------------------------------------------------------------------------------- result dependence
@pytest.mark.parametrize("text", [
    "{T}: Roll a d20.\n1—9 | Scry 1.\n10—19 | Scry 2.\n20 | Draw a card.",                    # a results table
    "{4}{G}, {T}: Roll a d8. Reveal cards from the top of your library until you reveal a creature card with mana "
    "value equal to the result.",                                                              # bound to the roll's line
    "Whenever ~ attacks, roll a d20.\nIf the roll was 10 or higher, draw a card.",
    "{4}: Roll a d6.\nUntil end of turn, you may have this artifact become an X/X Insect artifact creature with "
    "flying, where X is the result.",
])
def test_a_roll_whose_result_matters_is_refused_with_its_result_never_emitted_alone(text):
    a, residue, missing = parsed(text)
    assert not dice.has_roll(a), a
    assert "dice_result" in missing
    assert any(dice.ROLL_CLAUSE.search(r) for r in residue)       # the roll stays visible, in card order
    assert residue == sorted(residue, key=text.find)


@pytest.mark.parametrize("sentence", [
    "1—9 | Scry 1.", "20 | Draw a card.", "Whenever you roll a 1, create a 1/1 white Clown Robot artifact creature token.",
    "Whenever you roll one or more dice, put a number of charge counters on ~ equal to the result.",
    "If the roll was 4 or higher, draw a card.",
])
def test_result_dependent_text_is_the_named_construct_dice_result(sentence):
    assert patterns.match_missing(sentence, DSL)["construct"] == "dice_result"


@pytest.mark.parametrize("sentence", ["8+ | Flying.", "12+ | Artifact creatures you control have flying.",
                                      "Whenever you roll one or more dice, you gain 1 life."])
def test_a_station_line_and_a_plain_dice_trigger_are_not_results(sentence):
    assert not dice.RESULT.search(sentence)


# ------------------------------------------------------------------------------------------------- rollsDice
@pytest.mark.parametrize("text,scope,effect", [
    ("Whenever you roll one or more dice, this creature deals 1 damage to each opponent.", "you",
     {"node": "damage", "target": "eachOpponent", "amount": 1}),
    ("Whenever a player rolls one or more dice, you gain 1 life.", "each",
     {"node": "gainLife", "target": "you", "amount": 1}),
    ("Whenever you roll one or more dice, roll a d6.", "you", ROLL(6)),
])
def test_the_dice_trigger_is_rollsDice_with_its_roller(text, scope, effect):
    a, residue, _ = parsed(text.replace("this creature", "~"))
    assert residue == []
    assert a == [{"kind": "triggered", "trigger": {"on": "rollsDice", "scope": scope}, "effects": [effect]}]


@pytest.mark.parametrize("text", ["Whenever you roll a die, you gain 1 life.",
                                  "Whenever an opponent rolls one or more dice, you gain 1 life."])
def test_each_die_and_an_opponents_roll_are_not_read(text):
    a, residue, _ = parsed(text)
    assert a == [] and residue


# ------------------------------------------------------------------------------------------------- "you may have ~ deal"
VRONDISS_LINE = "Whenever you roll one or more dice, you may have ~ deal 1 damage to itself."


def test_you_may_have_self_deal_damage_to_itself_is_optional_damage_on_self():
    a, residue, _ = parsed(VRONDISS_LINE)
    assert residue == []
    assert a == [{"kind": "triggered", "trigger": {"on": "rollsDice", "scope": "you"},
                  "effects": [{"node": "damage", "target": "self", "amount": 1, "optional": True}]}]


@pytest.mark.parametrize("text", [
    "Whenever you roll one or more dice, you may have target creature deal 1 damage to itself.",
    "Whenever you roll one or more dice, you may have ~ fight target creature.",
    "Whenever you roll one or more dice, have ~ deal 1 damage to itself.",   # "have" only behind "you may"
])
def test_every_other_have_x_do_y_stays_residue(text):
    a, residue, _ = parsed(text)
    assert a == [] and residue


def test_the_have_form_is_rewritten_only_by_optional_strip():
    assert optional.strip(VRONDISS_LINE) == [("Whenever you roll one or more dice, ~ deals 1 damage to itself.", True)]


def test_nothing_here_is_read_before_dsl_0_23():
    for text in (VRONDISS_LINE, "{T}: Roll a d20.", "Whenever a player rolls one or more dice, you gain 1 life."):
        a, residue, _ = parsed(text, dsl="0.22")
        assert a == [] and residue, text


# ------------------------------------------------------------------------------------------------- ablations (C3)
def _tr(m):
    return m["v06"]["abilityKinds"]["triggered"]


def _on(m):
    return _tr(m)["fields"]["trigger"]["fields"]["on"]


def _roll(kind):
    return lambda man: dice.build_roll("roll a d20", kind, man, DSL)


def _roll_two(man):
    return dice.build_roll("roll two d6", "activated", man, DSL)


def _trigger(text):
    def build(man):
        pat, m = patterns.match_pattern(text, dsl=DSL)
        assert pat["id"] == "P060_dice_trigger"
        return events.build_dice_trigger(m, man, DSL)
    return build


def _self_damage(man):
    return watchers.build_effect("~ deals 1 damage to itself", man, DSL)


ABLATIONS = [
    ("activated rollDice: effectsImplemented", _roll("activated"), "dice_roll",
     lambda m: m["v06"]["abilityKinds"]["activated"]["effectsImplemented"].remove("rollDice")),
    ("activated rollDice: effectsImplementedSince", _roll("activated"), "dice_roll",
     lambda m: m["v06"]["abilityKinds"]["activated"].setdefault("effectsImplementedSince", {}).update(rollDice="0.25")),
    ("activated rollDice: activatedTargets", _roll("activated"), "dice_roll",
     lambda m: m["v06"]["activatedTargets"]["rollDice"].remove("you")),
    ("triggered rollDice: effectsImplemented", _roll("triggered"), "dice_roll",
     lambda m: _tr(m)["effectsImplemented"].remove("rollDice")),
    ("triggered rollDice: triggerShapes", _roll("triggered"), "dice_roll",
     lambda m: m["v06"]["triggerShapes"]["rollDice"].remove("you")),
    ("rollDice count slot", _roll_two, "dice_roll",
     lambda m: m["v06"]["effects"]["rollDice"]["slots"].pop("count")),
    ("rollsDice: trigger.on values", _trigger("Whenever you roll one or more dice, you gain 1 life."), "dice_trigger",
     lambda m: _on(m)["values"].remove("rollsDice")),
    ("rollsDice: trigger.on valuesSince", _trigger("Whenever you roll one or more dice, you gain 1 life."),
     "dice_trigger", lambda m: _on(m).setdefault("valuesSince", {}).update(rollsDice="0.25")),
    ("rollsDice: triggerSource each", _trigger("Whenever a player rolls one or more dice, you gain 1 life."),
     "dice_trigger", lambda m: m["v06"]["selector"]["shorthands"]["triggerSource"].pop("each")),
    ("damage to itself: triggerShapes", _self_damage, "trigger_watcher_effect",
     lambda m: m["v06"]["triggerShapes"]["damage"].remove("self")),
    ("damage to itself: triggerShapesSince", _self_damage, "trigger_watcher_effect",
     lambda m: m["v06"]["triggerShapesSince"].update({"damage.self": "0.25"})),
]


@pytest.mark.parametrize("label,build,construct,mutate", ABLATIONS, ids=[a[0] for a in ABLATIONS])
def test_ablation_each_manifest_gate_is_named_when_removed(label, build, construct, mutate):
    ok = build(MANIFEST)
    assert ok is not None and not isinstance(ok, Refused), ok
    m = copy.deepcopy(MANIFEST)
    mutate(m)
    refused = build(m)
    assert isinstance(refused, Refused) and refused.construct == construct, refused


def test_ablation_optional_damage_needs_its_optionalEffects_kind_and_slot():
    # The "you may" gates are `optional._gate` and `optional._slot_ok` (ruling 1b350c1): without either, the Vrondiss
    # line is refused by name instead of read.
    assert optional._gate(MANIFEST, "triggered", "optional", DSL) is None and optional._slot_ok(MANIFEST, "damage", "optional")
    m = copy.deepcopy(MANIFEST)
    m["v06"]["optionalEffects"]["kinds"]["optional"].remove("triggered")
    assert optional._gate(m, "triggered", "optional", DSL).construct == "optional_effect"
    m = copy.deepcopy(MANIFEST)
    m["v06"]["effects"]["damage"]["slots"].pop("optional")
    assert not optional._slot_ok(m, "damage", "optional")


@pytest.mark.parametrize("pid,text", [("P060_dice_trigger", "Whenever you roll one or more dice, you gain 1 life."),
                                      ("P061_dice_activated", "{T}: Roll a d20.")])
def test_ablation_each_pattern_removed_leaves_its_sentence_as_residue(pid, text):
    _, residue = compiled(text)
    assert residue == []
    saved = list(patterns.PATTERNS)
    try:
        patterns.PATTERNS[:] = [p for p in saved if p["id"] != pid]
        _, residue = compiled(text)
    finally:
        patterns.PATTERNS[:] = saved
    assert residue, pid


# ------------------------------------------------------------------------------------------------- real cards
# The v06 form the engine reads (`triggerSource.you` and the target words expanded by the manifest's shorthands).
_YOU_ROLL = {"on": "rollsDice", "source": {"controller": "you", "of": "any"}}
_EXPECTED = {
    "Vrondiss, Rage of Ancients": {"kind": "triggered", "trigger": _YOU_ROLL,
                                   "effects": [{"node": "damage", "target": {"self": True}, "amount": 1,
                                                "optional": True}]},
    "Brazen Dwarf": {"kind": "triggered", "trigger": _YOU_ROLL,
                     "effects": [{"node": "damage", "target": {"controller": "opponent", "mode": "each", "of": "player"},
                                  "amount": 1}]},
    "Feywild Trickster": {"kind": "triggered", "trigger": _YOU_ROLL,
                          "effects": [{"node": "createToken", "name": "Faerie Dragon", "power": 1, "toughness": 1,
                                       "types": ["Creature"], "subtypes": ["Faerie", "Dragon"], "colors": ["U"],
                                       "keywords": ["flying"], "target": {"controller": "you", "of": "player"}}]},
}


def _rows():
    path = next((ROOT / "data" / "oracle").glob("oracle-cards-*.jsonl.gz"))
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return {r["name"]: r for r in (json.loads(x) for x in fh) if r["name"] in _EXPECTED}


def test_the_gained_cards_compile_to_their_oracle_text():
    for name, row in _rows().items():
        card, residue = compile_card(row, DSL, MANIFEST)
        assert residue == [] and _EXPECTED[name] == card["abilities"][-1], (name, card["abilities"])


def test_the_gained_cards_pass_the_engine_checker():
    require_checker_or_skip()
    for name, row in _rows().items():
        rec = judge_card(name, row, ORACLE, SCHEMA, DSL, True, MANIFEST)
        assert rec["fullySupported"] and rec["checkerVerdict"] == "pass", rec
