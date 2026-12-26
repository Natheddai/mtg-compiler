"""Card batch 1 (ruling COMPILER-2026-12-11-f8029c7-batch1; engine 0.3.36, DSL v0.25; `mtg_compiler/grants.py`):
keyword grants, protection, landwalk, granted ward and abilities, static conditions, equip qualities, trigger subjects.
Probe sentences use general wording, not one card's sentence (C8); each shape is read only where the manifest says so
(C3), each refusal is by name (C4), and an older stamp keeps its verdict (I13)."""

import copy
import json
import re
import sys
from pathlib import Path

import pytest

from conftest import require_checker_or_skip
from mtg_compiler import grants
from mtg_compiler.oracle_v06 import ManifestOracle, schema_first_verdicts
from mtg_compiler.patterns import match_pattern, parse_activation_costs, parse_text
from mtg_compiler.search import Refused
from mtg_compiler.version import ENGINE_VERSION, manifest_dsl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from deck_report import compile_card, judge_card  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
DSL = manifest_dsl()
SCHEMA = json.loads((ROOT / "schema" / f"card-dsl.v{DSL}.json").read_text(encoding="utf-8"))
ORACLE = ManifestOracle(MANIFEST)
HOST = {"of": "permanent", "relation": "host"}
YOURS = {"controller": "you", "mode": "each", "of": "permanent", "types": ["Creature"]}
EQUIPMENT = "Artifact — Equipment"


def _scry(text, type_line=EQUIPMENT, name="Batch Probe", cost="{2}"):
    return {"oracle_id": "probe-" + name.lower().replace(" ", "-"), "name": name, "mana_cost": cost,
            "type_line": type_line, "oracle_text": text, "color_identity": ["W"], "layout": "normal",
            "set": "tst", "set_type": "expansion", "games": ["paper"], "power": "2", "toughness": "2"}


def _read(text, dsl=DSL):
    abilities, spell, modes, residue, missing = parse_text(text, dsl)
    assert not residue and not missing, (residue, missing)
    return abilities


def _supported(card):
    """True only when the oracle supports the card (a Result tuple is always truthy, so read ``supported``)."""
    return schema_first_verdicts(ORACLE, {"schemaVersion": DSL, "cards": [card]}, SCHEMA)[1][0].supported


def _card(text, type_line=EQUIPMENT):
    card, residue = compile_card(_scry(text, type_line), DSL, MANIFEST)
    assert card is not None, residue
    return card


def _pid(text, dsl=DSL):
    pat, _m = match_pattern(text, dsl)
    return pat["id"] if pat else None


# ------------------------------------------------------------------------------------------------- P066 statics
@pytest.mark.parametrize("text,expected", [
    ("Equipped creature has haste and shroud.",
     [{"static": "grantKeyword", "keyword": "haste"}, {"static": "grantKeyword", "keyword": "shroud"}]),
    ("Equipped creature can't be blocked and has shroud.",
     [{"static": "grantKeyword", "keyword": "cant_be_blocked"}, {"static": "grantKeyword", "keyword": "shroud"}]),
    ("Equipped creature has swampwalk and ward {3}.",
     [{"static": "grantKeyword", "keyword": "landwalk", "walk": {"of": "permanent", "subtypes": ["Swamp"]}},
      {"static": "grantKeyword", "keyword": "ward", "cost": "{3}"}]),
    ("Equipped creature has nonbasic landwalk.",
     [{"static": "grantKeyword", "keyword": "landwalk",
       "walk": {"of": "permanent", "types": ["Land"], "notSupertypes": ["Basic"]}}]),
    ("Equipped creature gets +1/+0 and has protection from white and from blue.",
     [{"static": "modifyPT", "power": 1, "toughness": 0},
      {"static": "grantKeyword", "keyword": "protection", "from": {"colors": ["W", "U"]}}]),
    ("Equipped creature gets +2/+2 and has protection from each color that's not in your commander's color identity.",
     [{"static": "modifyPT", "power": 2, "toughness": 2},
      {"static": "grantKeyword", "keyword": "protection", "from": {"quality": "colorsOutsideCommanderIdentity"}}]),
    ("Equipped creature has ward {1}, is a Ninja in addition to its other types, and can't be blocked.",
     [{"static": "grantKeyword", "keyword": "ward", "cost": "{1}"},
      {"static": "changeTypes", "addSubtypes": ["Ninja"]},
      {"static": "grantKeyword", "keyword": "cant_be_blocked"}]),
])
def test_an_equipped_creature_grant_is_one_static_per_item(text, expected):
    got = _read(text)
    assert got == [{"kind": "static", **e, "affected": HOST, "duration": "indefinite"} for e in expected]
    assert _supported(_card(text + "\nEquip {2}"))


