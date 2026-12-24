"""Ruling COMPILER-2026-11-29-f2076dc steps 2-6: the colour indicator, counted amounts, activated-ability cost
modifiers, "X spells and Y spells" and the intake render rows."""

import gzip
import json
import re
import sys
from pathlib import Path

import pytest

from mtg_compiler.version import manifest_dsl

from conftest import require_checker_or_skip
from mtg_compiler.cost_modifiers import REGEX, build_cost_modifier
from mtg_compiler.oracle_v06 import ManifestOracle
from mtg_compiler.patterns import parse_text
from mtg_compiler.search import Refused
from mtg_compiler.version import ENGINE_VERSION

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from deck_report import compile_card, judge_card  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
SCHEMA = json.loads((ROOT / "schema" / "card-dsl.v0.17.json").read_text(encoding="utf-8"))
ORACLE = ManifestOracle(MANIFEST)
DSL = "0.17"
NAMES = {"Crimson Kobolds", "Dryad Arbor", "Embercleave", "The Lonely Mountain", "Earthquake Dragon",
         "Dwarven Mauler", "Excalibur, Sword of Eden", "Pearl Medallion"}
_REAL = {}


def real(name):
    if not _REAL:
        with gzip.open(ROOT / "data" / "oracle" / "oracle-cards-20261127.jsonl.gz", "rt", encoding="utf-8") as f:
            for line in f:
                c = json.loads(line)
                if c["name"] in NAMES and c["name"] not in _REAL:
                    _REAL[c["name"]] = c
    return _REAL[name]


def _build(text):
    m = re.match(REGEX, text, re.IGNORECASE)
    return build_cost_modifier(m, MANIFEST, DSL) if m else "no-match"


def _probe(text, type_line="Artifact", mana="{3}", **extra):
    return {"oracle_id": "probe-2", "name": "Part Two Probe", "mana_cost": mana, "type_line": type_line,
            "oracle_text": text, "color_identity": [], "layout": "normal", "set": "tst",
            "set_type": "expansion", "games": ["paper"], **extra}


def _supported(scry):
    require_checker_or_skip()
    rec = judge_card(scry["name"], scry, ORACLE, SCHEMA, DSL, True, MANIFEST)
    assert rec["compilerVerdict"] == "supported" and rec["fullySupported"], rec


# ------------------------------------------------------------------ colour indicator

def test_crimson_kobolds_carries_its_colour_indicator():
    card, residue = compile_card(real("Crimson Kobolds"), DSL, MANIFEST)
    assert residue == [] and card["colors"] == ["R"]
    _supported(real("Crimson Kobolds"))


def test_colors_is_never_copied_from_colors_or_color_identity():
    card, _ = compile_card(_probe("", mana="{1}{R}", colors=["R"], color_identity=["R"]), DSL, MANIFEST)
    assert "colors" not in card


def test_no_colors_without_a_manifest_that_declares_printed_colours():
    older = json.loads(json.dumps(MANIFEST))
    del older["v06"]["printedColors"]
    card, _ = compile_card(real("Crimson Kobolds"), DSL, older)
    assert "colors" not in card


def test_a_multi_face_card_gets_no_card_level_colors():
    scry = _probe("", type_line="Creature — Human", color_indicator=["G"], layout="transform")
    scry["card_faces"] = [{"name": "A", "type_line": "Creature — Human", "oracle_text": ""},
                          {"name": "B", "type_line": "Creature — Wolf", "oracle_text": "", "color_indicator": ["G"]}]
    card, residue = compile_card(scry, DSL, MANIFEST)
    assert card is None and "multi-face" in residue[0]


def test_the_fetch_trim_keeps_the_colour_indicator():
    from mtg_compiler.oracle_fields import trim_card
    assert trim_card({"name": "K", "color_indicator": ["R"]})["color_indicator"] == ["R"]


# ------------------------------------------------------------------ counted amounts

EMBERCLEAVE = {"direction": "reduce", "amount": {"mana": "{1}", "per": {
    "of": "permanent", "types": ["Creature"], "controller": "you", "attacking": True}}}
