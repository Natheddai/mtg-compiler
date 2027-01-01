"""C9a (ruling COMPILER-2026-12-23-c9a): the thirteen deck cards, their official rulings, the named refusals, and the
cards that counted as working but were wrong."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import deck_report  # noqa: E402
from mtg_compiler import batch5, events  # noqa: E402
from mtg_compiler.engine_checkcard import checker_available  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.version import manifest_dsl  # noqa: E402
from text_check import oracle_entries  # noqa: E402

DSL = manifest_dsl()
MAN = events._manifest()
REAL = oracle_entries()
CARDS = ["Kíli the Resourceful", "Bruenor Battlehammer", "Excalibur, Sword of Eden", "Forge Anew", "Flawless Maneuver",
         "Puresteel Paladin", "Cyan, Vengeful Samurai", "Ori, Plate Stacker", "Hammers of Moradin",
         "Auron, Venerated Guardian", "Michiko Konda, Truth Seeker", "Oathkeeper, Takeno's Daisho", "Karn's Bastion"]


@pytest.fixture(scope="module")
def judged():
    schema = json.loads((ROOT / f"schema/card-dsl.v{DSL}.json").read_text(encoding="utf-8"))
    oracle = ManifestOracle(MAN)
    return {n: deck_report.judge_card(n, REAL[n], oracle, schema, DSL, checker_available(), MAN) for n in CARDS}


@pytest.mark.parametrize("name", CARDS)
def test_deck_card_compiles_and_passes(judged, name):
    rec = judged[name]
    assert (rec["residue"], rec["compilerVerdict"]) == ([], "supported"), rec["compilerReason"]
    if checker_available():
        assert rec["fullySupported"], rec["checkerReport"]


def written(name: str) -> dict:
    card, residue = deck_report.compile_card(REAL[name], DSL, MAN)
    assert residue == []
    return card


def test_the_shapes():
    free = {"kind": "static", "static": "freeFirstEquip", "players": "you", "duration": "asLongAs",
            "while": {"condition": "enduringStory"}}
    kili = written("Kíli the Resourceful")["abilities"]
    assert kili[0] == free and kili[1]["limit"] == "oncePerTurn"
    assert written("Bruenor Battlehammer")["abilities"][0]["power"] == {
        "kind": "attachedTo", "of": {"anySubtypes": ["Equipment"]}, "to": "affected", "times": 2}
    paladin = written("Puresteel Paladin")["abilities"][1]
    # equip is always the keyword, never a written-out activated ability
    assert paladin["ability"] == {"kind": "keyword", "keyword": "equip", "costs": [{"cost": "mana", "amount": "{0}"}]}
    assert written("Hammers of Moradin")["abilities"][0] == {"kind": "keyword", "keyword": "myriad"}
    assert written("Karn's Bastion")["abilities"][1]["effects"] == [{"node": "proliferate"}]


# -- official rulings that decide how a card is written ----------------------------------------------------------------
def test_forge_anew_writes_equip_abilities_not_reconfigure():
    """Ruling 2023-06-16: reconfigure isn't an equip ability; variants of equip are."""
    statics = [a["static"] for a in written("Forge Anew")["abilities"][1:]]
    assert statics == ["equipAtInstantSpeed", "freeFirstEquip"]


def test_flawless_maneuver_counts_any_commander():
    """Ruling 2020-04-17: you may control any player's commander."""
    assert written("Flawless Maneuver")["alternativeCost"] == {"mana": "{0}", "if": {"condition": "controlsCommander"}}


def test_cyan_triggers_once_for_several_cards():
    """Ruling 2025-06-06: several creature cards leaving at once trigger it once."""
    assert written("Cyan, Vengeful Samurai")["abilities"][0]["trigger"]["oneOrMore"] is True


def test_excalibur_reads_historic_and_keeps_its_mana_value():
    """Ruling 2024-07-05: historic is artifacts, legendaries and Sagas; the reduction leaves the mana value at 12."""
    card = written("Excalibur, Sword of Eden")
    assert card["manaCost"] == "{12}"
    assert card["costModifier"]["amount"]["totalManaValue"]["historic"] is True


def test_auron_target_belongs_to_the_second_ability():
    """Ruling 2025-06-06: the attack trigger has no target; the reflexive ability does."""
    effects = written("Auron, Venerated Guardian")["abilities"][0]["effects"]
    assert effects[0]["target"] == {"self": True}
    assert effects[1]["node"] == "reflexive" and effects[1]["ability"]["effects"][0]["target"]["mode"] == "target"


def test_oathkeeper_looks_at_the_card():
    """Ruling 2004-12-01: it is the card's type that counts, not the creature's on the battlefield."""
    trigger = written("Oathkeeper, Takeno's Daisho")["abilities"][1]
    assert trigger["trigger"]["source"] == {"of": "permanent", "relation": "host"}
    assert trigger["effects"][0]["target"] == {"of": "card", "ref": "triggerObject", "subtypes": ["Samurai"]}


def test_ori_counts_what_was_destroyed():
    """Ruling 2026-06-29: a destroyed permanent counts wherever it went."""
    assert written("Ori, Plate Stacker")["abilities"][0]["effects"][1]["amount"] == {"kind": "destroyedThisWay"}


