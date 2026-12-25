"""C14b (ruling COMPILER-2026-12-25-sixteen-cards): loyalty abilities, destroying what was chosen, the top card of your
library, hideaway and Classes, with the refusals. P200-P215."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import deck_report  # noqa: E402
import render_check  # noqa: E402
from mtg_compiler import chosen_destroy, class_levels, events, library_top, planeswalkers  # noqa: E402
from mtg_compiler.engine_checkcard import checker_available  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.patterns import parse_text  # noqa: E402
from mtg_compiler.search import Refused  # noqa: E402
from mtg_compiler.version import manifest_dsl  # noqa: E402
from text_check import judge, oracle_entries  # noqa: E402

DSL = manifest_dsl()
MAN = events._manifest()
REAL = oracle_entries()
CARDS = ["The Wandering Emperor", "The Eternal Wanderer", "Banishing Slash", "Druid of Purification", "Barbarian Class",
         "Underdark Rift", "Mystic Forge", "Mosswort Bridge"]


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


@pytest.mark.parametrize("name", ["Elven Chorus", "Sphinx of Jwar Isle"])
def test_cards_outside_the_decks_that_the_same_lines_finish_read_back_as_their_text(name):
    assert judge(written(name), REAL[name])[0] == "match"


def _one(text: str) -> dict:
    abilities, spell, _modes, residue, _missing = parse_text(text, DSL)
    assert (residue, spell, len(abilities)) == ([], None, 1), residue
    return abilities[0]


def _unread(text: str) -> None:
    abilities, spell, _modes, residue, _missing = parse_text(text, DSL)
    assert residue and not abilities and spell is None, (abilities, spell)


@pytest.mark.parametrize("sign,amount", [("+2", 2), ("0", 0), ("−3", -3)])
def test_a_loyalty_cost_is_the_printed_number(sign, amount):
    ability = _one(f"{sign}: Exile target tapped creature. You gain 5 life.")
    assert ability["costs"] == [{"cost": "loyalty", "amount": amount}]
    assert ability["effects"][1]["amount"] == 5


@pytest.mark.parametrize("text", [
    "+1: Put a +1/+1 counter on up to one target creature. It gains banding until end of turn.",
    "−2: Exile target creature. You gain 2 life.",
    "No more than two creatures can attack ~ each combat.",
    "Destroy up to one target artifact, enchantment, or creature. Then if you control an artifact and an enchantment, "
    "create a 2/2 white Samurai creature token with vigilance.",
    "When ~ enters, each player may choose an artifact or enchantment you don't control. Destroy each permanent chosen "
    "this way.",
    "You may play lands from the top of your library.",
    "{G}, {T}: You may play the exiled card without paying its mana cost if you control ten creatures.",
    "If you would roll a die, instead roll two and ignore the lowest roll.",
    "{5}, {T}, Exile this land: Roll a d10. Put target creature on the bottom of its owner's library.",
])
def test_wordings_outside_the_shapes_stay_unread(text):
    _unread(text)


@pytest.mark.parametrize("module,text", [
    (planeswalkers, "No more than one creature can attack ~ each combat."),
    (planeswalkers, "+1: Exile target tapped creature. You gain 2 life."),
    (library_top, "Hideaway 4"),
    (library_top, "You may look at the top card of your library any time."),
    (class_levels, "If you would roll one or more dice, instead roll that many dice plus one and ignore the lowest roll."),
])
def test_a_shape_the_manifest_lacks_is_refused_by_name(module, text):
    bare = {**MAN, "v06": {}}
    args = (text, bare, DSL) + ((lambda _s: {},) if module is planeswalkers else ())
    assert isinstance(module.read(*args), Refused)


@pytest.mark.parametrize("reader", [
    lambda dsl: planeswalkers.read("No more than one creature can attack ~ each combat.", MAN, dsl, lambda s: {}),
    lambda dsl: chosen_destroy.read("When ~ enters, starting with you, each player may choose an artifact you don't "
                                    "control. Destroy each permanent chosen this way.", MAN, dsl, lambda s: {}),
    lambda dsl: library_top.read("Hideaway 4", MAN, dsl),
    lambda dsl: class_levels.read("If you would roll one or more dice, instead roll that many dice plus one and ignore "
                                  "the lowest roll.", MAN, dsl),
])
def test_nothing_is_read_before_the_stamp_that_has_it(reader):
    assert reader("0.45") is None and reader("0.46") is not None


def test_cast_from_top_names_one_or_two_kinds():
    one = _one("You may cast creature spells from the top of your library.")["spells"]
    two = _one("You may cast artifact spells and colorless spells from the top of your library.")["spells"]
    assert one == {"of": "spell", "types": ["Creature"]}
    assert two == {"of": "spell", "anyOf": [{"types": ["Artifact"]}, {"colorless": True}]}


def test_classes_keep_their_bars_in_order():
    text = "{1}{R}: Level 2\nCreatures you control have haste.\n{2}{R}: Level 3\nCreatures you control have trample."
    abilities = class_levels.read_text(text, MAN, DSL, parse_text)[0]
    assert [(a["level"], a["cost"], a["abilities"][0]["keyword"]) for a in abilities] \
        == [(2, "{1}{R}", "haste"), (3, "{2}{R}", "trample")]


@pytest.mark.parametrize("text", [
    "{1}{R}: Level 3\nCreatures you control have haste.",
    "{1}{R}: Level 2\n{2}{R}: Level 3\nCreatures you control have haste.",
    "{1}{R}: Level 2\nDo something nobody reads.",
    "{1}{R}: Level 2\n{T}: Draw a card.",
])
def test_a_class_not_read_whole_is_left_out_whole(text):
    abilities, _spell, _modes, residue, missing = class_levels.read_text(text, MAN, DSL, parse_text)
    assert abilities == [] and residue and missing


def _text_check(card: dict, name: str) -> list:
    problems, unread = render_check.check({"name": name, "decks": [], "dsl": card, "scry": REAL[name]})
    return problems + unread


def _changes(node, path=()):
    """Every one-value change of a card's abilities and spell: a number moved, a word dropped."""
    if isinstance(node, dict):
        for key, value in node.items():
            yield from _changes(value, path + (key,))
    elif isinstance(node, list):
        for i, value in enumerate(node):
            yield from _changes(value, path + (i,))
    elif isinstance(node, int) and not isinstance(node, bool):
        yield path, node + 1


@pytest.mark.parametrize("name", CARDS)
def test_the_text_check_refuses_every_changed_number_and_every_dropped_ability(name):
    card = written(name)
    assert _text_check(card, name) == []
    for i in range(len(card.get("abilities", []))):
        dropped = copy.deepcopy(card)
        del dropped["abilities"][i]
        assert _text_check(dropped, name), f"ability {i} dropped"
    for part in ("abilities", "spell"):
        for path, value in _changes(card.get(part), (part,)):
            changed = copy.deepcopy(card)
            node = changed
            for step in path[:-1]:
                node = node[step]
            node[path[-1]] = value
            assert _text_check(changed, name), f"{path} -> {value}"
