"""Card batch 5 (ruling COMPILER-2026-12-18-batch5; engine 0.3.46, DSL v0.30; `mtg_compiler/batch5.py`): computed amounts in
statics (`count`, `keywordValue`, a filtered group), a two-effect spell (`effectLists`), triggers on a source with a keyword
or "this creature or another <noun>", damage by the trigger object's power or by a count, a player-or-planeswalker
recipient, "that many" tokens (`eventAmount`), and a coloured damage replacement. Probe sentences use general wording (any
noun, number, keyword, type), not one card's sentence (C8); each shape is read only where the manifest says so (C3), each
refusal is by name (C4), and an older stamp keeps its verdict (I13).

The engine's own `b5-card-*.json` shape files are not in the relay, so the expected shapes below are written here from
COMPILER_README's "Engine 0.3.45" / "Engine 0.3.46" sections and checked with the engine's checker."""

import copy
import json
import re
import sys
from pathlib import Path

import pytest

from conftest import require_checker_or_skip
from mtg_compiler import batch5
from mtg_compiler.oracle_v06 import ManifestOracle
from mtg_compiler.patterns import PATTERNS, parse_text
from mtg_compiler.roundtrip_v06 import render_selector
from mtg_compiler.search import Refused
from mtg_compiler.version import ENGINE_VERSION, manifest_dsl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from deck_report import compile_card, judge_card  # noqa: E402

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
DSL = manifest_dsl()
SCHEMA = json.loads((ROOT / "schema" / f"card-dsl.v{DSL}.json").read_text(encoding="utf-8"))
ORACLE = ManifestOracle(MANIFEST)
OLD = "0.28"           # before the static amount objects
MID = "0.29"           # before effect lists and the trigger pieces
HOST = {"of": "permanent", "relation": "host"}
TRIGGER_OBJECT = {"of": "permanent", "ref": "triggerObject"}
ANY_TARGET = {"mode": "target", "of": "any"}
YOU_LANDS = {"of": "permanent", "controller": "you", "types": ["Land"]}


def _scry(text, type_line="Enchantment", name="Batch Probe", cost="{2}{R}", **extra):
    return {"oracle_id": "probe-" + name.lower().replace(" ", "-"), "name": name, "mana_cost": cost,
            "type_line": type_line, "oracle_text": text, "color_identity": ["R"], "layout": "normal",
            "set": "tst", "set_type": "expansion", "games": ["paper"], **extra}


def _parse(text, dsl=DSL):
    abilities, spell, _modes, residue, missing = parse_text(text, dsl)
    return abilities, spell, residue, [m["construct"] for m in missing]


def _read(text, dsl=DSL):
    abilities, spell, residue, missing = _parse(text, dsl)
    assert not residue and not missing, (residue, missing)
    assert len(abilities) == 1 and spell is None, (abilities, spell)
    return abilities[0]


def _read_all(text, dsl=DSL):
    abilities, spell, residue, missing = _parse(text, dsl)
    assert not residue and not missing, (residue, missing)
    return abilities, spell


def _compile(text, type_line="Enchantment", dsl=DSL, **extra):
    return compile_card(_scry(text, type_line, **extra), dsl, MANIFEST)


def _supported(card_text, type_line, name="Batch Probe", cost="{2}{R}", checker=False, **extra):
    rec = judge_card(name, _scry(card_text, type_line, name=name, cost=cost, **extra), ORACLE, SCHEMA, DSL, checker,
                     MANIFEST)
    return rec


