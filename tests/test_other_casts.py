"""C12 (ruling COMPILER-2026-12-24-c12): overload, flashback, free casting and the five deck cards, with the refusals."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import deck_report  # noqa: E402
from mtg_compiler import events  # noqa: E402
from mtg_compiler.engine_checkcard import checker_available  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.patterns import parse_text  # noqa: E402
from mtg_compiler.version import manifest_dsl  # noqa: E402
from text_check import judge, oracle_entries  # noqa: E402

DSL = manifest_dsl()
MAN = events._manifest()
REAL = oracle_entries()
CARDS = ["Rishkar's Expertise", "Buster Sword", "Winds of Abandon", "Kentaro, the Smiling Cat", "Prismatic Strands"]


def written(name: str) -> dict:
    card, residue = deck_report.compile_card(REAL[name], DSL, MAN)
    assert residue == []
    return card


@pytest.mark.parametrize("name", CARDS)
def test_deck_card_compiles_passes_and_reads_back_as_its_text(name):
    schema = json.loads((ROOT / f"schema/card-dsl.v{DSL}.json").read_text(encoding="utf-8"))
    rec = deck_report.judge_card(name, REAL[name], ManifestOracle(MAN), schema, DSL, checker_available(), MAN)
    assert (rec["residue"], rec["compilerVerdict"]) == ([], "supported"), rec["compilerReason"]
    if checker_available():
        assert rec["fullySupported"], rec["checkerReport"]
    assert judge(written(name), REAL[name])[0] == "match"


def _cast(text: str) -> dict:
    abilities, spell, _modes, residue, _missing = parse_text(text, DSL)
    assert residue == [], residue
    effects = spell["effects"] if spell else abilities[0]["effects"]
    return effects[-1]


@pytest.mark.parametrize("words, value, compare, spell_filter", [
    ("a spell with mana value 3 or less from your hand", 3, "<=", None),
    ("a spell with mana value equal to 4 from your hand", 4, "=", None),
    ("a creature spell from your hand with mana value less than or equal to 7", 7, "<=", {"types": ["Creature"]}),
    ("an instant or sorcery spell from your hand", None, None, {"anyTypes": ["Instant", "Sorcery"]}),
    ("a Dwarf spell from your hand", None, None, {"subtypes": ["Dwarf"]}),
])
def test_free_cast_takes_every_number_and_word_from_the_text(words, value, compare, spell_filter):
    effect = _cast(f"You may cast {words} without paying its mana cost.")
    assert (effect.get("manaValue"), effect.get("compare")) == (value, compare)
    assert effect.get("filter") == (None if spell_filter is None else {"of": "spell", **spell_filter})


@pytest.mark.parametrize("text", [
    "You may cast a spell from your graveyard without paying its mana cost.",
    "You may cast up to two spells from your hand without paying their mana costs.",
    "Whenever you gain life, you may cast a spell from your hand with mana value less than or equal to that damage "
    "without paying its mana cost.",
])
def test_free_casts_the_manifest_does_not_take_stay_unread(text):
    _abilities, _spell, _modes, residue, _missing = parse_text(text, DSL)
    assert residue


DRAW = "Draw two cards."
OVERLOAD = "Destroy target artifact.\nOverload {5}{R}"


def test_overload_writes_the_printed_target_and_cost():
    _a, spell, _m, residue, _x = parse_text(OVERLOAD, DSL)
    assert residue == [] and spell["overload"] == "{5}{R}" and spell["effects"][0]["target"]["mode"] == "target"


def test_flashback_takes_mana_or_a_tapped_creature():
    _a, spell, _m, residue, _x = parse_text(DRAW + "\nFlashback {4}{U}", DSL)
    assert residue == [] and spell["flashback"] == {"mana": "{4}{U}"}
    _a, spell, _m, residue, _x = parse_text(DRAW + "\nFlashback—Tap an untapped green Elf you control.", DSL)
    assert residue == [] and spell["flashback"] == {"tap": {"of": "permanent", "controller": "you",
                                                            "subtypes": ["Elf"], "colors": ["G"]}}


@pytest.mark.parametrize("text, why", [
    (DRAW + "\nFlashback—Sacrifice a creature.", "other than mana or tapping"),
    (DRAW + "\nFlashback {1}{U/R}", "hybrid"),
    (DRAW + "\nOverload {X}{R}", "hybrid, Phyrexian or X"),
    (DRAW + "\nOverload {3}{U}", "no effect to change"),
    (OVERLOAD + "\nFlashback {2}{R}", "overload and flashback on one card"),
])
def test_refused_forms_are_refused_by_name(text, why):
    _a, _s, _m, residue, missing = parse_text(text, DSL)
    assert residue
    reasons = [m["proposedNodeShape"]["note"] for m in missing if m["construct"] == "cast_way"]
    assert any(why in r for r in reasons), reasons


def test_an_older_stamp_reads_none_of_it():
    for name in CARDS:
        card, residue = deck_report.compile_card(REAL[name], "0.43", MAN)
        assert card is None and residue, name


def _verdict(card: dict) -> bool:
    return ManifestOracle(MAN).check(card, DSL).supported


def test_checker_port_refuses_what_the_engine_refuses():
    """The `castFree` and `castWays` rules of the vendored ManifestOracle, each with the card that passes beside it."""
    rish = written("Rishkar's Expertise")
    assert _verdict(rish)
    for change in (lambda e: e.pop("optional"), lambda e: e.pop("compare"),
                   lambda e: e.update({"from": "graveyard"})):
        bad = copy.deepcopy(rish)
        change(bad["spell"]["effects"][1])
        assert not _verdict(bad)
    twice = copy.deepcopy(rish)
    twice["spell"]["effects"].append(copy.deepcopy(twice["spell"]["effects"][1]))
    assert not _verdict(twice)

    winds, strands = written("Winds of Abandon"), written("Prismatic Strands")
    assert _verdict(winds) and _verdict(strands)
    for card, change in (
        (winds, lambda c: c["spell"].update(flashback={"mana": "{1}"})),
        (winds, lambda c: c["spell"].update(overload="{W/U}")),
        (winds, lambda c: c.update(manaCost="{X}{W}")),
        (winds, lambda c: c.update(types=["Creature"])),
        (strands, lambda c: c.update(keywords=["convoke"])),
        (strands, lambda c: c["spell"]["flashback"]["tap"].update(controller="opponent")),
        (strands, lambda c: c["spell"].update(overload=c["spell"].pop("flashback") and "{2}{W}")),
    ):
        bad = copy.deepcopy(card)
        change(bad)
        assert not _verdict(bad), bad["spell"]


def test_the_new_spell_word_does_not_take_triggers_away():
    """Three corpus cards were lost at the re-pin: their trigger's selector now also has a spell-only word."""
    abilities, _s, _m, residue, _x = parse_text("Whenever ~ attacks, it deals 3 damage to target creature an opponent "
                                                "controls.", DSL)
    assert residue == [] and abilities[0]["effects"][0]["target"]["controller"] == "opponent"
