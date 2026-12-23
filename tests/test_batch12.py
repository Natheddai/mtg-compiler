"""C8e (ruling COMPILER-2026-12-23-c8e): the deck cards that look, pay and choose, and the refusals by name."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import deck_report  # noqa: E402
from mtg_compiler import batch12, events, patterns  # noqa: E402
from mtg_compiler.engine_checkcard import checker_available  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.search import Refused  # noqa: E402
from mtg_compiler.version import manifest_dsl  # noqa: E402

DSL = manifest_dsl()
MAN = events._manifest()
CARDS = ["Dáin's Company", "Herald's Horn", "Gathering Stone", "Dawn of Hope", "Ancestral Katana", "Brave the Elements",
         "Feat of Resistance", "Brainstone", "Orcrist, Goblin-cleaver"]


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


LOOK = "Look at the top card of your library. If it's a card of the chosen type, you may reveal it and put it into your hand."


def test_chosen_type_without_a_choice_is_refused():
    """The checker passes such a card (engine gap), so the compiler refuses it (C4)."""
    text = "At the beginning of your upkeep, look at the top card of your library. " + LOOK.split(". ", 1)[1]
    card = {"name": "Probe", "type_line": "Artifact", "mana_cost": "{3}", "layout": "normal", "oracle_text": text}
    got, residue = deck_report.compile_card(card, DSL, MAN)
    assert got is None and any("chosen type" in r for r in residue)
    chooses = dict(card, oracle_text="As this artifact enters, choose a creature type.\n" + text)
    assert deck_report.compile_card(chooses, DSL, MAN)[1] == []


def test_gathering_stone_has_two_triggers():
    text = ("As this artifact enters, choose a creature type.\nWhen this artifact enters and at the beginning of your "
            "upkeep, " + LOOK[0].lower() + LOOK[1:])
    abilities, _spell, _modes, residue, _missing = patterns.parse_text(text, DSL)
    assert not residue
    assert [a["trigger"]["on"] for a in abilities[1:]] == ["entersBattlefield", "upkeep"]
    assert all(a["effects"][0]["rest"] == "top" for a in abilities[1:])


def test_take_two_refused_by_name():
    got = batch12.trigger_effect(
        "look at the top five cards of your library. You may reveal up to two creature cards from among them and put "
        "them into your hand. Put the rest on the bottom of your library in a random order.", {}, MAN, DSL)
    assert isinstance(got, Refused) and got.construct == "look_top_take_many"


def test_look_top_needs_the_manifest_row():
    man = copy.deepcopy(MAN)
    del man["v06"]["lookTop"]
    got = batch12.trigger_effect("look at the top card of your library. " + LOOK.split(". ", 1)[1], {}, man, DSL)
    assert isinstance(got, Refused) and got.construct == "look_top"


@pytest.mark.parametrize("body, construct", [
    ("pay {2}. If you do, draw a card", "resolution_payment"),
    ("you may pay {X}. If you do, draw a card", "resolution_payment"),
    ("you may pay {W/U}. If you do, draw a card", "resolution_payment"),
    ("you may pay {1}. When you do, draw a card", "trigger_reflexive"),
])
def test_payments_refused_by_name(body, construct):
    body = body if body.startswith("you") else "you " + body  # not optional
    got = batch12.trigger_effect(body, {"it": "triggerObject"}, MAN, DSL)
    assert isinstance(got, Refused) and got.construct == construct


@pytest.mark.parametrize("key, text", [
    ("resolutionPayment", "you may pay {2}. If you do, draw a card"),
    ("resolutionChoice", "choose a creature type. Create a Treasure token for each creature you control of that type"),
])
def test_shape_needs_the_manifest_row(key, text):
    man = copy.deepcopy(MAN)
    del man["v06"][key]
    assert isinstance(batch12.trigger_effect(text, {}, man, DSL), Refused)


# ------------------------------------------------------------------------------- section 5: qualified counter targets
@pytest.mark.parametrize("words, target", [
    ("target creature you control", {"controller": "you", "types": ["Creature"]}),
    ("another target creature you control", {"controller": "you", "types": ["Creature"], "other": True}),
    ("target Dwarf you control", {"controller": "you", "subtypes": ["Dwarf"]}),
    ("target legendary creature you control", {"controller": "you", "supertypes": ["Legendary"], "types": ["Creature"]}),
])
def test_triggered_counters_on_a_qualified_target(words, target):
    abilities, _s, _m, residue, _x = patterns.parse_text(f"When ~ enters, put a +1/+1 counter on {words}.", DSL)
    assert not residue
    assert abilities[0]["effects"][0]["target"] == {"of": "permanent", "mode": "target", **target}


def test_qualified_counter_target_needs_the_manifest_row():
    from mtg_compiler import batch2
    man = copy.deepcopy(MAN)
    del man["v06"]["triggerListTarget"]
    assert isinstance(batch2.effect_target("another target creature you control", "addCounters", {}, man, DSL), Refused)
