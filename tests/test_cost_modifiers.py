"""Cost modifiers (ruling COMPILER-2026-11-29-fb9e670 item 2, engine 0.3.21): pattern P053, read by
`mtg_compiler/cost_modifiers.py`. Real cards first, then the general wording, the self field, the named
refusals and the unread words."""

import copy
import gzip
import json
import re
import sys
from pathlib import Path

import pytest

from conftest import require_checker_or_skip
from mtg_compiler.cost_modifiers import REGEX, build_cost_modifier
from mtg_compiler.oracle_v06 import ManifestOracle
from mtg_compiler.patterns import match_pattern, parse_text
from mtg_compiler.search import Refused
from mtg_compiler.version import ENGINE_VERSION

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from deck_report import compile_card, judge_card  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((ROOT / "schema" / "card-dsl.v0.16.json").read_text(encoding="utf-8"))
ORACLE = ManifestOracle(MANIFEST)
DSL = "0.16"


def _mod(direction, mana, affected, turn=None):
    out = {"kind": "costModifier", "appliesTo": "spell", "direction": direction, "amount": {"mana": mana}}
    if turn:
        out["turn"] = turn
    out["affected"] = affected
    return out


def _build(text, manifest=None):
    m = re.match(REGEX, text, re.IGNORECASE)
    return build_cost_modifier(m, manifest) if m else "no-match"


def _ability(text, manifest=None):
    built = _build(text, manifest)
    assert isinstance(built, dict) and "ability" in built, built
    return built["ability"]


# ------------------------------------------------------------------ real cards, every modifier shape

YOU = {"of": "spell", "controller": "you"}
REAL_CARDS = {
    "Pearl Medallion": [_mod("reduce", "{1}", {**YOU, "colors": ["W"]})],
    "Defense Grid": [_mod("increase", "{3}", {"of": "spell"}, "notCasterTurn")],
    "Dragonlord's Servant": [_mod("reduce", "{1}", {**YOU, "subtypes": ["Dragon"]})],
    "Dragonspeaker Shaman": [_mod("reduce", "{2}", {**YOU, "subtypes": ["Dragon"]})],
    "Goblin Anarchomancer": [_mod("reduce", "{1}", {**YOU, "anyColors": ["R", "G"]})],
    "Thalia, Guardian of Thraben": [_mod("increase", "{1}", {"of": "spell", "notTypes": ["Creature"]})],
    "Grand Arbiter Augustin IV": [_mod("reduce", "{1}", {**YOU, "colors": ["W"]}),
                                  _mod("reduce", "{1}", {**YOU, "colors": ["U"]}),
                                  _mod("increase", "{1}", {"of": "spell", "controller": "opponent"})],
    "Mocking Sprite": [_mod("reduce", "{1}", {**YOU, "anyTypes": ["Instant", "Sorcery"]})],
    "Danitha Capashen, Paragon": [_mod("reduce", "{1}", {**YOU, "anySubtypes": ["Aura", "Equipment"]})],
    "Helm of Awakening": [_mod("reduce", "{1}", {"of": "spell"})],
    "Andradite Leech": [_mod("increase", "{B}", {**YOU, "colors": ["B"]})],
}

_REAL = {}


def real(name):
    if not _REAL:
        with gzip.open(ROOT / "data" / "oracle" / "oracle-cards-20261127.jsonl.gz", "rt", encoding="utf-8") as f:
            for line in f:
                c = json.loads(line)
                if c["name"] in REAL_CARDS and c["name"] not in _REAL:
                    _REAL[c["name"]] = c
    return _REAL[name]


@pytest.mark.parametrize("name", sorted(REAL_CARDS))
def test_real_card_compiles_to_its_cost_modifiers(name):
    card, residue = compile_card(real(name), DSL, MANIFEST)
    assert residue == [] and card is not None
    assert [a for a in card["abilities"] if a["kind"] == "costModifier"] == REAL_CARDS[name]
    assert "costModifier" not in card