def test_michiko_triggers_on_any_amount():
    """Ruling 2005-06-01: one trigger per source, whatever the amount."""
    trigger = written("Michiko Konda, Truth Seeker")["abilities"][0]["trigger"]
    assert trigger["amountAtLeast"] == 1 and trigger["recipient"] == {"of": "player", "controller": "you"}


# -- named refusals -----------------------------------------------------------------------------------------------------
def probe(text: str, type_line: str = "Creature — Human", **extra) -> tuple[dict | None, list[str]]:
    card = {"name": "Made-up Probe", "type_line": type_line, "mana_cost": "{3}", "layout": "normal", "oracle_text": text,
            "power": "2", "toughness": "2", **extra}
    return deck_report.compile_card(card, DSL, MAN)


@pytest.mark.parametrize("text, type_line", [
    ("If you control a Plains, you may cast this spell without paying its mana cost.\nDraw a card.", "Instant"),
    ("You may pay 3 life rather than pay this spell's mana cost.\nDraw a card.", "Instant"),
    ("Whenever this creature attacks, draw a card. This ability triggers only once each turn.", "Creature — Human"),
    ("Whenever another creature you control enters, you may draw a card. Do this only once each turn.",
     "Creature — Human"),
    ("This spell costs {X} less to cast, where X is the total mana value of nonhistoric permanents you control.\n"
     "Flying", "Creature — Human"),
    ("Destroy all creatures. You gain 1 life for each creature destroyed this way.", "Sorcery"),
    ("When this creature enters, destroy all artifacts. You draw a card for each permanent destroyed this way.",
     "Creature — Human"),
    ("Whenever this creature attacks, for each opponent, exile up to one target creature that player controls.",
     "Creature — Human"),
    ("Whenever this creature attacks, for each opponent, tap up to one target land that player controls.",
     "Creature — Human"),
])
def test_refused(text, type_line):
    card, residue = probe(text, type_line)
    assert card is None and residue


@pytest.mark.parametrize("text, type_line", [
    ("Proliferate.", "Sorcery"), ("When this creature enters, proliferate.", "Creature — Human")])
def test_proliferate_in_a_spell_and_a_trigger_waits_for_the_manifests_groups_entry(text, type_line):
    card, residue = probe(text, type_line)
    assert residue == [] and ManifestOracle(MAN).check(card, DSL).supported
    older = copy.deepcopy(MAN)
    del older["v06"]["describedGroups"]
    assert not ManifestOracle(older).check(card, DSL).supported


# -- cards that counted as working and were wrong ------------------------------------------------------------------------
def test_a_dropped_ability_always_leaves_residue():
    card, residue = deck_report.compile_card(REAL["Vivien's Jaguar"], DSL, MAN)
    assert card is None and any("Return this card from your graveyard" in r for r in residue)
    walker = {"kind": "activated", "activationRestriction": "sorcery", "effects": [], "costs": [],
              "condition": {"condition": "controls", "selector": {"of": "permanent", "types": ["Planeswalker"],
                                                                 "subtypes": ["Vivien"]}}}
    residue: list[str] = []
    batch5.drop_unsatisfiable_planeswalker_conditions([copy.deepcopy(walker)], ["Draw a card."], residue, [], {"cardTypes": []})
    assert residue


@pytest.mark.parametrize("name", ["Elvish Regrower", "Golgari Findbroker", "Dundoolin Weaver"])
def test_a_permanent_card_is_not_an_instant_or_sorcery(name):
    target = written(name)["abilities"][-1]["effects"][0]["target"]
    assert [t["types"] for t in target["anyOf"]] == [["Artifact"], ["Creature"], ["Enchantment"], ["Land"], ["Planeswalker"]]


@pytest.mark.parametrize("name", ["Agony Warp", "Martial Glory", "Seeds of Strength", "Bounty of Might", "Mycoid Shepherd"])
def test_wrong_cards_are_refused(name):
    card, residue = deck_report.compile_card(REAL[name], DSL, MAN)
    assert card is None and residue


@pytest.mark.parametrize("name", ["Archghoul of Thraben", "Headless Rider"])
def test_a_type_only_this_or_another_stays(name):
    written(name)


def test_chosen_type_without_a_choice_never_counts_on_two_faces():
    """Ruling section 5 point 3: the compiler's guard reads one-faced cards; on a two-faced card the 0.3.58 checker
    refuses it itself (the engine's card constraint), so the whole pipeline never counts it."""
    look = ("At the beginning of your upkeep, look at the top card of your library. If it's a card of the chosen type, "
            "you may reveal it and put it into your hand.")
    front = {"name": "Made-up Front", "type_line": "Artifact", "mana_cost": "{3}", "oracle_text": look}
    back = {"name": "Made-up Back", "type_line": "Land", "mana_cost": "", "oracle_text": "{T}: Add {C}."}
    card = {"name": "Made-up Front // Made-up Back", "layout": "transform", "card_faces": [front, back]}
    schema = json.loads((ROOT / f"schema/card-dsl.v{DSL}.json").read_text(encoding="utf-8"))
    rec = deck_report.judge_card(card["name"], card, ManifestOracle(MAN), schema, DSL, checker_available(), MAN)
    assert (rec["compilerVerdict"], rec["compilerReason"], rec["fullySupported"]) == ("unsupported", "Constraint", False)
