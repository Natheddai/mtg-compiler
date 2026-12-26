"""Card batch 3 (ruling COMPILER-2026-12-17-batch3; engine 0.3.38, DSL v0.27; `mtg_compiler/batch3.py`): lands and
entering. Entry replacements (`unless` opponents, `optionalCost` reveal, other scope, `enterAsCopy`, `choose`), the
chosen value in a selector, mana with strings attached (`spendOnly`, `rider`, `couldProduce`, `combinations`), hybrid
mana in activation costs, `activateIf`, damage to each [selector], a random choice among a selector, the attack-count
transform trigger, and transforming double-faced cards. Probe sentences use general wording (any creature type,
colour, land subtype, keyword), not one card's sentence (C8); each shape is read only where the manifest says so
(C3), each refusal is by name (C4), and an older stamp keeps its verdict (I13).

The engine's own `b3-card-*.json` shape files (named in COMPILER_README's "Engine 0.3.38" section) are not in the
relay, so the expected shapes below are written here from the README's text."""

import copy
import json
import re
import sys
from pathlib import Path

import pytest

from conftest import require_checker_or_skip
from mtg_compiler import batch3
from mtg_compiler.oracle_v06 import ManifestOracle, schema_first_verdicts
from mtg_compiler.patterns import PATTERNS, match_pattern, parse_text
from mtg_compiler.search import Refused
from mtg_compiler.version import ENGINE_VERSION, manifest_dsl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from deck_report import compile_card, judge_card  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
DSL = manifest_dsl()
SCHEMA = json.loads((ROOT / "schema" / f"card-dsl.v{DSL}.json").read_text(encoding="utf-8"))
ORACLE = ManifestOracle(MANIFEST)
OLD = "0.26"
YOU = {"controller": "you", "of": "player"}
SELF_ENTRY = {"event": "entersBattlefield", "scope": "self"}


def _entry(instead, **extra):
    return {"kind": "replacement", "replaces": dict(SELF_ENTRY), "instead": instead, "duration": "indefinite", **extra}


def _scry(text, type_line="Land", name="Batch Probe", cost="", **extra):
    return {"oracle_id": "probe-" + name.lower().replace(" ", "-"), "name": name, "mana_cost": cost,
            "type_line": type_line, "oracle_text": text, "color_identity": ["R"], "layout": "normal",
            "set": "tst", "set_type": "expansion", "games": ["paper"], **extra}


def _parse(text, dsl=DSL):
    abilities, _spell, _modes, residue, missing = parse_text(text, dsl)
    return abilities, residue, [m["construct"] for m in missing]


def _read(text, dsl=DSL):
    abilities, residue, missing = _parse(text, dsl)
    assert not residue and not missing, (residue, missing)
    assert len(abilities) == 1, abilities
    return abilities[0]


def _supported(text, type_line="Land", **extra):
    card, residue = compile_card(_scry(text, type_line, **extra), DSL, MANIFEST)
    assert card is not None, residue
    return schema_first_verdicts(ORACLE, {"schemaVersion": DSL, "cards": [card]}, SCHEMA)[1][0].supported


# ------------------------------------------------------------------------------------------------- entry replacements
@pytest.mark.parametrize("text,ability", [
    ("This land enters tapped unless you have two or more opponents.",
     _entry({"node": "enterTapped"}, unless={"condition": "opponents", "atLeast": 2})),
    ("As this land enters, you may reveal a Forest or Island card from your hand. If you don't, this land enters "
     "tapped.", _entry({"node": "enterTapped"}, optionalCost={"kind": "reveal", "from": "hand",
                                                              "card": {"anySubtypes": ["Forest", "Island"]}})),
    ("As this land enters, you may reveal a Swamp card from your hand. If you don't, this land enters tapped.",
     _entry({"node": "enterTapped"}, optionalCost={"kind": "reveal", "from": "hand", "card": {"subtypes": ["Swamp"]}})),
    ("Artifacts your opponents control enter tapped.",
     {"kind": "replacement", "replaces": {"event": "entersBattlefield", "scope": "other",
                                          "affected": {"of": "permanent", "controller": "opponent",
                                                       "types": ["Artifact"]}},
      "instead": {"node": "enterTapped"}, "duration": "indefinite"}),
    ("You may have this artifact enter as a copy of any artifact on the battlefield.",
     _entry({"node": "enterAsCopy", "of": {"of": "permanent", "types": ["Artifact"]}, "optional": True})),
    ("As this enchantment enters, choose a color.", _entry({"node": "choose", "choose": "color"})),
    ("As this artifact enters, choose a creature type.", _entry({"node": "choose", "choose": "creatureType"})),
])
def test_an_entry_replacement_is_the_manifest_shape(text, ability):
    assert _read(text) == ability