@pytest.mark.parametrize("name", sorted(REAL_CARDS))
def test_real_card_is_supported_by_the_oracle_and_passes_the_checker(name):
    require_checker_or_skip()
    rec = judge_card(name, real(name), ORACLE, SCHEMA, DSL, True, MANIFEST)
    assert rec["compilerVerdict"] == "supported" and rec["fullySupported"], rec


# ------------------------------------------------------------------ the general wording

@pytest.mark.parametrize("text,ability", [
    ("Spells cost {1} more to cast.", _mod("increase", "{1}", {"of": "spell"})),
    ("Spells your opponents cast cost {2} more to cast.",
     _mod("increase", "{2}", {"of": "spell", "controller": "opponent"})),
    ("Each creature spell you cast costs {1} less to cast.", _mod("reduce", "{1}", {**YOU, "types": ["Creature"]})),
    ("Noncreature, nonland spells cost {1} more to cast.",
     _mod("increase", "{1}", {"of": "spell", "notTypes": ["Creature", "Land"]})),
    ("Nonartifact spells you cast cost {1} more to cast.", _mod("increase", "{1}", {**YOU, "notTypes": ["Artifact"]})),
    ("Green creature spells you cast cost {1} less to cast.",
     _mod("reduce", "{1}", {**YOU, "colors": ["G"], "types": ["Creature"]})),
    ("Artifact and enchantment spells you cast cost {1} less to cast.",
     _mod("reduce", "{1}", {**YOU, "anyTypes": ["Artifact", "Enchantment"]})),
    ("Each spell you cast that's white or blue costs {1} less to cast.",
     _mod("reduce", "{1}", {**YOU, "anyColors": ["W", "U"]})),
    ("Each spell you cast that's black costs {1} less to cast.", _mod("reduce", "{1}", {**YOU, "colors": ["B"]})),
    ("Non-Human spells cost {1} more to cast.", _mod("increase", "{1}", {"of": "spell", "notSubtypes": ["Human"]})),
    ("During turns other than yours, spells you cast cost {1} less to cast.",
     _mod("reduce", "{1}", YOU, "notCasterTurn")),
    ("During your turn, spells you cast cost {1} less to cast.", _mod("reduce", "{1}", YOU, "casterTurn")),
    ("Spells you cast cost {1} less to cast during your turn.", _mod("reduce", "{1}", YOU, "casterTurn")),
    ("Spells you cast cost {1} less to cast during an opponent's turn.", _mod("reduce", "{1}", YOU, "notCasterTurn")),
    ("Red spells cost {1} more to cast except during its controller's turn.",
     _mod("increase", "{1}", {"of": "spell", "colors": ["R"]}, "notCasterTurn")),
    ("Black spells you cast cost {B} more to cast.", _mod("increase", "{B}", {**YOU, "colors": ["B"]})),
])
def test_the_general_wording(text, ability):
    assert _ability(text) == ability


@pytest.mark.parametrize("text", [
    "White spells you cast cost {1} less to cast.",
    "Each spell costs {3} more to cast except during its controller's turn.",
    "Spells your opponents cast cost {1} more to cast.",
    "Artifact and enchantment spells you cast cost {1} less to cast.",
])
def test_a_compiled_modifier_card_is_supported_by_the_oracle(text):
    card = {"oracle_id": "probe-cost", "name": "Cost Probe", "mana_cost": "{2}", "type_line": "Artifact",
            "oracle_text": text, "color_identity": [], "layout": "normal", "set": "tst",
            "set_type": "expansion", "games": ["paper"]}
    rec = judge_card("Cost Probe", card, ORACLE, SCHEMA, DSL, False, MANIFEST)
    assert rec["compilerVerdict"] == "supported", rec


# ------------------------------------------------------------------ the card's own spell (position self)

def _probe(text, type_line="Creature — Bird", mana="{2}{U}"):
    return {"oracle_id": "probe-self", "name": "Self Probe", "mana_cost": mana, "type_line": type_line,
            "oracle_text": text, "power": "1", "toughness": "1", "color_identity": ["U"], "layout": "normal",
            "set": "tst", "set_type": "expansion", "games": ["paper"]}