# ------------------------------------------------------------------------------------------------- P098: static amounts
@pytest.mark.parametrize("text,power,toughness", [
    ("Equipped creature gets +1/+1 for each land you control.", {"kind": "count", "of": YOU_LANDS}, {"kind": "count",
                                                                                                    "of": YOU_LANDS}),
    ("Equipped creature gets +2/+0 for each land you control.", {"kind": "count", "of": YOU_LANDS, "times": 2}, 0),
    ("Equipped creature gets +0/+1 for each artifact you control.", 0,
     {"kind": "count", "of": {"of": "permanent", "controller": "you", "types": ["Artifact"]}}),
])
def test_an_equipped_creature_gets_a_count_for_each_permanent(text, power, toughness):
    assert _read(text) == {"kind": "static", "static": "modifyPT", "affected": HOST, "duration": "indefinite",
                           "power": power, "toughness": toughness}


@pytest.mark.parametrize("text", [
    "Equipped creature gets +1/+1 for each land.",                     # no controller: the count names no zone (C4)
    "Equipped creature gets +0/+0 for each land you control.",         # nothing to add
])
def test_a_for_each_wording_the_manifest_cannot_say_is_not_read(text):
    abilities, spell, residue, missing = _parse(text)
    assert residue and not abilities and spell is None


@pytest.mark.parametrize("other,flag", [("other ", True), ("", False)])
def test_each_creature_of_a_type_gets_the_bushido_it_has(other, flag):
    ab = _read(f"Each {other}Samurai creature you control gets +1/+1 for each point of bushido it has.")
    affected = {"of": "permanent", "mode": "each", "controller": "you", "types": ["Creature"], "subtypes": ["Samurai"]}
    if flag:
        affected["other"] = True
    amount = {"kind": "keywordValue", "keyword": "bushido", "of": "affected"}
    assert ab == {"kind": "static", "static": "modifyPT", "affected": affected, "duration": "indefinite",
                  "power": amount, "toughness": amount}


@pytest.mark.parametrize("text", [
    "Each other Samurai creature you control gets +2/+2 for each point of bushido it has.",   # no `times` on this kind
    "Each other Samurai creature you control gets +1/+1 for each point of flying it has.",
])
def test_a_keyword_value_the_manifest_cannot_say_is_not_built(text):
    abilities, spell, residue, missing = _parse(text)
    assert not abilities and spell is None and (residue or missing)


@pytest.mark.parametrize("mutate,text,construct", [
    (lambda m: m["v06"]["staticAmountNodes"].update(nodes=[]),
     "Equipped creature gets +1/+1 for each land you control.", "static_amount"),
    (lambda m: m["v06"]["abilityKinds"]["static"]["fields"]["power"].update(amountObjectSince="0.49"),
     "Equipped creature gets +1/+1 for each land you control.", "static_amount"),
    (lambda m: m["v06"]["amount"]["kinds"]["count"].pop("implementedPositionsSince"),
     "Equipped creature gets +1/+1 for each land you control.", "static_amount"),
    (lambda m: m["v06"]["amount"]["kinds"]["keywordValue"].update(supportedSince="0.49"),
     "Each other Samurai creature you control gets +1/+1 for each point of bushido it has.", "static_amount"),
    (lambda m: m["v06"]["filteredAffected"].update(nodes=[]),
     "Each other Samurai creature you control gets +1/+1 for each point of bushido it has.", "filtered_affected"),
    (lambda m: m["v06"]["amount"]["kinds"]["keywordValue"]["params"]["keyword"].update(values=["flying"]),
     "Each other Samurai creature you control gets +1/+1 for each point of bushido it has.", "keyword_value"),
])
def test_ablation_each_static_amount_gate_is_named(mutate, text, construct, monkeypatch):
    assert "ability" in batch5.read(text, DSL)[1]                      # the pinned manifest reads it
    m = copy.deepcopy(MANIFEST)
    mutate(m)
    monkeypatch.setattr("mtg_compiler.events._manifest", lambda: m)
    got = batch5.read(text, DSL)
    assert got is not None, text
    assert got[1].get("missing", {}).get("construct") == construct, got