DRAGON = {"direction": "reduce", "amount": {"totalManaValue": {
    "of": "permanent", "subtypes": ["Dragon"], "controller": "you"}}}


@pytest.mark.parametrize("text,field", [
    ("This spell costs {1} less to cast for each attacking creature you control.", EMBERCLEAVE),
    ("This spell costs {X} less to cast, where X is the total mana value of Dragons you control.", DRAGON),
    ("This spell costs {1} less to cast for each attacking creature.",
     {"direction": "reduce", "amount": {"mana": "{1}", "per": {"of": "permanent", "types": ["Creature"],
                                                                "attacking": True}}}),
    ("This spell costs {2} less to cast for each creature your opponents control.",
     {"direction": "reduce", "amount": {"mana": "{2}", "per": {"of": "permanent", "types": ["Creature"],
                                                                "controller": "opponent"}}}),
    ("This spell costs {1} less to cast for each creature on the battlefield.",
     {"direction": "reduce", "amount": {"mana": "{1}", "per": {"of": "permanent", "types": ["Creature"]}}}),
    ("This spell costs {1} more to cast for each other legendary permanent you control.",
     {"direction": "increase", "amount": {"mana": "{1}", "per": {"of": "permanent", "other": True,
                                                                  "supertypes": ["Legendary"], "controller": "you"}}}),
    ("This spell costs {X} less to cast, where X is the total mana value of noncreature artifacts you control.",
     {"direction": "reduce", "amount": {"totalManaValue": {"of": "permanent", "notTypes": ["Creature"],
                                                           "types": ["Artifact"], "controller": "you"}}}),
])
def test_counted_self_modifiers(text, field):
    assert _build(text) == {"self": field}
    _supported(_probe(text))


def test_a_counted_static_modifier():
    got = _build("Creature spells you cast cost {1} less to cast for each Equipment you control.")
    assert got["ability"]["amount"] == {"mana": "{1}", "per": {"of": "permanent", "subtypes": ["Equipment"],
                                                               "controller": "you"}}
    assert got["ability"]["affected"] == {"of": "spell", "controller": "you", "types": ["Creature"]}


# ------------------------------------------------------------------ "token" as the counted noun (ruling 563b1c0 item 2)

@pytest.mark.parametrize("phrase,per", [
    ("creature token you control", {"controller": "you", "types": ["Creature"], "token": True}),
    ("token you control", {"controller": "you", "token": True}),
    ("Treasure token you control", {"controller": "you", "subtypes": ["Treasure"], "token": True}),
    ("other creature token you control", {"controller": "you", "other": True, "types": ["Creature"], "token": True}),
    ("creature token on the battlefield", {"types": ["Creature"], "token": True}),
])
def test_a_count_of_tokens(phrase, per):
    got = _build(f"This spell costs {{1}} less to cast for each {phrase}.")
    assert got == {"self": {"direction": "reduce", "amount": {"mana": "{1}", "per": {"of": "permanent", **per}}}}, got


def test_a_total_mana_value_of_tokens():
    got = _build("This spell costs {X} less to cast, where X is the total mana value of creature tokens you control.")
    assert got["self"]["amount"] == {"totalManaValue": {"of": "permanent", "controller": "you",
                                                        "types": ["Creature"], "token": True}}


def test_a_token_count_card_compiles_and_the_engine_loads_it():
    scry = _probe("This spell costs {1} less to cast for each creature token you control.", "Creature — Bird",
                  "{5}{W}", power="2", toughness="2")
    card, residue = compile_card(scry, DSL, MANIFEST)
    assert residue == [] and card["costModifier"]["amount"]["per"]["token"] is True
    _supported(scry)


def test_a_manifest_without_the_token_count_position_refuses_it():
    man = json.loads(json.dumps(MANIFEST))
    man["v06"]["selector"]["fields"]["token"]["positions"].remove("effectCount")
    text = "This spell costs {1} less to cast for each creature token you control."
    got = build_cost_modifier(re.match(REGEX, text, re.IGNORECASE), man, DSL)
    assert isinstance(got, Refused) and got.construct == "cost_modifier_counted", got