def test_a_group_grant_reads_the_staticAffected_word():
    got = _read("Creatures you control have menace and protection from green.")
    assert [a["affected"] for a in got] == [YOURS, YOURS]
    assert got[1]["from"] == {"colors": ["G"]}
    assert _supported(_card("Creatures you control have menace and protection from green.", "Artifact"))


def test_a_quoted_ability_is_a_grantAbility_judged_as_a_card_ability():
    got = _read('Equipped creature gets +1/+1 and has "{2}, {T}: Tap target creature."')
    assert got[1] == {"kind": "static", "static": "grantAbility", "affected": HOST, "duration": "indefinite",
                      "ability": {"kind": "activated", "costs": [{"cost": "mana", "amount": "{2}"}, {"cost": "tap"}],
                                  "effects": [{"node": "tap", "target": {"mode": "target", "of": "permanent",
                                                                         "types": ["Creature"]}}]}}
    quoted_trigger = ('Equipped creature has "Whenever a creature with flying blocks or becomes blocked by this'
                      ' creature, destroy that creature."')
    ab = _read(quoted_trigger)[0]["ability"]
    assert ab["trigger"] == {"on": "blocks", "orOn": ["becomesBlocked"], "source": {"self": True},
                             "partner": {"of": "permanent", "keywords": ["flying"]}}
    assert _supported(_card(quoted_trigger + "\nEquip {1}"))


def test_an_unread_quoted_ability_leaves_the_sentence():
    _a, _s, _m, residue, missing = parse_text('Equipped creature has "Whenever this creature attacks, frobnicate."', DSL)
    assert residue or missing


@pytest.mark.parametrize("text,cond", [
    ("As long as equipped creature is legendary, it has trample and vigilance.",
     {"condition": "host", "selector": {"of": "permanent", "supertypes": ["Legendary"]}}),
    ("As long as equipped creature is a Wizard, it has flying.",
     {"condition": "host", "selector": {"of": "permanent", "subtypes": ["Wizard"]}}),
    ("During your turn, equipped creature gets +1/+0 and has double strike.", {"condition": "turn", "whose": "you"}),
])
def test_a_condition_prefix_is_the_while_of_each_static(text, cond):
    got = _read(text)
    assert got and all(a["while"] == cond and a["duration"] == "asLongAs" and a["affected"] == HOST for a in got)
    assert _supported(_card(text + "\nEquip {2}"))


def test_controls_a_noun_on_this_creature_is_affected_self():
    got = _read("As long as you control a legendary Wizard, this creature gets +2/+0 and has flying.")
    assert [a["affected"] for a in got] == [{"self": True}] * 2
    assert got[0]["while"] == {"condition": "controls",
                               "selector": {"of": "permanent", "supertypes": ["Legendary"], "subtypes": ["Wizard"]}}


def test_in_your_graveyard_is_the_zone_with_a_controls_condition():
    got = _read("As long as this card is in your graveyard and you control a Forest, creatures you control have trample.")
    assert got == [{"kind": "static", "static": "grantKeyword", "keyword": "trample", "affected": YOURS,
                    "duration": "asLongAs", "zone": "graveyard",
                    "while": {"condition": "controls", "selector": {"of": "permanent", "subtypes": ["Forest"]}}}]


def test_an_older_stamp_keeps_its_verdict():
    for text in ("Equipped creature has haste and shroud.", "Equipped creature has nonbasic landwalk.",
                 "Protection from black"):
        assert _pid(text, "0.24") != "P066_static_grants" and _pid(text, "0.24") != "P067_keyword_line"
    assert _pid("Equipped creature has flying.", DSL) == "P038_equipped_keyword"      # P037-P039 keep old sentences


def test_protection_from_anything_but_colours_is_refused_by_name():
    _a, _s, _m, _r, missing = parse_text("Equipped creature has protection from creatures.", DSL)
    assert [m["construct"] for m in missing] == ["keyword_protection"]
    _a, _s, _m, _r, missing = parse_text("Protection from everything", DSL)
    assert [m["construct"] for m in missing] == ["keyword_protection"]