# ------------------------------------------------------------------------------------------------- P099: effect lists
@pytest.mark.parametrize("verb,first", [
    ("Exile", {"node": "moveZone", "target": "targetCreature", "destination": "exile"}),
])
def test_exile_then_its_controller_gains_life_equal_to_its_power(verb, first):
    abilities, spell = _read_all(f"{verb} target creature. Its controller gains life equal to its power.")
    assert abilities == [] and spell == {"targets": "targetCreature", "effects": [first, {
        "node": "gainLife", "target": {"of": "player", "ref": "targetController"},
        "amount": {"kind": "statOf", "stat": "power", "of": "target"}}]}


def test_the_effect_list_is_unread_at_an_older_stamp():
    text = "Exile target creature. Its controller gains life equal to its power."
    assert batch5.join([("Exile target creature.", False), ("Its controller gains life equal to its power.", False)],
                       MID) == [("Exile target creature.", False), ("Its controller gains life equal to its power.", False)]
    assert batch5.read_joined(text, MID) is None
    abilities, spell, residue, missing = _parse(text, MID)
    assert residue


def test_the_destroy_pair_is_left_unread_until_the_engine_checker_accepts_it():
    """Engine finding: a Destroy-first effect list fails the 0.3.46 checker ("no Destroy resolution in log"), so the
    pair is not read (R-5, C4)."""
    text = "Destroy target creature. Its controller gains life equal to its power."
    assert batch5.read_joined(text, DSL) is None


@pytest.mark.parametrize("mutate", [
    lambda m: m["v06"]["effectLists"]["shapes"]["spell"].remove("gainLife.targetController"),
    lambda m: m["v06"]["effectLists"]["shapes"]["spell"].remove("moveZone.targetCreature"),
    lambda m: m["v06"]["effectLists"].update(maxEffects=1),
    lambda m: m["v06"]["effectLists"]["spellTargets"].pop("gainLife.targetController"),
    lambda m: m["v06"]["amount"]["kinds"]["statOf"]["params"]["of"].update(implemented=[]),
    lambda m: m["v06"]["effectLists"].update(since="0.49"),
])
def test_ablation_each_effect_list_gate_is_named(mutate, monkeypatch):
    m = copy.deepcopy(MANIFEST)
    mutate(m)
    monkeypatch.setattr("mtg_compiler.events._manifest", lambda: m)
    got = batch5.read_joined("Exile target creature. Its controller gains life equal to its power.", DSL)
    assert got is not None and got[1]["missing"]["construct"] == "effect_list", got


def test_two_unrelated_sentences_are_not_joined():
    pair = [("Exile target creature.", False), ("You gain 2 life.", False)]
    assert batch5.join(pair, DSL) == pair


# ------------------------------------------------------------------------------------------------- P100 / P101: triggers
def test_a_source_with_a_keyword_enters_and_it_gains_haste():
    ab = _read("Whenever a creature you control with flying enters, it gains haste until end of turn.")
    assert ab == {"kind": "triggered", "trigger": {"on": "entersBattlefield", "source": {
        "of": "permanent", "controller": "you", "types": ["Creature"], "anyKeywords": ["flying"]}},
        "effects": [{"node": "grantKeyword", "keyword": "haste", "duration": "untilEndOfTurn", "target": TRIGGER_OBJECT}]}


def test_it_deals_damage_equal_to_its_power_to_any_target():
    ab = _read("Whenever a creature you control enters, it deals damage equal to its power to any target.")
    assert ab["effects"] == [{"node": "damage", "target": ANY_TARGET, "source": TRIGGER_OBJECT,
                              "amount": {"kind": "statOf", "stat": "power", "of": "triggerObject"}}]


def test_it_deals_x_damage_where_x_is_a_count_of_your_permanents():
    ab = _read("Whenever a Dragon you control enters, it deals X damage to any target, where X is the number of Dragons"
               " you control.")
    dragons = {"of": "permanent", "controller": "you", "subtypes": ["Dragon"]}
    assert ab["trigger"] == {"on": "entersBattlefield", "source": dragons}
    assert ab["effects"] == [{"node": "damage", "target": ANY_TARGET, "source": TRIGGER_OBJECT,
                              "amount": {"kind": "count", "of": dragons}}]


