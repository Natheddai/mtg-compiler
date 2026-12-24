"""C10 (ruling COMPILER-2026-12-24-c10): the ten deck cards, their shapes, and the named refusals."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import deck_report  # noqa: E402
from mtg_compiler import batch14, events  # noqa: E402
from mtg_compiler.engine_checkcard import checker_available  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.search import Refused  # noqa: E402
from mtg_compiler.version import manifest_dsl  # noqa: E402
from text_check import judge, oracle_entries  # noqa: E402

DSL = manifest_dsl()
MAN = events._manifest()
REAL = oracle_entries()
CARDS = ["Arena of Glory", "Balin, Loremaster", "Duergar Mine-Captain", "Sphere of Safety", "Three Tree City",
         "Esper Sentinel", "Component Pouch", "Savage Ventmaw", "Sword of Hours", "Vexing Puzzlebox"]


@pytest.fixture(scope="module")
def judged():
    schema = json.loads((ROOT / f"schema/card-dsl.v{DSL}.json").read_text(encoding="utf-8"))
    oracle = ManifestOracle(MAN)
    return {n: deck_report.judge_card(n, REAL[n], oracle, schema, DSL, checker_available(), MAN) for n in CARDS}


def written(name: str) -> dict:
    card, residue = deck_report.compile_card(REAL[name], DSL, MAN)
    assert residue == []
    return card


@pytest.mark.parametrize("name", CARDS)
def test_deck_card_compiles_passes_and_reads_back_as_its_text(judged, name):
    rec = judged[name]
    assert (rec["residue"], rec["compilerVerdict"]) == ([], "supported"), rec["compilerReason"]
    if checker_available():
        assert rec["fullySupported"], rec["checkerReport"]
    assert judge(written(name), REAL[name])[0] == "match"


def test_the_shapes():
    assert written("Arena of Glory")["abilities"][2]["costs"][2] == {"cost": "exert"}
    assert written("Duergar Mine-Captain")["abilities"][0]["costs"][1] == {"cost": "untap"}
    assert written("Sphere of Safety")["abilities"][0]["per"] == {
        "of": "permanent", "controller": "you", "types": ["Enchantment"]}
    sentinel = written("Esper Sentinel")["abilities"][0]
    assert sentinel["trigger"]["nth"] == 1
    assert sentinel["effects"][0]["unless"]["pays"]["generic"] == {"kind": "statOf", "of": "source", "stat": "power"}
    assert written("Savage Ventmaw")["abilities"][0]["effects"][0]["keep"] == "untilEndOfTurn"
    assert [e["node"] for e in written("Vexing Puzzlebox")["abilities"][1]["effects"]] == ["addMana", "rollDice"]
    assert written("Vexing Puzzlebox")["abilities"][2]["costs"][1] == {
        "cost": "removeCounters", "kind": "charge", "count": 100}
    assert [r["min"] for r in written("Component Pouch")["abilities"][1]["effects"][0]["results"]] == [1, 10]


SHAPES = [s["name"] for s in MAN["v06"]["abilityShapes"]["shapes"]]
# countersThatManyOnIt and drawThatMany: no wording reads them yet.
UNUSED = {"countersThatManyOnIt", "drawThatMany"}


def test_every_listed_shape_is_read_or_named_unused():
    nodes = {json.dumps([e["node"] for e in a.get("effects", [])]) for n in CARDS
             for a in written(n).get("abilities", [])}
    for row in MAN["v06"]["abilityShapes"]["shapes"]:
        if row["name"] not in UNUSED and row["since"] == "0.42":   # 0.43's: test_choices_x_auras_exile.py
            assert json.dumps([e["node"] for e in row["effects"]]) in nodes, row["name"]


@pytest.mark.parametrize("name", SHAPES)
def test_a_shape_the_manifest_does_not_list_is_refused_by_name(name):
    man = copy.deepcopy(MAN)
    row = next(s for s in man["v06"]["abilityShapes"]["shapes"] if s["name"] == name)
    man["v06"]["abilityShapes"]["shapes"].remove(row)
    got = batch14.shape(man, DSL, name, row["kind"])
    assert isinstance(got, Refused) and got.construct == name


def _without(path: str) -> dict:
    man = copy.deepcopy(MAN)
    node = man["v06"]
    *head, last = path.split(".")
    for key in head:
        node = node[key]
    del node[last]
    return man


@pytest.mark.parametrize("sentence, path, construct", [
    ("Whenever an opponent casts their first noncreature spell each turn, draw a card unless that player pays {X}, "
     "where X is this creature's power.", "abilityKinds.triggered.fields.trigger.fields.nth", "nth_spell"),
    ("Creatures can't attack you unless their controller pays {X} for each of those creatures, where X is the number "
     "of enchantments you control.", "abilityKinds.static.fields.per", "attack_cost"),
    ("{1}{R/W}, {Q}: Attacking creatures get +1/+0 until end of turn.", "costs.kinds.untap", "activation_cost"),
    ("{R}, {T}, Exert this land: Add {R}{R}. If any of that mana is spent on a creature spell, it gains haste until "
     "end of turn.", "costs.kinds.exert", "activation_cost"),
])
def test_refusals_by_name(sentence, path, construct):
    pid, frag = batch14.read(sentence, _without(path), DSL, lambda t: (None, {}))
    assert pid is None and frag["missing_only"]["construct"] == construct


def test_nothing_is_read_before_its_dsl():
    assert batch14.read("{1}, {Q}: Attacking creatures get +1/+0 until end of turn.", MAN, "0.41",
                        lambda t: (None, {})) is None