def test_a_target_that_is_a_token_is_still_refused():
    # `token` has no `costTargets` position: reading the noun must not let it through there.
    got = _build("Equip abilities you activate that target a creature token cost {1} less to activate.")
    assert isinstance(got, Refused) and got.construct == "cost_modifier_activated", got


@pytest.mark.parametrize("text", [
    "This spell costs {1} less to cast for each creature card in your graveyard.",
    "This spell costs {1} less to cast for each creature in your party.",
    "This spell costs {1} less to cast for each creature that died this turn.",
    "This spell costs {1} less to cast for each creature you control with a +1/+1 counter on it.",
    "This spell costs {1} less to cast for each artifact and enchantment you control.",
    "This spell costs {1} less to cast for each red permanent you control.",
    "This spell costs {1} less to cast for each token token you control.",
    "This spell costs {1} less to cast for each nontoken creature token you control.",
    "This spell costs {1} less to cast for each creature token.",
    "This spell costs {1} less to cast for each creature.",
    "This spell costs {1} less to cast for each Dragons you control.",
    "This spell costs {X} less to cast, where X is the total mana value of historic permanents you control.",
    "This spell costs {X} less to cast, where X is the total mana value of cards in your graveyard.",
])
def test_a_count_the_manifest_cannot_say_is_refused_by_name(text):
    got = _build(text)
    assert isinstance(got, Refused) and got.construct == "cost_modifier_counted", got


def test_historic_counts_from_engine_0_3_57_and_not_before():
    text = "This spell costs {X} less to cast, where X is the total mana value of historic permanents you control."
    m = re.match(REGEX, text, re.IGNORECASE)
    assert build_cost_modifier(m, MANIFEST, manifest_dsl())["self"]["amount"]["totalManaValue"]["historic"] is True
    assert "700.6" in build_cost_modifier(m, MANIFEST, "0.39").reason


@pytest.mark.parametrize("text", [
    "This spell costs {X} less to cast, where X is the greatest power among creatures you control.",
    "~ deals X damage to any target, where X is the total mana value of Dragons you control.",
    "This ability costs {X} less to activate, where X is the total mana value of Dragons you control.",
    "This spell costs {X} less to cast, where X is the total mana value of Dragons you control and X is even.",
])
def test_every_other_bare_x_keeps_m01(text):
    _a, _s, _m, residue, missing = parse_text(text, DSL)
    assert residue == [text] and [m["construct"] for m in missing] == ["variable_x"]


@pytest.mark.parametrize("name,field", [("Embercleave", EMBERCLEAVE), ("Earthquake Dragon", DRAGON)])
def test_the_named_cards_compile_their_cost_sentence_only(name, field):
    from mtg_compiler.normalize import normalize_card
    text = normalize_card(real(name))["faces"][0]["oracle_text"]
    abilities, _s, _m, residue, _missing = parse_text(text, DSL)
    assert [a["_selfCostModifier"] for a in abilities if "_selfCostModifier" in a] == [field]
    assert residue and not any("costs {" in r for r in residue)


def test_excalibur_stays_refused_by_name():
    from mtg_compiler.normalize import normalize_card
    text = normalize_card(real("Excalibur, Sword of Eden"))["faces"][0]["oracle_text"]
    _a, _s, _m, residue, missing = parse_text(text, DSL)
    assert any("historic" in r for r in residue)
    assert "cost_modifier_counted" in [m["construct"] for m in missing]


# ------------------------------------------------------------------ "This ability costs ..."

PER_EQUIP = {"direction": "reduce", "amount": {"mana": "{1}", "per": {
    "of": "permanent", "subtypes": ["Equipment"], "controller": "you"}}}