@pytest.mark.parametrize("text", [
    "Whenever a creature you control enters, it deals damage equal to its toughness to any target.",
    "Whenever a creature you control enters, it deals X damage to any target.",          # no "where X is"
    "Whenever a creature you control enters, it deals damage equal to its power to any target, where X is the number"
    " of Dragons you control.",
])
def test_a_damage_wording_the_reader_does_not_cover_stays_unread(text):
    abilities, spell, residue, missing = _parse(text)
    assert not abilities and (residue or missing)


def test_this_creature_or_another_noun_is_checked_against_the_card_itself():
    text = ("Whenever this creature or another Dragon you control enters, it deals X damage to any target, where X is the"
            " number of Dragons you control.")
    card, residue = _compile(text, "Creature — Dragon", power="4", toughness="4")
    assert residue == [] and "_selfOrAnother" not in json.dumps(card)
    assert card["abilities"][0]["trigger"]["source"] == {"of": "permanent", "controller": "you", "subtypes": ["Dragon"]}
    # a card that is not itself a Dragon never reads it as "a Dragon you control" (C4)
    card, residue = _compile(text.replace("Dragon you control", "nontoken Dragon you control"), "Creature — Wizard",
                             dsl="0.37", power="4", toughness="4")
    assert card is None
    # from DSL 0.38 the self part has its own member, so the card need not be the noun (manifest v06.selfOrAnother)
    card, residue = _compile(text, "Creature — Wizard", power="4", toughness="4")
    assert residue == [] and card["abilities"][0]["trigger"]["source"] == {"anyOf": [
        {"self": True}, {"of": "permanent", "controller": "you", "subtypes": ["Dragon"], "other": True}]}


@pytest.mark.parametrize("name,type_line,noun,extra", [
    ("Fíli the Pathfinder", "Legendary Creature — Dwarf Scout", "Dwarf", {"token": False}),
    ("Arahbo, the First Fang", "Legendary Creature — Cat Avatar", "Cat", {"token": False}),
])
def test_self_or_another_keeps_the_card_itself_past_a_narrowing_filter(name, type_line, noun, extra):
    text = f"Whenever {name.split()[0].rstrip(',')} or another nontoken {noun} you control enters, create a 1/1 white {noun} creature token."
    card, residue = compile_card(_scry(text, type_line, name=name, power="2", toughness="2"), DSL, MANIFEST)
    assert residue == []
    require_checker_or_skip()
    rec = _supported(text, type_line, name=name, checker=True, power="2", toughness="2")
    assert rec["fullySupported"], rec
    source = card["abilities"][0]["trigger"]["source"]
    assert source == {"anyOf": [{"self": True},
                                {"of": "permanent", "controller": "you", "subtypes": [noun], **extra, "other": True}]}
    assert render_selector(source).startswith("~ or ")
    # without the manifest key, or before DSL 0.38, the old reading stays (O-31)
    old = {**MANIFEST, "v06": {k: v for k, v in MANIFEST["v06"].items() if k != "selfOrAnother"}}
    subj = f"~ or another nontoken {noun} you control"
    for man, dsl in ((old, DSL), (MANIFEST, "0.37")):
        assert "another" not in batch5.self_or_another(subj, man, dsl)[1]
    assert "another" in batch5.self_or_another(subj, MANIFEST, DSL)[1]
    card, residue = _compile(text, "Enchantment")
    assert card is None and residue


def test_this_creature_or_another_creature_needs_a_creature_card():
    text = "Whenever this creature or another creature you control enters, you gain 1 life."
    card, residue = _compile(text, "Creature — Cleric", power="1", toughness="1")
    assert residue == [] and card["abilities"][0]["trigger"]["source"] == {"of": "permanent", "controller": "you",
                                                                          "types": ["Creature"]}