@pytest.mark.parametrize("text,affected", [
    ("Spells of the chosen color cost {1} less to cast.", {"of": "spell", "colors": [{"chosen": "color"}]}),
    ("Creature spells of the chosen type cost {1} less to cast.",
     {"of": "spell", "types": ["Creature"], "subtypes": [{"chosen": "creatureType"}]}),
])
def test_the_chosen_value_is_read_back_in_a_cost_modifier_selector(text, affected):
    ability = _read(text)
    assert ability["kind"] == "costModifier" and ability["affected"] == affected


def test_a_choice_and_its_reader_on_one_card_are_supported():
    text = "As this artifact enters, choose a creature type.\nCreature spells of the chosen type cost {1} less to cast."
    assert _supported(text, "Artifact", cost="{3}")


# ------------------------------------------------------------------------------------------------- mana
@pytest.mark.parametrize("text,slot", [
    ("{T}: Add one mana of any color. Spend this mana only to cast a Wizard spell.",
     {"spendOnly": {"cast": {"of": "spell", "subtypes": ["Wizard"]}}}),
    ("{T}: Add {R}. If that mana is spent on a Goblin spell, it gains haste until end of turn.",
     {"rider": {"spentOn": {"of": "spell", "subtypes": ["Goblin"]}, "grantKeyword": "haste",
                "duration": "untilEndOfTurn"}}),
    ("{T}: Add one mana of any color that a land an opponent controls could produce.",
     {"couldProduce": {"of": "permanent", "controller": "opponent", "types": ["Land"]}}),
    ("{1}, {T}: Add {G}{G}, {G}{U}, or {U}{U}.", {"combinations": [["G", "G"], ["G", "U"], ["U", "U"]]}),
])
def test_a_mana_slot_is_the_manifest_shape(text, slot):
    eff = _read(text)["effects"][0]
    assert eff["node"] == "addMana" and {k: eff[k] for k in slot} == slot


def test_hybrid_mana_in_an_activation_cost_is_one_mana_cost():
    ability = _read("{B/G}, {T}: Add {B}{B}, {B}{G}, or {G}{G}.")
    assert ability["costs"] == [{"cost": "mana", "amount": "{B/G}"}, {"cost": "tap"}]


@pytest.mark.parametrize("text,cond", [
    ("{T}: Add {G}. Activate only if you control a Forest or an Island.",
     {"condition": "controls", "selector": {"of": "permanent", "anySubtypes": ["Forest", "Island"]}}),
    ("{T}: Add {C}{C}. Activate only if you control five or more artifacts.",
     {"condition": "controls", "selector": {"of": "permanent", "types": ["Artifact"]}, "atLeast": 5}),
])
def test_activate_if_binds_to_the_ability_on_its_line(text, cond):
    assert _read(text)["activateIf"] == cond


# ------------------------------------------------------------------------------------------------- each, random, transform
@pytest.mark.parametrize("text,target", [
    ("When this enchantment enters, it deals 2 damage to each creature without flying.",
     {"of": "permanent", "types": ["Creature"], "mode": "each", "notKeywords": ["flying"]}),
    ("When this enchantment enters, it deals 1 damage to each creature that doesn't have first strike or vigilance.",
     {"of": "permanent", "types": ["Creature"], "mode": "each", "notKeywords": ["first_strike", "vigilance"]}),
])
def test_damage_to_each_selector(text, target):
    assert _read(text)["effects"][0]["target"] == target


def test_activated_damage_to_each_opponent():
    assert _read("{2}{U}, {T}: This land deals 1 damage to each opponent.")["effects"] == [
        {"node": "damage", "target": "eachOpponent", "amount": 1}]


