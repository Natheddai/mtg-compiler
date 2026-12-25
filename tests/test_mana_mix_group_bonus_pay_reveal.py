"""C13 (ruling COMPILER-2026-12-24-c13): mana in any combination, group bonuses, attach-only and pay-{X} reveals, with
the refusals. P180-P187."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import deck_report  # noqa: E402
from mtg_compiler import events, group_bonus, mixed_mana, pay_reveal  # noqa: E402
from mtg_compiler.engine_checkcard import checker_available  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.patterns import parse_text  # noqa: E402
from mtg_compiler.search import Refused  # noqa: E402
from mtg_compiler.version import manifest_dsl  # noqa: E402
from text_check import judge, oracle_entries  # noqa: E402

DSL = manifest_dsl()
MAN = events._manifest()
REAL = oracle_entries()
CARDS = ["Klauth, Unrivaled Ancient", "Crucible of the Spirit Dragon", "Konda's Banner", "Depala, Pilot Exemplar",
         "Banner of Kinship"]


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


def _one(text: str) -> dict:
    abilities, spell, _modes, residue, _missing = parse_text(text, DSL)
    assert (residue, spell, len(abilities)) == ([], None, 1), residue
    return abilities[0]


def _unread(text: str) -> None:
    _abilities, _spell, _modes, residue, missing = parse_text(text, DSL)
    assert residue or missing


@pytest.mark.parametrize("word, n", [("a", 1), ("two", 2), ("three", 3)])
def test_storing_takes_the_counter_and_its_number_from_the_text(word, n):
    effect = _one(f"{{2}}, {{T}}: Put {word} charge counter{'s' if n > 1 else ''} on this land.")["effects"][0]
    assert (effect["kind"], effect["count"]) == ("charge", n)


def test_counters_with_rules_of_their_own_are_not_stored():
    _unread("{T}: Put a shield counter on this land.")


def test_removed_counters_pay_for_mana_restricted_to_the_named_type():
    ability = _one("{T}, Remove X charge counters from this land: Add X mana in any combination of colors. "
                   "Spend this mana only to cast Dwarf spells or activate abilities of Dwarfs.")
    assert ability["costs"][-1] == {"cost": "removeCounters", "kind": "charge", "count": {"kind": "x"}}
    assert ability["effects"][0]["spendOnly"]["activate"] == {"of": "permanent", "subtypes": ["Dwarf"]}
    free = _one("{T}, Remove X charge counters from this land: Add X mana in any combination of colors.")
    assert "spendOnly" not in free["effects"][0]


def test_a_restriction_naming_two_types_is_refused_by_name():
    got = mixed_mana.read("{T}, Remove X charge counters from this land: Add X mana in any combination of colors. "
                          "Spend this mana only to cast Dragon spells or activate abilities of Elves.", MAN, DSL)
    assert isinstance(got, Refused) and got.construct == "mana_mix"


@pytest.mark.parametrize("tail, extra", [
    ("", set()),
    (" Spend this mana only to cast spells.", {"spendOnly"}),
    (" Until end of turn, you don't lose this mana as steps and phases end.", {"keep"}),
    (" Spend this mana only to cast spells. Until end of turn, you don't lose this mana as steps and phases end.",
     {"spendOnly", "keep"}),
])
def test_attack_mana_says_only_the_limits_its_text_says(tail, extra):
    ability = _one("Whenever ~ attacks, add X mana in any combination of colors, where X is the total power of "
                   f"attacking creatures.{tail}")
    effect = ability["effects"][0]
    assert {"spendOnly", "keep"} & set(effect) == extra


def test_a_shape_the_manifest_lacks_is_refused_by_name():
    got = mixed_mana.shape("manaMixNone", MAN, DSL, {})
    assert isinstance(got, Refused) and got.construct == "ability_shape"


@pytest.mark.parametrize("text, group, p, t", [
    ("Creatures that share a color with equipped creature get +2/+3.", {"sharesWithHost": "color"}, 2, 3),
    ("Creatures that share a creature type with equipped creature get +1/+0.", {"sharesWithHost": "creatureType"}, 1, 0),
    ("Each Vehicle you control gets +2/+1 as long as it's a creature.",
     {"controller": "you", "subtypes": ["Vehicle"]}, 2, 1),
])
def test_group_bonus_takes_its_group_and_numbers_from_the_text(text, group, p, t):
    ability = _one(text)
    assert ability["affected"] == {"of": "permanent", "mode": "each", "types": ["Creature"], **group}
    assert (ability["power"], ability["toughness"]) == (p, t)


@pytest.mark.parametrize("text", [
    "Creatures that share a name with equipped creature get +1/+1.",
    "Each Nonsense you control gets +1/+1 as long as it's a creature.",
    "~ can be attached only to a creature with flying.",
    "~ enters with a shield counter on it for each creature you control of the chosen type.",
])
def test_group_wordings_outside_the_shapes_stay_unread(text):
    _unread(text)


def test_a_word_that_is_no_subtype_is_refused_by_name():
    got = group_bonus.read("Each Nonsense you control gets +1/+1 as long as it's a creature.", MAN, DSL)
    assert isinstance(got, Refused) and got.construct == "filtered_affected"


def test_attach_restriction_is_a_card_field_not_an_ability():
    card = written("Konda's Banner")
    assert card["attachOnlyTo"] == {"of": "permanent", "types": ["Creature"], "supertypes": ["Legendary"]}
    assert [a["kind"] for a in card["abilities"]] == ["static", "static", "keyword"]


def test_entry_counters_are_counted_and_named_as_printed():
    ability = _one("This artifact enters with a charge counter on it for each creature you control of the chosen type.")
    assert ability["instead"]["kind"] == "charge"
    assert ability["instead"]["amount"]["of"]["subtypes"] == [{"chosen": "creatureType"}]


def test_pay_reveal_takes_one_or_two_kinds():
    text = ("Whenever ~ becomes tapped, you may pay {{X}}. If you do, reveal the top X cards of your library, put all "
            "{} cards from among them into your hand, then put the rest on the bottom of your library in a random order.")
    for words, subtypes in (("Elf", ["Elf"]), ("Dwarf and Vehicle", ["Dwarf", "Vehicle"])):
        look = _one(text.format(words))["effects"][1]
        assert [f["subtypes"][0] for f in look["take"]["all"]] == subtypes
    got = pay_reveal.read(text.format("Elf and Elf"), MAN, DSL)
    assert isinstance(got, Refused) and got.construct == "look_top"


@pytest.mark.parametrize("reader", [mixed_mana, group_bonus, pay_reveal])
def test_nothing_is_read_before_the_stamp_that_has_it(reader):
    assert reader.read("Each Vehicle you control gets +1/+1 as long as it's a creature.", MAN, "0.44") is None
