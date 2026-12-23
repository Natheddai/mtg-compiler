"""Card batch 11 (ruling COMPILER-2026-12-23-c8d): the nine deck cards, their shapes, and the refusals by name."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import deck_report  # noqa: E402
from mtg_compiler import batch2, batch11, events  # noqa: E402
from mtg_compiler.engine_checkcard import checker_available  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.search import Refused  # noqa: E402
from mtg_compiler.version import manifest_dsl  # noqa: E402

DSL = manifest_dsl()
MAN = events._manifest()
CARDS = ["Explore", "Sigarda's Aid", "Iron Hills Blacksmith",
         "Thorin Oakenshield", "Fíli the Pathfinder", "Dáin, Lord of the Iron Hills", "Koll, the Forgemaster",
         "Bifur, Melodic Rider", "Magda, Brazen Outlaw"]


@pytest.fixture(scope="module")
def judged():
    schema = json.loads((ROOT / f"schema/card-dsl.v{DSL}.json").read_text(encoding="utf-8"))
    by_name = deck_report._oracle_by_name(sorted((ROOT / "data" / "oracle").glob("*.json")))
    oracle = ManifestOracle(MAN)
    return {n: deck_report.judge_card(n, by_name.get(n), oracle, schema, DSL, checker_available(), MAN) for n in CARDS}


@pytest.mark.parametrize("name", CARDS)
def test_deck_card_compiles_and_passes(judged, name):
    rec = judged[name]
    assert (rec["residue"], rec["compilerVerdict"]) == ([], "supported"), rec["compilerReason"]
    if checker_available():
        assert rec["fullySupported"], rec["checkerReport"]


def test_additional_land_refused_without_the_manifest_key():
    man = copy.deepcopy(MAN)
    del man["v06"]["abilityKinds"]["spell"]["effectsSince"]["additionalLand"]
    assert isinstance(batch11.additional_land(man, DSL), Refused)
    assert batch11.read("You may play an additional land this turn.", MAN, "0.37") is None


@pytest.mark.parametrize("sentence, construct", [
    ("Any player may cast Aura spells as though they had flash.", "flash_permission_player"),
    ("As long as you control a Dwarf, you may cast Aura spells as though they had flash.", "flash_permission_condition"),
])
def test_flash_permission_refused_by_name(sentence, construct):
    assert batch11.read(sentence, MAN, DSL)[1]["missing_only"]["construct"] == construct


def test_storied_group_shapes():
    _, frag = batch11.read("As long as you have an enduring story, artifacts and creatures you control have ward {1}.",
                           MAN, DSL)
    ab, = frag["abilities"]
    assert (ab["keyword"], ab["cost"], ab["affected"]["anyTypes"], ab["duration"], ab["while"]) == \
        ("ward", "{1}", ["Artifact", "Creature"], "asLongAs", {"condition": "enduringStory"})
    assert batch11.read("Creature tokens you control that are enchanted or equipped get +1/+1.", MAN, "0.37") is None


def test_enduring_story_gates_attack_cost():
    _, frag = batch11.read("As long as you have an enduring story, creatures can't attack you unless their controller "
                           "pays {1} for each of those creatures.", MAN, DSL)
    ab, = frag["abilities"]
    assert (ab["static"], ab["duration"], ab["while"]) == ("attackCost", "asLongAs", {"condition": "enduringStory"})


def test_enduring_story_refused_without_the_manifest_condition():
    man = copy.deepcopy(MAN)
    del man["v06"]["conditions"]["kinds"]["enduringStory"]
    got = batch11.read("As long as you have an enduring story, creatures you control get +1/+1.", man, DSL)
    assert got[1]["missing_only"]["construct"] == "enduring_story"


def test_group_static_refused_when_the_filter_is_too_new():
    man = copy.deepcopy(MAN)
    man["v06"]["filteredAffected"]["fieldsSince"]["token"] = "0.99"
    got = batch11.read("Creature tokens you control that are enchanted or equipped get +1/+1.", man, DSL)
    assert got[1]["missing_only"]["construct"] == "group_static"


_DIED = "Whenever another nontoken creature you control dies, "


def test_died_card_returns_to_hand():
    ab = batch2.build_trigger(_DIED + "if it was enchanted or equipped, return it to its owner's hand.", MAN, DSL)
    assert ab["trigger"]["source"]["attachedBy"] == {"anySubtypes": ["Aura", "Equipment"]}
    assert ab["trigger"]["source"]["token"] is False and "interveningIf" not in ab
    assert ab["effects"] == [{"node": "moveZone", "destination": "hand",
                              "target": {"of": "permanent", "ref": "triggerObject"}}]


@pytest.mark.parametrize("where", ["the battlefield", "your hand"])
def test_died_card_refused_to_anywhere_but_hand(where):
    got = batch2.build_trigger(_DIED + f"return it to {where}.", MAN, DSL)
    assert isinstance(got, Refused) and got.construct == "died_card_destination"


def test_died_card_refused_without_the_manifest_key():
    man = copy.deepcopy(MAN)
    del man["v06"]["zoneReturns"]["diedCard"]
    got = batch2.build_trigger(_DIED + "return it to its owner's hand.", man, DSL)
    assert isinstance(got, Refused) and got.construct == "died_card_return"


_COUNTER = "Whenever ~ enters or attacks, put a +1/+1 counter on target creature."


def test_counter_on_a_chosen_target_creature():
    ab = batch2.build_trigger(_COUNTER, MAN, DSL)
    assert ab["effects"] == [{"node": "addCounters", "kind": "p1p1", "count": 1,
                              "target": {"mode": "target", "of": "permanent", "types": ["Creature"]}}]


def test_counter_on_a_chosen_target_creature_refused_without_the_manifest_node():
    man = copy.deepcopy(MAN)
    man["v06"]["triggerListTarget"]["listNodes"].remove("addCounters")
    got = batch2.build_trigger(_COUNTER, man, DSL)
    assert isinstance(got, Refused) and got.construct == "trigger_target"


_SAC = "Sacrifice five Treasures: Search your library for an artifact or Dragon card, put that card onto the battlefield, then shuffle."


def test_sacrifice_many_and_search_either():
    _, frag = batch11.read(_SAC, MAN, DSL)
    assert frag["abilities"] == [{
        "kind": "activated",
        "costs": [{"cost": "sacrifice", "count": 5,
                   "selector": {"of": "permanent", "subtypes": ["Treasure"], "controller": "you"}}],
        "effects": [{"node": "search", "filter": {"of": "card", "anyOf": [{"types": ["Artifact"]}, {"subtypes": ["Dragon"]}]},
                     "destination": "battlefield", "shuffle": "after"}]}]


def test_sacrifice_many_beside_another_cost_refused():
    _, frag = batch11.read("{T}, " + _SAC, MAN, DSL)
    assert frag["missing_only"]["construct"] == "sacrifice_count_with_cost"


@pytest.mark.parametrize("path,construct", [
    (("costs", "kinds", "sacrifice", "params", "count"), "sacrifice_count"),
    (("selector", "fields", "anyOf", "positionsSince", "search"), "search_any_of"),
])
def test_sacrifice_many_refused_without_the_manifest_key(path, construct):
    man = copy.deepcopy(MAN)
    node = man["v06"]
    for key in path[:-1]:
        node = node[key]
    del node[path[-1]]
    _, frag = batch11.read(_SAC, man, DSL)
    assert frag["missing_only"]["construct"] == construct