def test_a_random_choice_among_a_selector_joins_its_destroy_sentence():
    ability = _read("{2}{W}, {T}: Choose a creature at random that attacked this turn. Destroy that creature.")
    assert ability["effects"] == [{"node": "destroy", "target": {"of": "permanent", "types": ["Creature"],
                                                                  "mode": "random", "attackedThisTurn": True}}]


@pytest.mark.parametrize("text,n,kws", [
    ("Whenever you attack with at least three creatures that have flying, transform this enchantment.", 3, ["flying"]),
    ("Whenever you attack with at least two creatures with menace, transform ~.", 2, ["menace"]),
])
def test_the_attack_count_trigger_transforms_the_card(text, n, kws):
    ability = _read(text)
    assert ability["trigger"] == {"on": "attacks", "atLeast": n,
                                  "source": {"of": "permanent", "types": ["Creature"], "controller": "you",
                                             "anyKeywords": kws}}
    assert ability["effects"] == [{"node": "transform", "target": {"self": True}}]


# ------------------------------------------------------------------------------------------------- double-faced cards
def _dfc(front_text, back_text):
    return {"oracle_id": "probe-dfc", "name": "Probe Front // Probe Back", "layout": "transform",
            "color_identity": ["R", "U"], "set": "tst", "set_type": "expansion", "games": ["paper"],
            "card_faces": [
                {"name": "Probe Front", "mana_cost": "{1}{R}", "type_line": "Legendary Enchantment",
                 "oracle_text": front_text},
                {"name": "Probe Back", "mana_cost": "", "type_line": "Legendary Land", "oracle_text": back_text,
                 "color_indicator": ["R"]}]}


def test_a_transforming_double_faced_card_has_two_faces_and_no_back_cost():
    card, residue = compile_card(_dfc(
        "Whenever you attack with at least two creatures that have flying, transform this enchantment.",
        "{T}: Add {U}.\n{2}{U}, {T}: This land deals 1 damage to each opponent."), DSL, MANIFEST)
    assert card is not None, residue
    assert card["layout"] == MANIFEST["v06"]["dfc"]["layout"]
    assert (card["name"], card["id"]) == ("Probe Front", "probe_front")   # the front face names the card (712.8a)
    assert set(card) <= set(MANIFEST["v06"]["dfc"]["cardFields"]) | {"name"}
    front, back = card["faces"]
    assert front["manaCost"] == "{1}{R}" and "manaCost" not in back
    assert not set(front) & set(MANIFEST["v06"]["dfc"]["faceForbidden"]) and "text" not in front
    assert schema_first_verdicts(ORACLE, {"schemaVersion": DSL, "cards": [card]}, SCHEMA)[1][0].supported


def test_a_double_faced_card_with_one_unread_face_is_refused_whole():
    card, residue = compile_card(_dfc("Whenever you attack, transform this enchantment.",
                                      "{T}: Add {U}. Spend this mana only on Tuesdays."), DSL, MANIFEST)
    assert card is None and residue


@pytest.mark.parametrize("layout", ["modal_dfc", "split"])   # `prepare` is compiled since 0.49
def test_other_double_faced_layouts_stay_refused_by_name(layout):
    card, residue = compile_card({**_dfc("{T}: Add {R}.", "{T}: Add {U}."), "layout": layout}, DSL, MANIFEST)
    assert card is None and residue == [f"layout '{layout}' not implemented (multi-face card)"]


def test_a_double_faced_card_at_an_older_stamp_keeps_its_verdict():
    card, residue = compile_card(_dfc("{T}: Add {R}.", "{T}: Add {U}."), OLD, MANIFEST)
    assert card is None and residue == ["layout 'transform' not implemented (multi-face card)"]


# ------------------------------------------------------------------------------------------------- I13, refusals
@pytest.mark.parametrize("text", [
    "This land enters tapped unless you have two or more opponents.",
    "Artifacts your opponents control enter tapped.",
    "As this enchantment enters, choose a color.",
    "{T}: Add one mana of any color that a land an opponent controls could produce.",
    "{1}, {T}: Add {G}{G}, {G}{U}, or {U}{U}.",
    "When this enchantment enters, it deals 2 damage to each creature without flying.",
])
def test_an_older_stamp_keeps_its_verdict(text):
    assert batch3.read(text, OLD, None) is None
    pat, _m = match_pattern(text, OLD)
    assert pat is None or pat["id"] not in batch3.IDS


