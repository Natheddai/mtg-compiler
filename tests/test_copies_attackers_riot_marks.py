"""C14a (ruling COMPILER-2026-12-25-sixteen-cards): token copies and no legend rule, attacks and equipped attackers,
a token Equipment put on at once, historic spells and goad, changeling, riot, a marked creature, with the refusals.
P188-P199."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import deck_report  # noqa: E402
from mtg_compiler import attack_goad, creature_grants, events, token_copy  # noqa: E402
from mtg_compiler.engine_checkcard import checker_available  # noqa: E402
from mtg_compiler.normalize import substitute_tilde  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.patterns import parse_text  # noqa: E402
from mtg_compiler.search import Refused  # noqa: E402
from mtg_compiler.version import manifest_dsl  # noqa: E402
from text_check import judge, oracle_entries  # noqa: E402

DSL = manifest_dsl()
MAN = events._manifest()
REAL = oracle_entries()
CARDS = ["Helm of the Host", "Cadric, Soul Kindler", "Dáin Ironfoot", "Dwarven Vigilantes", "Glóin, Dwarf Emissary",
         "Taurean Mauler", "Rhythm of the Wild", "Sensei Golden-Tail"]
TAXES = [("Norn's Annex", "youOrPlaneswalkers"), ("Sphere of Safety", "youOrPlaneswalkers"),
         ("Baird, Steward of Argive", "youOrPlaneswalkers"), ("Archon of Absolution", "youOrPlaneswalkers"),
         ("Ghostly Prison", "you")]


def written(name: str) -> dict:
    card, residue = deck_report.compile_card(REAL[name], DSL, MAN)
    assert residue == []
    return card


def judged(name: str) -> dict:
    schema = json.loads((ROOT / f"schema/card-dsl.v{DSL}.json").read_text(encoding="utf-8"))
    return deck_report.judge_card(name, REAL[name], ManifestOracle(MAN), schema, DSL, checker_available(), MAN)


@pytest.mark.parametrize("name", CARDS + [n for n, _ in TAXES])
def test_deck_card_compiles_passes_and_reads_back_as_its_text(name):
    rec = judged(name)
    assert (rec["residue"], rec["compilerVerdict"]) == ([], "supported"), rec["compilerReason"]
    if checker_available():
        assert rec["fullySupported"], rec["checkerReport"]
    assert judge(written(name), REAL[name])[0] == "match"


@pytest.mark.parametrize("name, defender", TAXES)
def test_an_attack_tax_protects_what_its_text_names_and_the_text_check_sees_the_difference(name, defender):
    card = written(name)
    tax = next(a for a in card["abilities"] if a.get("static") == "attackCost")
    assert tax["defender"] == defender
    changed = copy.deepcopy(card)
    other = {"you": "youOrPlaneswalkers", "youOrPlaneswalkers": "you"}[defender]
    next(a for a in changed["abilities"] if a.get("static") == "attackCost")["defender"] = other
    assert judge(changed, REAL[name])[0] == "flag"


def _walk(node):
    if isinstance(node, dict):
        yield node
        for v in node.values():
            yield from _walk(v)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v)


def _drop(key):
    def change(card):
        for node in _walk(card):
            node.pop(key, None)
    return change


def _set(where: str, key: str, value):
    def change(card):
        next(n for n in _walk(card) if where in n.values() and key in n)[key] = value
    return change


@pytest.mark.parametrize("name, change", [
    ("Helm of the Host", _drop("except")), ("Helm of the Host", _drop("gains")),
    ("Cadric, Soul Kindler", _drop("atNextEndStep")), ("Cadric, Soul Kindler", _drop("token")),
    ("Dwarven Vigilantes", _drop("ifYouDid")), ("Glóin, Dwarf Emissary", _drop("limit")),
    ("Glóin, Dwarf Emissary", _drop("historic")), ("Taurean Mauler", _drop("keywords")),
    ("Rhythm of the Wild", _set("permanent", "controller", "opponent")),
    ("Sensei Golden-Tail", _drop("timing")), ("Sensei Golden-Tail", _set("grantAbility", "node", "pump")),
    ("Dáin Ironfoot", _drop("attachedBy")),
])
def test_the_text_check_flags_a_changed_card(name, change):
    card = written(name)
    change(card)
    assert judge(card, REAL[name])[0] != "match"


def _one(text: str) -> dict:
    abilities, spell, _modes, residue, _missing = parse_text(text, DSL)
    assert (residue, spell, len(abilities)) == ([], None, 1), residue
    return abilities[0]


def _unread(text: str) -> None:
    _abilities, _spell, _modes, residue, missing = parse_text(text, DSL)
    assert residue or missing


@pytest.mark.parametrize("text", [
    "The \"legend rule\" doesn't apply to permanents you control.",
    "At the beginning of combat on your turn, create a token that's a copy of target creature. That token gains haste.",
    "Whenever another legendary permanent you control enters, you may pay {1}. If you do, create a token that's a "
    "copy of it. That token gains haste. Sacrifice it at the beginning of the next end step.",
    "Whenever ~ attacks and isn't blocked, you may have it deal 2 damage to target creature. If you do, ~ assigns no "
    "combat damage this turn.",
    "Whenever ~ attacks, each attacking creature gains double strike until end of turn.",
    "Whenever you cast a historic spell, create a Treasure token.",
    "{T}, Sacrifice a Treasure: Goad target creature an opponent controls.",
    "Creature spells can't be countered.",
    "Creatures you control have riot.",
    "Whenever an opponent casts a spell, put a +1/+1 counter on target creature.",
])
def test_a_nearby_text_is_not_read_as_one_of_these(text):
    _unread(text)


def test_an_attacker_gets_only_a_keyword_the_manifest_has():
    got = attack_goad.read("Whenever ~ attacks, each equipped attacking creature gains banding until end of turn.",
                           MAN, DSL)
    assert isinstance(got, Refused) and got.construct == "keyword_grant"


def test_the_sacrificed_thing_and_the_new_creature_type_must_be_subtypes():
    goad = attack_goad.read("{T}, Sacrifice a Gizmo: Goad target creature.", MAN, DSL)
    mark = creature_grants.read("{T}: Put a training counter on target creature. That creature gains bushido 1 and "
                                "becomes a Gizmo in addition to its other creature types.", MAN, DSL)
    assert (goad.construct, mark.construct) == ("sacrifice_cost", "mark_grant")


@pytest.mark.parametrize("module, text", [
    (token_copy, "The \"legend rule\" doesn't apply to tokens you control."),
    (attack_goad, "Whenever you cast a historic spell, create a Treasure token. This ability triggers only once each "
                  "turn."),
    (creature_grants, "Nontoken creatures you control have riot."),
])
def test_nothing_is_read_below_the_stamp_that_has_it(module, text):
    assert module.read(text, MAN, DSL)
    assert module.read(text, MAN, "0.44") is None


def test_a_two_word_legend_is_itself_by_its_first_name_only_before_what_it_does():
    text = "Whenever Dáin attacks, Dáin Ironfoot gets +1/+0.\nCreate a token named Dáin."
    assert substitute_tilde(text, "Dáin Ironfoot", True) == (
        "Whenever ~ attacks, ~ gets +1/+0.\nCreate a token named Dáin.")
    assert substitute_tilde("Whenever Dáin attacks, draw a card.", "Dáin Ironfoot", False) == (
        "Whenever Dáin attacks, draw a card.")