@pytest.mark.parametrize("ablate,name", [
    (lambda m: m["v06"]["abilityKinds"]["static"]["fields"]["from"].update(since="0.50"), "keyword_protection"),
    (lambda m: m["v06"]["abilityKinds"]["static"]["fields"]["from"]["fields"]["quality"].update(values=[]),
     "keyword_protection"),
])
def test_ablation_the_protection_gates_are_named(ablate, name):
    m = copy.deepcopy(MANIFEST)
    ablate(m)
    text = "Equipped creature has protection from each color that's not in your commander's color identity."
    built = grants.build_static(re.match(grants.STATIC_REGEX, text, re.IGNORECASE), m, DSL)
    assert isinstance(built, Refused) and built.construct == name


def test_ablation_a_keyword_value_from_a_later_minor_is_unread():
    m = copy.deepcopy(MANIFEST)
    m["v06"]["abilityKinds"]["static"]["fields"]["keyword"]["valuesSince"]["landwalk"] = "0.50"
    text = "Equipped creature has nonbasic landwalk."
    assert grants.build_static(re.match(grants.STATIC_REGEX, text, re.IGNORECASE), m, DSL) is None


# ------------------------------------------------------------------------------------------------- P067 keyword lines
def test_a_protection_line_is_one_keyword_ability_per_colour():
    assert _read("Protection from white and from black") == [
        {"kind": "keyword", "keyword": "protection", "from": {"colors": ["W"]}},
        {"kind": "keyword", "keyword": "protection", "from": {"colors": ["B"]}}]
    assert _supported(_card("Protection from black", "Creature — Human"))


def test_a_landwalk_line_is_a_landwalk_keyword():
    assert _read("Islandwalk") == [{"kind": "keyword", "keyword": "landwalk",
                                    "walk": {"of": "permanent", "subtypes": ["Island"]}}]


def test_ablation_the_protection_keyword_value_is_named():
    m = copy.deepcopy(MANIFEST)
    m["v06"]["abilityKinds"]["keyword"]["fields"]["keyword"]["valuesSince"]["protection"] = "0.50"
    built = grants.build_keyword_line(re.match(grants.KEYWORD_LINE_REGEX, "Protection from red", re.IGNORECASE), m, DSL)
    assert isinstance(built, Refused) and built.construct == "keyword_protection"


# ------------------------------------------------------------------------------------------------- P068 equip
@pytest.mark.parametrize("text,target", [
    ("Equip legendary creature {1}", {"of": "permanent", "supertypes": ["Legendary"]}),
    ("Equip commander {3}", {"of": "permanent", "commander": True}),
    ("Equip Wizard {2}", {"of": "permanent", "subtypes": ["Wizard"]}),
])
def test_equip_with_a_quality_is_the_equip_target(text, target):
    assert _read(text) == [{"kind": "keyword", "keyword": "equip",
                            "costs": [{"cost": "mana", "amount": re.search(r"\{\d+\}", text).group(0)}],
                            "target": target}]
    assert _supported(_card(text + "\nEquip {4}"))


def test_ablation_the_equip_target_field_is_named():
    m = copy.deepcopy(MANIFEST)
    m["v06"]["abilityKinds"]["keyword"]["fields"]["target"]["since"] = "0.50"
    built = grants.build_equip(re.match(grants.EQUIP_REGEX, "Equip commander {3}", re.IGNORECASE), m, DSL)
    assert isinstance(built, Refused) and built.construct == "equip_quality"


# ------------------------------------------------------------------------------------------------- P069-P073 triggers, tap
def test_a_watched_attacker_gains_a_keyword_on_the_trigger_object():
    got = _read("Whenever a Knight you control attacks, it gains first strike until end of turn.")
    assert got == [{"kind": "triggered", "trigger": {"on": "attacks", "source": {"of": "permanent", "controller": "you",
                                                                                  "subtypes": ["Knight"]}},
                    "effects": [{"node": "grantKeyword", "keyword": "first_strike", "duration": "untilEndOfTurn",
                                 "target": {"of": "permanent", "ref": "triggerObject"}}]}]
    assert _supported(_card("Whenever a Knight you control attacks, it gains first strike until end of turn.",
                            "Enchantment"))