@pytest.mark.parametrize("tail,field", [
    ("This ability costs {1} less to activate for each Equipment you control.", PER_EQUIP),
    ("This ability costs {1} less to activate.", {"direction": "reduce", "amount": {"mana": "{1}"}}),
])
def test_this_ability_costs_is_the_abilitys_own_field(tail, field):
    scry = _probe("{4}, {T}: Draw a card. " + tail)
    card, residue = compile_card(scry, DSL, MANIFEST)
    assert residue == [], residue
    assert [a["costModifier"] for a in card["abilities"]] == [field]
    assert "costModifier" not in card
    _supported(scry)


def test_the_modifier_belongs_to_its_own_line():
    card, residue = compile_card(_probe("{1}, {T}: Draw a card.\n{4}, {T}: Draw a card. This ability costs {1} "
                                        "less to activate."), DSL, MANIFEST)
    assert residue == []
    assert ["costModifier" in a for a in card["abilities"]] == [False, True]


@pytest.mark.parametrize("text", [
    "This ability costs {1} less to activate.",                                            # no ability to belong to
    "{4}, {T}: Draw a card.\nThis ability costs {1} less to activate.",                    # another line
    "{4}, {T}: Draw a card. This ability costs {1} more to activate.",
    "{4}, {T}: Draw a card. This ability costs {1} less to activate if you control a Wizard.",
    "{4}, {T}: Draw a card. This ability costs {1} less to activate for each card in your hand.",
    "{4}, {T}: Draw a card. This ability costs {1} less to activate during your turn.",
    "{4}, {T}: Draw a card. This ability costs {1} less to activate. This ability costs {2} less to activate.",
])
def test_other_activate_sentences_keep_the_card_out(text):
    card, residue = compile_card(_probe(text), DSL, MANIFEST)
    assert card is None and any("to activate" in r for r in residue), (card, residue)


def test_the_lonely_mountain_reads_its_cost_sentence_and_stays_out_for_its_token():
    card, residue = compile_card(real("The Lonely Mountain"), DSL, MANIFEST)
    assert card is None
    assert any("Dwarf creature token" in r for r in residue)
    assert not any("costs {1} less" in r for r in residue)


# ------------------------------------------------------------------ appliesTo activated

def _act(affected_extra=None, **extra):
    return {"kind": "costModifier", "appliesTo": "activated", "direction": "reduce", "amount": {"mana": "{2}"},
            "affected": {"of": "permanent", "controller": "you"}, **extra}


@pytest.mark.parametrize("text,ability", [
    ("Equip abilities you activate that target this creature cost {2} less to activate.",
     _act(keywordAbility="equip", targeting={"self": True})),
    ("Equip abilities you activate cost {2} less to activate.", _act(keywordAbility="equip")),
    ("Activated abilities you activate cost {2} less to activate.", _act()),
    ("Abilities you activate that target a creature you control cost {2} less to activate.",
     _act(targeting={"of": "permanent", "types": ["Creature"], "controller": "you"})),
])
def test_abilities_you_activate(text, ability):
    assert _build(text) == {"ability": ability}
    _supported(_probe(text))


def test_dwarven_mauler_is_supported():
    card, residue = compile_card(real("Dwarven Mauler"), DSL, MANIFEST)
    assert residue == []
    assert card["abilities"] == [_act(keywordAbility="equip", targeting={"self": True})]
    _supported(real("Dwarven Mauler"))


@pytest.mark.parametrize("text", [
    "Activated abilities of creatures you control cost {2} less to activate.",
    "Boast abilities you activate cost {1} less to activate.",
    "Cycling abilities you activate cost {2} less to activate.",
    "Equip abilities you activate that target enchanted creature cost {1} less to activate.",
    "Equip abilities you activate that target a legendary creature cost {1} less to activate.",
    "Equip abilities you activate cost {1} more to activate.",
    "Equip abilities you activate cost {1} less to activate for each Dragon you control.",
    "Abilities your opponents activate that target a Merfolk you control cost {1} more to activate.",
    "During your turn, creatures you control have first strike and equip abilities you activate cost {1} less to activate.",
])
def test_other_activated_wording_is_refused_by_name(text):
    got = _build(text)
    assert isinstance(got, Refused) and got.construct.startswith("cost_modifier_"), got


