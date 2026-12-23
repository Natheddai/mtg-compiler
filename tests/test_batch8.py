"""Card batch 8 (ruling COMPILER-2026-12-23-c8a-repin-0.3.52; `mtg_compiler/batch8.py`): one test per shape and per named
refusal (C8)."""

import pytest

from mtg_compiler.patterns import parse_text

YOU = {"controller": "you", "of": "player"}


def _read(text, dsl="0.36"):
    abilities, spell, _modes, residue, missing = parse_text(text, dsl)
    return abilities, residue, missing


def _group(**kw):
    return {"of": "permanent", "mode": "each", "controller": "you", **kw}


@pytest.mark.parametrize("text, affected", [
    ("Other Goblins you control get +1/+1.", _group(subtypes=["Goblin"], other=True)),
    ("Elf creatures you control get +1/+1.", _group(types=["Creature"], subtypes=["Elf"])),
    ("Artifact creatures you control get +1/+1.", _group(types=["Artifact", "Creature"])),
])
def test_lord_groups(text, affected):
    abilities, residue, _ = _read(text)
    assert not residue
    assert abilities == [{"kind": "static", "static": "modifyPT", "power": 1, "toughness": 1, "affected": affected,
                          "duration": "indefinite"}]


def test_lord_with_keyword_is_two_statics():
    abilities, residue, _ = _read("Other Goblins you control get +1/+1 and have haste.")
    assert not residue
    assert [a["static"] for a in abilities] == ["modifyPT", "grantKeyword"]
    assert abilities[1]["keyword"] == "haste" and abilities[0]["affected"] == abilities[1]["affected"]


def test_lord_keyword_only():
    abilities, residue, _ = _read("Elf creatures you control have trample.")
    assert not residue and [a["static"] for a in abilities] == ["grantKeyword"]


def test_lord_counts_artifact_tokens():
    abilities, residue, _ = _read("Other Dwarves you control get +1/+0 for each artifact token you control.")
    assert not residue
    assert abilities[0]["power"] == {"kind": "count",
                                     "of": {"of": "permanent", "controller": "you", "token": True, "types": ["Artifact"]}}
    assert abilities[0]["toughness"] == 0


@pytest.mark.parametrize("phrase, name", [
    ("Other white creatures", "colour"),
    ("Legendary creatures", "legendary"),
    ("Creature tokens", "token"),
    ("Nontoken creatures", "token"),
    ("Tapped creatures", "tapped"),
    ("Attacking creatures", "attacking"),
    ("Goblins and Orcs", "two groups"),
])
def test_lord_refusals_are_named(phrase, name):
    abilities, residue, missing = _read(f"{phrase} you control get +1/+1.")
    assert abilities == [] and residue
    assert [m["construct"] for m in missing] == ["filtered_affected"]
    assert f"({name})" in missing[0]["proposedNodeShape"]["note"]


def test_lords_are_not_read_before_035():
    assert _read("Other Goblins you control get +1/+1.", "0.34")[0] == []


def test_attacks_it_gets_pumps_itself():
    abilities, residue, _ = _read("Whenever ~ attacks, it gets +2/+0 until end of turn.")
    assert not residue
    assert abilities[0]["effects"] == [{"node": "pump", "power": 2, "toughness": 0, "duration": "untilEndOfTurn",
                                        "target": {"self": True}}]


def test_two_enters_loot():
    abilities, residue, _ = _read("Whenever ~ or another Dwarf you control enters and whenever an Equipment you control "
                                  "enters, you may discard a card. If you do, draw a card.")
    assert not residue and len(abilities) == 1
    assert abilities[0]["trigger"]["source"]["anySubtypes"] == ["Dwarf", "Equipment"]
    assert abilities[0]["effects"] == [{"node": "discard", "target": YOU, "count": 1, "optional": True},
                                       {"node": "draw", "target": YOU, "count": 1, "ifYouDid": True}]


def test_draw_and_lose_life():
    abilities, residue, _ = _read("Whenever equipped creature attacks alone, you draw a card and you lose 1 life.")
    assert not residue
    assert [e["node"] for e in abilities[0]["effects"]] == ["draw", "loseLife"]
    assert abilities[0]["trigger"]["alone"] is True


def test_optional_search_on_attack():
    abilities, residue, _ = _read("Whenever equipped creature attacks, you may search your library for a basic land card, "
                                  "put it onto the battlefield tapped, then shuffle.")
    assert not residue
    effect = abilities[0]["effects"][0]
    assert effect["node"] == "search" and effect["optional"] and effect["destination"] == "battlefieldTapped"


def test_sacrificing_the_source_by_name_is_a_cost():
    abilities, residue, _ = _read("{4}, {T}, Sacrifice ~: Search your library for an artifact card, reveal it, put it into "
                                  "your hand, then shuffle. Activate only if you control three or more artifacts.")
    assert not residue
    assert abilities[0]["costs"][-1] == {"cost": "sacrifice", "selector": {"self": True}}
    assert abilities[0]["activateIf"]["atLeast"] == 3


def test_sacrificing_something_else_is_still_a_missing_cost():
    _, residue, missing = _read("{T}, Sacrifice ~, Sacrifice a land: Draw a card.")
    assert residue and missing


@pytest.mark.parametrize("text, nodes", [
    ("~ deals 3 damage to any target. Draw a card.", ["damage", "draw"]),
    ("Return target creature to its owner's hand. Draw a card.", ["moveZone", "draw"]),
    ("You gain 6 life. Draw a card.", ["gainLife", "draw"]),
])
def test_spell_then_draw_is_one_effect_list(text, nodes):
    _, spell, _, residue, _ = parse_text(text, "0.36")
    assert not residue and [e["node"] for e in spell["effects"]] == nodes


def test_spell_tail_stays_unread_when_the_manifest_has_no_shape():
    _, spell, _, residue, _ = parse_text("Counter target spell. Draw a card.", "0.36")
    assert residue == ["Draw a card."] and len(spell["effects"]) == 1