def test_a_group_pump_after_a_self_trigger_is_each_of_the_group():
    got = _read("Whenever ~ attacks, Knight creatures you control get +1/+0 until end of turn.")
    assert got[0]["effects"] == [{"node": "pump", "power": 1, "toughness": 0, "duration": "untilEndOfTurn",
                                  "target": {"of": "permanent", "controller": "you", "subtypes": ["Knight"],
                                             "types": ["Creature"], "mode": "each"}}]


def test_attach_then_grant_joins_the_two_sentences():
    got = _read("When this Equipment enters, attach it to target creature you control. That creature gains vigilance"
                " and lifelink until end of turn.")
    assert got[0]["effects"][1] == {"node": "grantKeyword", "keywords": ["vigilance", "lifelink"],
                                    "duration": "untilEndOfTurn", "target": {"of": "permanent", "ref": "chosenTarget"}}
    assert got[0]["effects"][0]["attachment"] == {"self": True}


def test_a_lone_that_creature_gains_is_residue():
    _a, _s, _m, residue, missing = parse_text("That creature gains vigilance until end of turn.", DSL)
    assert residue or missing


@pytest.mark.parametrize("fn,text,rx,ablate,name", [
    (grants.build_attacks_gains, "Whenever a Knight you control attacks, it gains flying until end of turn.",
     grants.ATTACKS_GAINS_REGEX, lambda m: m["v06"]["triggerShapes"]["grantKeyword"].remove("triggerObject"),
     "trigger_object"),
    (grants.build_group_pump, "Whenever ~ attacks, Knight creatures you control get +1/+1 until end of turn.",
     grants.GROUP_PUMP_REGEX, lambda m: m["v06"]["abilityKinds"]["triggered"]["effectsImplemented"].remove("pump"),
     "trigger_group_pump"),
    (grants.build_attach_then_grant, "When this Equipment enters, attach it to target creature you control. That"
     " creature gains flying until end of turn.", grants.ATTACH_THEN_GRANT_REGEX,
     lambda m: m["v06"]["triggerShapes"]["grantKeyword"].remove("chosenTarget"), "trigger_attach_then_grant"),
    (grants.build_partner, "Whenever a creature with flying blocks or becomes blocked by this creature, destroy that"
     " creature.", grants.PARTNER_REGEX,
     lambda m: m["v06"]["abilityKinds"]["triggered"]["fields"]["trigger"]["fields"].pop("partner"), "trigger_partner"),
])
def test_ablation_each_trigger_gate_is_named(fn, text, rx, ablate, name):
    m = copy.deepcopy(MANIFEST)
    ablate(m)
    built = fn(re.match(rx, text, re.IGNORECASE), m, DSL)
    assert isinstance(built, Refused) and built.construct == name, built


def test_activated_tap_and_its_gate():
    assert _read("{1}, {T}: Tap target creature.")[0]["effects"] == [
        {"node": "tap", "target": {"mode": "target", "of": "permanent", "types": ["Creature"]}}]
    m = copy.deepcopy(MANIFEST)
    m["v06"]["activatedTargets"]["tap"] = []
    built = grants.build_tap(re.match(grants.TAP_REGEX, "{1}, {T}: Tap target creature.", re.IGNORECASE), m, DSL,
                             parse_activation_costs)
    assert isinstance(built, Refused) and built.construct == "activated_tap"


# ------------------------------------------------------------------------------------------------- the engine checker
@pytest.mark.parametrize("text,type_line", [
    ("Equipped creature has haste and shroud.\nEquip {0}", EQUIPMENT),
    ("Equipped creature gets +1/+1 and has protection from black and from red.\nEquip {2}", EQUIPMENT),
    ("As long as equipped creature is legendary, it has hexproof.\nEquip {1}", EQUIPMENT),
    ("During your turn, equipped creature gets +2/+0 and has first strike.\nEquip {2}", EQUIPMENT),
    ('Equipped creature gets +1/+1 and has vigilance and "{3}, {T}: Tap target creature."\nEquip {2}', EQUIPMENT),
    ("Protection from black", "Creature — Human Samurai"),
    ("Flying\nWhenever a Dragon you control attacks, it gains double strike until end of turn.", "Creature — Dragon"),
])
def test_the_engine_checker_accepts_the_new_shapes(text, type_line):
    require_checker_or_skip()
    rec = judge_card("Batch Probe", _scry(text, type_line), ORACLE, SCHEMA, DSL, True, MANIFEST)
    assert rec["fullySupported"], rec