def test_the_marker_never_leaks_into_a_granted_ability():
    text = ('Equipped creature has "Whenever this creature or another Dragon you control enters, you gain 1 life."\n'
            'Equip {1}')
    card, residue = _compile(text, "Artifact — Equipment")
    assert card is None and residue


def test_combat_damage_to_a_player_or_planeswalker_makes_that_many_tokens():
    ab = _read("Whenever this creature deals combat damage to a player or planeswalker, create that many Treasure"
               " tokens.")
    assert ab["trigger"] == {"on": "dealsDamage", "source": {"self": True}, "combat": True, "recipient": {
        "anyOf": [{"of": "player"}, {"of": "permanent", "types": ["Planeswalker"]}], "of": "any"}}
    assert ab["effects"] == [{"node": "createToken", "predefined": "Treasure", "count": {"kind": "eventAmount"},
                              "target": {"controller": "you", "of": "player"}}]


@pytest.mark.parametrize("text", [
    "Whenever this creature enters, create that many Treasure tokens.",              # "that many" of nothing
    "Whenever this creature attacks, create that many Treasure tokens.",
    "Whenever this creature deals combat damage to a player, create that many Zzyzx tokens.",
])
def test_that_many_tokens_are_read_only_after_a_damage_trigger_and_a_known_token(text):
    abilities, spell, residue, missing = _parse(text)
    assert not abilities and (residue or missing)


def test_the_equipment_that_grants_the_damage_trigger_reads_whole():
    text = ('Equipped creature gets +1/+1 and has trample and "Whenever this creature deals combat damage to a player or'
            ' planeswalker, create that many Treasure tokens."\nEquip {3}')
    card, residue = _compile(text, "Legendary Artifact — Equipment")
    assert residue == []
    grant = [a for a in card["abilities"] if a.get("static") == "grantAbility"][0]
    assert grant["ability"]["effects"][0]["count"] == {"kind": "eventAmount"} and grant["affected"] == HOST


@pytest.mark.parametrize("mutate,text,construct", [
    (lambda m: m["v06"].pop("playerOrPlaneswalker"),
     "Whenever this creature deals combat damage to a player or planeswalker, create that many Treasure tokens.",
     "trigger_recipient"),
    (lambda m: m["v06"]["amount"]["kinds"]["statOf"]["params"]["of"].update(implementedSince={}),
     "Whenever a creature you control enters, it deals damage equal to its power to any target.", "trigger_amount"),
    (lambda m: m["v06"]["amount"]["computedSlots"].pop("damage"),
     "Whenever a Dragon you control enters, it deals X damage to any target, where X is the number of Dragons you"
     " control.", "amount_computed"),
    (lambda m: m["v06"]["effects"]["createToken"]["slots"]["predefined"]["values"].remove("Treasure"),
     "Whenever this creature deals combat damage to a player, create that many Treasure tokens.", "token_effect"),
    (lambda m: m["v06"]["amount"]["computedSlots"].pop("createToken"),
     "Whenever this creature deals combat damage to a player, create that many Treasure tokens.", "amount_that_many"),
])
def test_ablation_each_trigger_gate_is_named(mutate, text, construct, monkeypatch):
    m = copy.deepcopy(MANIFEST)
    mutate(m)
    monkeypatch.setattr("mtg_compiler.events._manifest", lambda: m)
    from mtg_compiler import batch2
    got = batch2.build_trigger(text, m, DSL)
    assert isinstance(got, Refused) and got.construct == construct, got


def test_a_keyword_the_selector_cannot_say_stays_unread(monkeypatch):
    m = copy.deepcopy(MANIFEST)
    m["v06"]["selector"]["fields"]["anyKeywords"]["values"].remove("flying")
    from mtg_compiler import batch2
    assert batch2.build_trigger("Whenever a creature you control with flying enters, it gains haste until end of turn.",
                                m, DSL) is None