# ------------------------------------------------------------------ "X spells and Y spells"

@pytest.mark.parametrize("a,b", [("Kithkin", "Soldier"), ("Merfolk", "Wizard"), ("Elemental", "Warrior")])
def test_x_spells_and_y_spells(a, b):
    got = _build(f"{a} spells and {b} spells you cast cost {{1}} less to cast.")
    assert got["ability"]["affected"] == {"of": "spell", "controller": "you", "anySubtypes": [a, b]}


def test_x_spells_and_y_spells_of_colours_is_one_modifier():
    got = _build("Blue spells and red spells you cast cost {1} less to cast.")
    assert got["ability"]["affected"] == {"of": "spell", "controller": "you", "anyColors": ["U", "R"]}


@pytest.mark.parametrize("text", [
    "Red spells and Goblin spells you cast cost {1} less to cast.",      # two kinds: the selector cannot say "or"
    "Creature spells and red creature spells you cast cost {1} less to cast.",
    "Kithkin spells and spells you cast cost {1} less to cast.",
    "Noncreature spells and nonland spells you cast cost {1} less to cast.",   # a union, not "none of them"
])
def test_a_mixed_pair_builds_nothing(text):
    assert _build(text) is None


# ------------------------------------------------------------------ intake render rows (finding 6)

@pytest.mark.parametrize("text", [
    "White spells you cast cost {1} less to cast.",
    "Spells your opponents cast cost {2} more to cast.",
    "This spell costs {1} less to cast for each attacking creature you control.",
    "This spell costs {X} less to cast, where X is the total mana value of Dragons you control.",
    "Equip abilities you activate that target this creature cost {2} less to activate.",
    "{4}, {T}: Draw a card. This ability costs {1} less to activate for each Equipment you control.",
])
def test_a_translation_carrying_a_cost_modifier_round_trips(text):
    from mtg_compiler.roundtrip_v06 import Vocabulary, roundtrip
    scry = _probe(text, "Artifact")
    card, residue = compile_card(scry, DSL, MANIFEST)
    assert residue == []
    result = roundtrip(card, scry["oracle_text"], Vocabulary(MANIFEST), scry["type_line"])
    assert result["hard"] == [], result


@pytest.mark.parametrize("text,wrong", [
    ("This spell costs {1} less to cast for each attacking creature you control.",
     lambda c: c["costModifier"]["amount"]["per"].pop("attacking")),
    ("This spell costs {1} less to cast.", lambda c: c["costModifier"].update(direction="increase")),
    ("This spell costs {1} less to cast.", lambda c: c.pop("costModifier")),
    ("White spells you cast cost {1} less to cast.",
     lambda c: c["abilities"][0]["affected"].update(colors=["U"])),
    ("White spells you cast cost {1} less to cast.",
     lambda c: c["abilities"][0]["affected"].pop("controller")),
    ("{4}, {T}: Draw a card. This ability costs {1} less to activate.",
     lambda c: c["abilities"][0].pop("costModifier")),
    ("Equip abilities you activate cost {2} less to activate.",
     lambda c: c["abilities"][0].pop("keywordAbility")),
])
def test_a_translation_with_the_wrong_modifier_is_still_a_hard_mismatch(text, wrong):
    from mtg_compiler.roundtrip_v06 import Vocabulary, roundtrip
    scry = _probe(text)
    card, _ = compile_card(scry, DSL, MANIFEST)
    wrong(card)
    assert roundtrip(card, text, Vocabulary(MANIFEST), scry["type_line"])["hard"]


def test_a_total_mana_value_of_equipment():                   # the plural "Equipment" (ruling 563b1c0 item 3)
    got = _build("This spell costs {X} less to cast, where X is the total mana value of Equipment you control.")
    assert isinstance(got, dict), got
    assert got["self"]["amount"] == {"totalManaValue": {"of": "permanent", "controller": "you",
                                                        "subtypes": ["Equipment"]}}
