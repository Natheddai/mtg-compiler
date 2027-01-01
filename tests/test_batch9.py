"""Card batch 9 (ruling COMPILER-2026-12-23-c8b): the ten deck cards, their shapes, and the refusals when the pinned
manifest lacks a shape."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import deck_report  # noqa: E402
from mtg_compiler import batch9, events  # noqa: E402
from mtg_compiler.engine_checkcard import checker_available  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.search import Refused  # noqa: E402
from mtg_compiler.version import manifest_dsl  # noqa: E402

DSL = manifest_dsl()
CARDS = ["Hero's Blade", "Hammer of Nazahn", "Imperial Subduer", "Kitsune Dawnblade", "Sword of Fire and Ice",
         "Selfless Samurai", "The Lonely Mountain", "Abandoned Air Temple", "Chain Reaction", "Path to Exile"]


@pytest.fixture(scope="module")
def judged():
    man = events._manifest()
    schema = json.loads((ROOT / f"schema/card-dsl.v{DSL}.json").read_text(encoding="utf-8"))
    by_name = deck_report._oracle_by_name(sorted((ROOT / "data" / "oracle").glob("*.json")))
    oracle = ManifestOracle(man)
    return {n: deck_report.judge_card(n, by_name.get(n), oracle, schema, DSL, checker_available(), man) for n in CARDS}


@pytest.mark.parametrize("name", CARDS)
def test_deck_card_compiles_and_passes(judged, name):
    rec = judged[name]
    assert (rec["residue"], rec["compilerVerdict"]) == ([], "supported"), rec["compilerReason"]
    if checker_available():
        assert rec["fullySupported"], rec["checkerReport"]


@pytest.mark.parametrize("body", [
    "you may attach this Equipment to it", "you may attach that Equipment to target creature you control",
    "you may tap target creature", "tap target creature you don't control",
    "this Equipment deals 2 damage to any target and you draw a card"])
def test_trigger_shape_refused_without_its_manifest_key(body):
    man = copy.deepcopy(events._manifest())
    for key in ("attachTriggerObject", "triggerListTarget"):
        del man["v06"][key]
    assert isinstance(batch9.trigger_effect(body, {}, man, DSL), Refused)
    assert isinstance(batch9.trigger_effect(body, {}, events._manifest(), DSL), list)


@pytest.mark.parametrize("body", ["Another target creature you control gains indestructible until end of turn.",
                                  "Put a +1/+1 counter on each creature you control."])
def test_activated_shape_refused_without_its_manifest_key(body):
    man = copy.deepcopy(events._manifest())
    for key in ("qualifiedTarget", "activatedGroups"):
        del man["v06"][key]
    assert isinstance(batch9.activated(body, man, DSL), Refused)
    assert isinstance(batch9.activated(body, events._manifest(), DSL), list)


def test_search_for_the_targets_controller_refused_without_its_shape():
    man = copy.deepcopy(events._manifest())
    man["v06"]["effectLists"]["shapes"]["spell"].remove("search.targetController")
    text = ("Exile target creature. Its controller may search their library for a basic land card, put that card onto "
            "the battlefield tapped, then shuffle.")
    assert isinstance(batch9.spell(text, man, DSL), Refused)


def test_nothing_is_read_before_dsl_0_36():
    man = events._manifest()
    assert batch9.trigger_effect("you may tap target creature", {}, man, "0.35") is None
    assert batch9.activated("Put a +1/+1 counter on each creature you control.", man, "0.35") is None
    assert batch9.read("When this creature enters, you may tap target creature.", man, "0.35") is None


def test_two_effects_on_one_chosen_target_in_a_trigger_name_that_target_twice():
    """Read since `joined_parts.py`; played as Thoughtweft Lieutenant in tools/card-play/scripts.json."""
    from test_batch7 import _compiled
    _card, residue = _compiled("When this creature enters, target creature gets +2/+2 and gains flying until end of turn.")
    one = {"mode": "target", "of": "permanent", "types": ["Creature"]}
    assert residue == [] and [(e["node"], e["target"]) for e in _card["abilities"][0]["effects"]] == [
        ("pump", one), ("grantKeyword", one)]