@pytest.mark.parametrize("text", [
    "Whenever a creature you control with flying enters, it gains haste until end of turn.",
    "Whenever a creature you control enters, it deals damage equal to its power to any target.",
    "Whenever this creature deals combat damage to a player or planeswalker, create that many Treasure tokens.",
    "Exile target creature. Its controller gains life equal to its power.",
])
def test_the_batch_5_pieces_are_unread_at_an_older_stamp(text):
    abilities, spell, residue, missing = _parse(text, MID)
    assert not abilities and (residue or missing)


@pytest.mark.parametrize("text", [
    "Equipped creature gets +1/+1 for each land you control.",
    "Each other Samurai creature you control gets +1/+1 for each point of bushido it has.",
])
def test_the_static_amounts_are_unread_before_their_stamp(text):
    assert batch5.read(text, OLD) is None
    abilities, spell, residue, missing = _parse(text, OLD)
    assert not abilities and (residue or missing)


# ------------------------------------------------------------------------------------------------- the pattern table
def test_every_new_pattern_is_in_the_audit_with_samples():
    ids = {p["id"] for p in PATTERNS}
    assert set(batch5.IDS) <= ids
    for p in PATTERNS:
        if p["id"] in batch5.IDS:
            assert p["samples"] and re.compile(p["regex"]) and p["since"] in (batch5.SINCE, batch5.SINCE_LISTS)


# ------------------------------------------------------------------------------------------------- the ten cards
BATCH_5_CARDS = ["Blackblade Reforged", "Takeno, Samurai General", "Swords to Plowshares", "The Reaver Cleaver",
                 "Scourge of Valkas", "Warstorm Surge", "Dragon Tempest", "Torbran, Thane of Red Fell",
                 "Dragonborn Champion", "Opal-Eye, Konda's Yojimbo"]


def _oracle_cards():
    import gzip
    out = {}
    path = ROOT / "data" / "oracle" / "oracle-cards-20261127.jsonl.gz"
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            c = json.loads(line)
            if c["name"] in BATCH_5_CARDS or c["name"] == "Celestial Armor":
                out[c["name"]] = c
    return out


CARDS = _oracle_cards()


def test_the_oracle_data_has_all_ten_cards():
    assert sorted(set(CARDS) - {"Celestial Armor"}) == sorted(BATCH_5_CARDS)


@pytest.mark.parametrize("name", BATCH_5_CARDS)
def test_each_batch_5_card_compiles_with_no_residue_and_the_oracle_supports_it(name):
    rec = judge_card(name, CARDS[name], ORACLE, SCHEMA, DSL, False, MANIFEST)
    assert rec["residue"] == [] and rec["compilerVerdict"] == "supported", rec


@pytest.mark.parametrize("name", BATCH_5_CARDS)
def test_each_batch_5_card_passes_the_engine_checker(name):
    require_checker_or_skip()
    rec = judge_card(name, CARDS[name], ORACLE, SCHEMA, DSL, True, MANIFEST)
    assert rec["checkerVerdict"] == "pass" and rec["fullySupported"], rec


@pytest.mark.parametrize("name", ["Blackblade Reforged", "Takeno, Samurai General", "Swords to Plowshares",
                                  "The Reaver Cleaver", "Scourge of Valkas", "Warstorm Surge", "Dragon Tempest"])
def test_the_batch_5_cards_are_unread_at_the_stamp_before_their_engine(name):
    old = OLD if name in ("Blackblade Reforged", "Takeno, Samurai General") else MID
    card, residue = compile_card(CARDS[name], old, MANIFEST)
    assert card is None and residue, name


def test_torbran_reads_a_red_source_from_the_replacement_source():
    card, residue = compile_card(CARDS["Torbran, Thane of Red Fell"], DSL, MANIFEST)
    assert residue == []
    assert card["abilities"][0]["replaces"]["source"] == {"of": "any", "controller": "you", "colors": ["R"]}