def test_the_followers_are_unread_at_an_older_stamp():
    assert batch3.follow("Activate only if you control a Forest.", {"kind": "activated"}, OLD) is None


@pytest.mark.parametrize("text,name", [
    ("As this token enters, choose a color.", "token_entry_choice"),
    ("You may have this creature enter as a copy of any card in a graveyard.", "entry_copy_source"),
    ("Creatures and artifacts your opponents control enter tapped.", "entry_other"),
])
def test_an_unbuilt_shape_is_refused_by_name(text, name):
    assert _parse(text)[2] == [name]


@pytest.mark.parametrize("ablate,text,name", [
    (lambda m: m["entryReplacements"]["unless"]["conditions"].remove("opponents"),
     "This land enters tapped unless you have two or more opponents.", "entry_opponents"),
    (lambda m: m["entryReplacements"].pop("optionalCost"),
     "As this land enters, you may reveal a Swamp card from your hand. If you don't, this land enters tapped.",
     "entry_reveal"),
    (lambda m: m["entryReplacements"]["otherScopeNodes"].clear(),
     "Artifacts your opponents control enter tapped.", "entry_other"),
    (lambda m: m["entryReplacements"]["copySourceFields"].remove("types"),
     "You may have this artifact enter as a copy of any artifact on the battlefield.", "entry_copy_source"),
    (lambda m: m["entryReplacements"]["chooseKinds"].remove("color"),
     "As this enchantment enters, choose a color.", "entry_choose"),
    (lambda m: m["v06"]["eachTarget"].update(since="0.50"),
     "When this enchantment enters, it deals 2 damage to each creature without flying.", "each_target"),
    (lambda m: m["v06"]["abilityKinds"]["triggered"]["fields"]["trigger"]["fields"].pop("atLeast"),
     "Whenever you attack with at least two creatures with menace, transform ~.", "attack_count_trigger"),
])
def test_ablation_each_gate_is_named(ablate, text, name, monkeypatch):
    m = copy.deepcopy(MANIFEST)
    ablate(m)
    monkeypatch.setattr(batch3.events, "_manifest", lambda: m)
    got = batch3.read(text, DSL, None)
    assert got is not None, text
    assert got[1].get("missing", {}).get("construct") == name, got


def test_every_new_pattern_is_in_the_audit_with_samples():
    ids = {p["id"] for p in PATTERNS}
    assert set(batch3.IDS) <= ids
    for p in PATTERNS:
        if p["id"] in batch3.IDS:
            assert p["samples"] and p["since"] == batch3.SINCE
            assert re.compile(p["regex"])


# ------------------------------------------------------------------------------------------------- the engine checker
@pytest.mark.parametrize("text,type_line,cost", [
    ("This land enters tapped unless you have two or more opponents.\n{T}: Add {G} or {U}.", "Land", ""),
    ("As this land enters, you may reveal a Swamp or Forest card from your hand. If you don't, this land enters "
     "tapped.\n{T}: Add {B} or {G}.", "Land", ""),
    ("Artifacts your opponents control enter tapped.", "Enchantment", "{1}{U}"),
    ("As this artifact enters, choose a creature type.\nCreature spells of the chosen type cost {1} less to cast.",
     "Artifact", "{3}"),
    ("{T}: Add {C}.\n{1}, {T}: Add {B}{B}, {B}{G}, or {G}{G}.", "Land", ""),
    ("{T}: Add {C}.\n{T}: Add {G}. Activate only if you control a Forest or an Island.", "Land", ""),
])
def test_the_engine_checker_accepts_the_new_shapes(text, type_line, cost):
    require_checker_or_skip()
    rec = judge_card("Batch Probe", _scry(text, type_line, cost=cost), ORACLE, SCHEMA, DSL, True, MANIFEST)
    assert rec["fullySupported"], rec