@pytest.mark.parametrize("text,field", [
    ("This spell costs {1} less to cast.\nFlying", {"direction": "reduce", "amount": {"mana": "{1}"}}),
    ("This spell costs {2} more to cast.\nFlying", {"direction": "increase", "amount": {"mana": "{2}"}}),
    ("This spell costs {1} less to cast during your turn.\nFlying",
     {"direction": "reduce", "amount": {"mana": "{1}"}, "turn": "casterTurn"}),
    ("This spell costs {1} less to cast during turns other than yours.\nFlying",
     {"direction": "reduce", "amount": {"mana": "{1}"}, "turn": "notCasterTurn"}),
])
def test_this_spell_costs_is_the_card_field(text, field):
    card, residue = compile_card(_probe(text), DSL, MANIFEST)
    assert residue == [] and card["costModifier"] == field
    assert all(a.get("kind") != "costModifier" and "_selfCostModifier" not in a for a in card.get("abilities", []))
    assert card["keywords"] == ["flying"]


def test_the_self_field_is_supported_and_passes_the_checker():
    require_checker_or_skip()
    rec = judge_card("Self Probe", _probe("This spell costs {1} less to cast.\nFlying"), ORACLE, SCHEMA, DSL, True,
                     MANIFEST)
    assert rec["compilerVerdict"] == "supported" and rec["fullySupported"], rec


def test_the_self_field_on_a_sorcery():
    card, residue = compile_card(_probe("This spell costs {2} less to cast.\nDraw two cards.", "Sorcery", "{4}{U}"),
                                 DSL, MANIFEST)
    assert residue == [] and card["costModifier"] == {"direction": "reduce", "amount": {"mana": "{2}"}}
    assert card["spell"]["effects"][0]["node"] == "draw"


def test_two_self_modifiers_are_never_merged():
    card, residue = compile_card(_probe("This spell costs {2} less to cast.\nThis spell costs {1} less to cast."),
                                 DSL, MANIFEST)
    assert card is None and residue == ["This spell costs {1} less to cast."]


# ------------------------------------------------------------------ named refusals (read in full, manifest can't say it)

@pytest.mark.parametrize("text,construct", [
    ("This spell costs {1} less to cast for each artifact you control.", "cost_modifier_counted"),
    ("Strive — This spell costs {2}{G} more to cast for each target beyond the first.", "cost_modifier_counted"),
    ("This ability costs {1} less to activate for each legendary creature you control.", "cost_modifier_activated"),
    ("Equip abilities you activate cost {1} less to activate.", "cost_modifier_activated"),
    ("Activated abilities of creatures you control cost {2} less to activate.", "cost_modifier_activated"),
    ("This effect can't reduce the mana in that cost to less than one mana.", "cost_modifier_floor"),
    ("This effect can't reduce the amount of mana this spell costs by more than {5}.", "cost_modifier_floor"),
    ("As long as this artifact is untapped, each spell that would cost less than three mana to cast costs three "
     "mana to cast.", "cost_modifier_set_cost"),
    ("Cleric spells you cast cost {W}{B} less to cast.", "cost_modifier_colored_reduction"),
    ("Artifact spells you cast cost {C} less to cast.", "cost_modifier_colored_reduction"),
    ("This spell costs {3} less to cast if it targets a tapped creature.", "cost_modifier_condition"),
    ("If you control a Wizard, this spell costs {1} less to cast.", "cost_modifier_condition"),
    ("As long as you control your commander, spells you cast cost {1} less to cast.", "cost_modifier_condition"),
    ("During your turn, spells your opponents cast cost {1} more to cast.", "cost_modifier_condition"),
    ("Spells cost {1} more to cast during your turn.", "cost_modifier_condition"),
    ("Creature spells you cast with mana value 6 or greater cost {2} less to cast.", "cost_modifier_affected"),
    ("Legendary spells you cast cost {1} less to cast.", "cost_modifier_affected"),
])
def test_refused_by_name(text, construct):
    got = _build(text)
    assert isinstance(got, Refused) and got.construct == construct, got
    pat, _m = match_pattern(text, DSL)
    assert pat is not None and pat["id"] == "P053_cost_modifier"