@pytest.mark.parametrize("text,type_line,cost", [
    ("Equipped creature gets +1/+1 for each land you control.\nEquip {2}", "Artifact — Equipment", "{2}"),
    ("Bushido 2\nEach other Samurai creature you control gets +1/+1 for each point of bushido it has.",
     "Legendary Creature — Human Samurai", "{3}{W}"),
    ("Exile target creature. Its controller gains life equal to its power.", "Instant", "{W}"),
    ("Whenever a creature you control with flying enters, it gains haste until end of turn.", "Enchantment", "{1}{R}"),
    ("Whenever a creature you control enters, it deals damage equal to its power to any target.", "Enchantment",
     "{5}{R}"),
])
def test_the_engine_checker_accepts_the_new_shapes(text, type_line, cost):
    require_checker_or_skip()
    extra = {"power": "3", "toughness": "3"} if "Creature" in type_line else {}
    rec = judge_card("Batch Probe", _scry(text, type_line, cost=cost, **extra), ORACLE, SCHEMA, DSL, True, MANIFEST)
    assert rec["fullySupported"], rec


# ------------------------------------------------------------------------------------------------- oracle deviation (O-31)
def test_declared_sequence_triggers_survive_the_effect_list_fallback():
    """Celestial Armor's attach + grantKeyword trigger is a declared sequence the real 0.3.46 checker passes; the relayed C#
    oracle's effect-list fallback would call it Unimplemented (declared deviation, see oracle_v06)."""
    card, residue = compile_card(CARDS["Celestial Armor"], DSL, MANIFEST)
    assert card is not None and residue == []
    rec = judge_card("Celestial Armor", CARDS["Celestial Armor"], ORACLE, SCHEMA, DSL, True, MANIFEST)
    assert rec["compilerVerdict"] == "supported" and rec["checkerVerdict"] == "pass", rec


# ------------------------------------------------------------------------------------------------- declared approximations (O-31)
@pytest.mark.parametrize("text", [
    "As long as you control a Jace planeswalker, this creature gets +1/+0 and can't be blocked.",
    "This land enters tapped unless you control a planeswalker.",
])
def test_a_condition_that_needs_a_planeswalker_is_left_unread_while_cardtypes_lacks_one(text):
    abilities, spell, residue, missing = _parse(text)
    assert not abilities and residue == [text] and "planeswalker_condition" in str(missing)


def test_a_planeswalker_condition_is_read_once_cardtypes_has_planeswalker(monkeypatch):
    m = copy.deepcopy(MANIFEST)
    m["cardTypes"] = list(m["cardTypes"]) + ["Planeswalker"]
    monkeypatch.setattr("mtg_compiler.events._manifest", lambda: m)
    abilities, spell, residue, missing = _parse("This land enters tapped unless you control a planeswalker.")
    assert abilities and not residue


def test_a_keyword_filter_on_a_watcher_is_read_on_attacks_and_enters_only():
    abilities, spell, residue, missing = _parse("Whenever a creature you control with defender blocks, you may gain 2 life.")
    assert not abilities
    abilities, spell, residue, missing = _parse("Whenever a creature you control with flying attacks, draw a card.")
    assert len(abilities) == 1 and abilities[0]["trigger"]["source"]["anyKeywords"] == ["flying"]


def test_self_or_another_legendary_card_that_is_legendary_keeps_the_one_selector():
    # the filter does not drop the card, so no self member is needed (Loran, Disciple of History)
    card, residue = compile_card(_scry("Whenever Loran or another legendary creature you control enters, create a 1/1 white Cat creature token.",
                                       "Legendary Creature — Human Artificer", name="Loran", power="3", toughness="3"), DSL, MANIFEST)
    assert residue == []
    assert card["abilities"][0]["trigger"]["source"] == {
        "of": "permanent", "controller": "you", "supertypes": ["Legendary"], "types": ["Creature"]}
