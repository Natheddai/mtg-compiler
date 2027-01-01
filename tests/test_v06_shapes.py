"""O-18 (ruling COMPILER-2026-11-28-f68f4f4 item 3): the pre-0.6 static `pump` and trigger `scope` shapes the pattern
builders write are spelled the v0.6+ way before a card is judged (COMPILER_README, rules 1 and 4)."""

import copy
import json
import sys
from pathlib import Path

import pytest

from conftest import require_checker_or_skip
from mtg_compiler.oracle_v06 import ManifestOracle, schema_first_verdicts
from mtg_compiler.version import ENGINE_VERSION, manifest_dsl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from deck_report import _expand_targets, compile_card, judge_card  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
DSL = manifest_dsl()
SCHEMA = json.loads((ROOT / "schema" / "card-dsl.v0.53.json").read_text(encoding="utf-8"))
ORACLE = ManifestOracle(MANIFEST)


def _scry(text, type_line, name, cost="{1}{W}", pt=None):
    c = {"oracle_id": "probe-" + name.lower().replace(" ", "-"), "name": name, "mana_cost": cost,
         "type_line": type_line, "oracle_text": text, "color_identity": ["W"], "layout": "normal",
         "set": "tst", "set_type": "expansion", "games": ["paper"]}
    if pt:
        c["power"], c["toughness"] = pt
    return c


ANTHEM = {"controller": "you", "mode": "each", "of": "permanent", "types": ["Creature"]}
OTHERS = dict(ANTHEM, other=True)


def _ability(text, type_line="Enchantment", **kw):
    card, residue = compile_card(_scry(text, type_line, "Shape Probe", **kw), DSL, MANIFEST)
    assert card is not None, residue
    return card, card["abilities"][0]


def test_an_anthem_is_a_modifyPT_static_with_an_affected_selector():
    card, a = _ability("Creatures you control get +1/+1.")
    assert a == {"kind": "static", "static": "modifyPT", "affected": ANTHEM, "power": 1, "toughness": 1,
                 "duration": "indefinite"}
    assert schema_first_verdicts(ORACLE, {"schemaVersion": DSL, "cards": [card]}, SCHEMA)[1][0].supported


def test_a_one_turn_team_pump_is_a_spell_effect_not_a_static():
    card, residue = compile_card(_scry("Creatures you control get +1/+0 until end of turn.", "Instant", "Charge Probe"),
                                 DSL, MANIFEST)
    assert residue == [] and "abilities" not in card
    assert card["spell"]["effects"] == [{"node": "pump", "target": ANTHEM, "power": 1, "toughness": 0,
                                        "duration": "untilEndOfTurn"}]
    # Engine 0.3.35 to 0.3.50 had `pump` on target creature only (the oracle named the group form `Constraint`); engine 0.3.51
    # (`v06.spellGroups`, DSL 0.35) reads it, so the card is supported, and `spellGroups` removed gives `Constraint` back.
    assert "pump" in MANIFEST["v06"]["abilityKinds"]["spell"]["effectsImplemented"]
    verdict = schema_first_verdicts(ORACLE, {"schemaVersion": DSL, "cards": [card]}, SCHEMA)[1][0]
    assert verdict.supported
    m = copy.deepcopy(MANIFEST)
    del m["v06"]["spellGroups"], m["v06"]["describedGroups"]     # from 0.52 the second table takes it too
    verdict = schema_first_verdicts(ManifestOracle(m), {"schemaVersion": DSL, "cards": [card]}, SCHEMA)[1][0]
    assert not verdict.supported and verdict.cause == "Constraint"


def test_other_creatures_you_control_uses_the_other_flag():
    card, a = _ability("Other creatures you control get +1/+1.", "Creature — Human Knight", cost="{W}{W}{W}", pt=("3", "3"))
    assert a["affected"] == OTHERS and a["static"] == "modifyPT"
    assert schema_first_verdicts(ORACLE, {"schemaVersion": DSL, "cards": [card]}, SCHEMA)[1][0].supported


@pytest.mark.parametrize("text,on,source", [
    ("At the beginning of each upkeep, you gain 3 life.", "upkeep", {"of": "any"}),
    ("At the beginning of your upkeep, you gain 1 life.", "upkeep", {"controller": "you", "of": "any"}),
    ("At the beginning of your end step, draw a card.", "endStep", {"controller": "you", "of": "any"}),
    ("Whenever you draw a card, you gain 1 life.", "draw", {"controller": "you", "of": "any"}),
])
def test_a_trigger_scope_word_becomes_the_trigger_source_selector(text, on, source):
    card, a = _ability(text, "Enchantment")
    assert a["trigger"] == {"on": on, "source": source}
    assert schema_first_verdicts(ORACLE, {"schemaVersion": DSL, "cards": [card]}, SCHEMA)[1][0].supported


def test_the_words_come_from_the_manifest_not_the_code():
    card = {"abilities": [{"kind": "static", "static": "pump", "target": "creaturesYouControl",
                           "power": 1, "toughness": 1, "duration": "indefinite"}]}
    changed = copy.deepcopy(MANIFEST)
    changed["v06"]["selector"]["shorthands"]["staticAffected"]["creaturesYouControl"] = '{"of":"permanent","self":true}'
    _expand_targets(card, changed)
    assert card["abilities"][0]["affected"] == {"of": "permanent", "self": True}


def test_a_word_the_manifest_lacks_is_left_for_the_checker_to_name():
    card = {"abilities": [{"kind": "static", "static": "pump", "target": "someoneElse", "power": 1,
                           "toughness": 1, "duration": "indefinite"},
                          {"kind": "triggered", "trigger": {"on": "upkeep", "scope": "opponent"}, "effects": []}]}
    before = copy.deepcopy(card)
    _expand_targets(card, MANIFEST)
    assert card == before


def test_a_pump_with_anything_besides_power_toughness_and_duration_stays_pump():
    card = {"abilities": [{"kind": "static", "static": "pump", "target": "creaturesYouControl", "power": 1,
                           "toughness": 1, "duration": "indefinite", "keyword": "flying"}]}
    _expand_targets(card, MANIFEST)
    a = card["abilities"][0]
    assert a["static"] == "pump" and "affected" in a and "target" not in a


@pytest.mark.parametrize("text,type_line,cost,pt", [
    ("Creatures you control get +1/+1.", "Enchantment", "{G}{W}", None),
    ("At the beginning of your upkeep, you gain 1 life.", "Enchantment", "{1}{W}", None),
])
def test_the_engine_checker_accepts_the_new_shapes(text, type_line, cost, pt):
    require_checker_or_skip()
    rec = judge_card("Shape Probe", _scry(text, type_line, "Shape Probe", cost=cost, pt=pt), ORACLE, SCHEMA, DSL, True, MANIFEST)
    assert rec["fullySupported"], rec