def test_where_x_is_is_refused_by_the_x_detector_first():
    # M01 claims every sentence with a bare X before any pattern runs (named `variable_x`).
    text = "This spell costs {X} less to cast, where X is the greatest power among creatures you control."
    _a, _s, _m, residue, missing = parse_text(text, DSL)
    assert residue == [text] and [m["construct"] for m in missing] == ["variable_x"]


def test_a_refused_sentence_keeps_the_card_out():
    card, residue = compile_card(_probe("Cleric spells you cast cost {W}{B} less to cast."), DSL, MANIFEST)
    assert card is None and residue


@pytest.mark.parametrize("drop,construct", [
    (lambda m: m.pop("costModifiers"), "cost_modifier_shape"),
    (lambda m: m["v06"]["abilityKinds"].pop("costModifier"), "cost_modifier_shape"),
    (lambda m: m["costModifiers"]["directions"].remove("increase"), "cost_modifier_shape"),
    (lambda m: m["costModifiers"]["turn"].remove("notCasterTurn"), "cost_modifier_shape"),
    (lambda m: m["costModifiers"]["positions"].remove("static"), "cost_modifier_shape"),
    (lambda m: m["costModifiers"]["affected"].remove("colors"), "cost_modifier_affected"),
    (lambda m: m["v06"]["selector"]["fields"]["colors"]["positions"].remove("costAffected"), "cost_modifier_affected"),
])
def test_what_the_manifest_drops_is_refused_by_name(drop, construct):
    man = copy.deepcopy(MANIFEST)
    drop(man)
    text = "White spells you cast cost {1} more to cast except during its controller's turn."
    got = _build(text, man)
    assert isinstance(got, Refused) and got.construct == construct, got


def test_a_manifest_without_the_self_field_refuses_it():
    man = copy.deepcopy(MANIFEST)
    del man["v06"]["selfCostModifier"]
    got = _build("This spell costs {1} less to cast.", man)
    assert isinstance(got, Refused) and got.construct == "cost_modifier_shape"
    assert isinstance(_build("Spells cost {1} less to cast.", man), dict)


def test_a_manifest_that_allows_a_coloured_reduction_builds_it():
    man = copy.deepcopy(MANIFEST)
    man["costModifiers"]["reductionGenericOnly"] = False
    assert _ability("Cleric spells you cast cost {W}{B} less to cast.", man)["amount"] == {"mana": "{W}{B}"}


# ------------------------------------------------------------------ unread words build nothing

@pytest.mark.parametrize("text", [
    "Colorless spells you cast cost {2} less to cast.",                       # not a colour the field names
    "Multicolored spells you cast cost {1} less to cast.",
    "Historic spells you cast cost {1} less to cast.",
    "Planeswalker spells you cast cost {1} less to cast.",                    # not a selector type
    "Spells you cast from your graveyard cost {1} less to cast.",
    "Spells you cast of the chosen type cost {1} less to cast.",
    "Spells your opponents cast that target ~ cost {2} more to cast.",
    "The first creature spell you cast each turn costs {1} less to cast.",
    "Spells you cast from anywhere other than your hand cost {1} less to cast.",
    "White spell you cast cost {1} less to cast.",                            # number agreement
    "Each spells cost {1} more to cast.",
    "White spells you cast costs {1} less to cast.",
    "Each spell you cast that's red and green costs {1} less to cast.",       # all of them: not this wording
    "Spells an opponent casts cost {1} more to cast.",
    "Spells cost {1} more to cast during combat.",
    "A spell cast this way costs {1} more to cast.",
    "This spell costs {1} less to cast, and it has flash.",
])
def test_unread_wording_builds_nothing(text):
    pat, m = match_pattern(text, DSL)
    if pat is not None and pat["id"] == "P053_cost_modifier":
        assert build_cost_modifier(m) is None, build_cost_modifier(m)


def test_the_modifier_is_not_emitted_before_0_16():
    pat, _m = match_pattern("White spells you cast cost {1} less to cast.", "0.15")
    assert pat is None or pat["id"] != "P053_cost_modifier"
