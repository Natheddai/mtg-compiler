"""C17 (ruling COMPILER-2026-12-26-chaos-dragon): creatures that attack each combat, Chaos Dragon's roll, and the
planeswalker among the permanent cards."""

from __future__ import annotations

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
from mtg_compiler.version import manifest_dsl  # noqa: E402
from text_check import oracle_entries  # noqa: E402

DSL = manifest_dsl()
MAN = events._manifest()
REAL = oracle_entries()
RETURNERS = ["Elvish Regrower", "Golgari Findbroker", "Dundoolin Weaver"]
MUST = "This creature attacks each combat if able."
ROLL = ("At the beginning of combat on your turn, each player rolls a d20. If one or more opponents had the highest "
        "result, this creature can't attack those players or planeswalkers they control this combat.")


@pytest.fixture(scope="module")
def judged():
    schema = json.loads((ROOT / f"schema/card-dsl.v{DSL}.json").read_text(encoding="utf-8"))
    oracle = ManifestOracle(MAN)
    return {n: deck_report.judge_card(n, REAL[n], oracle, schema, DSL, checker_available(), MAN)
            for n in ["Chaos Dragon", *RETURNERS]}


@pytest.mark.parametrize("name", ["Chaos Dragon", *RETURNERS])
def test_deck_card_compiles_and_passes(judged, name):
    rec = judged[name]
    assert (rec["residue"], rec["compilerVerdict"]) == ([], "supported"), rec["compilerReason"]
    if checker_available():
        assert rec["fullySupported"], rec["checkerReport"]


def compiled(text: str, dsl: str = DSL):
    return deck_report.compile_card({"name": "Probe", "type_line": "Creature — Dragon", "mana_cost": "{R}",
                                     "power": "4", "toughness": "4", "oracle_text": text,
                                     "color_identity": ["R"]}, dsl, MAN)


def test_the_two_shapes():
    card, residue = compiled(f"{MUST}\n{ROLL}")
    assert residue == []
    assert card["abilities"] == [
        {"kind": "static", "static": "attacksIfAble", "affected": {"self": True}, "duration": "whileSourceRemains"},
        {"kind": "triggered",
         "trigger": {"on": "beginningOfCombat", "source": {"controller": "you", "of": "any"}},
         "effects": [{"node": "rollDice", "sides": 20, "target": {"mode": "each", "of": "player"}},
                     {"node": "cantAttack", "players": "highestRollingOpponents", "target": {"self": True},
                      "duration": "thisCombat"}]}]


def test_the_die_is_the_one_written():
    card, residue = compiled(ROLL.replace("d20", "d6"))
    assert residue == [] and card["abilities"][0]["effects"][0]["sides"] == 6
    assert compiled(ROLL.replace("d20", "d1"))[1] != []


@pytest.mark.parametrize("text", [
    "Creatures you control attack each combat if able.",
    "Other creatures attack each combat if able.",
    "Enchanted creature attacks each combat if able.",
    "Target creature attacks each combat if able.",
    "This creature attacks each turn if able.",
    "This creature attacks each combat if able unless you pay {1}.",
    "This creature attacks each combat if able as long as you control a Mountain.",
    "As long as you control a Mountain, this creature attacks each combat if able.",
    ROLL.replace("on your turn", "on each turn"),
    ROLL.replace("this combat.", "this turn."),
    ROLL.replace(" or planeswalkers they control", ""),
])
def test_refused_wordings_stay_unread(text):
    card, residue = compiled(text)
    assert residue != [] and card is None, card


def test_an_older_manifest_stamp_reads_neither():
    assert compiled(MUST, "0.48")[1] != [] and compiled(ROLL, "0.48")[1] != []


@pytest.mark.parametrize("name", RETURNERS)
def test_a_permanent_card_is_any_permanent_type(name):
    card, residue = deck_report.compile_card(REAL[name], DSL, MAN)
    assert residue == []
    kinds = [a["types"] for a in card["abilities"][0]["effects"][0]["target"]["anyOf"]]
    assert kinds == [["Artifact"], ["Creature"], ["Enchantment"], ["Land"], ["Planeswalker"]]
