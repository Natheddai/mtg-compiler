"""The three rules engine 0.3.22 added to ManifestOracle.cs.txt (ruling f2076dc item 1): printed colours
(`v06.printedColors`), an activated ability's own `costModifier` (`abilitySelfSince`) and counted amounts
(`countFields`, `countOf`)."""

import json
from pathlib import Path

import pytest

from mtg_compiler.oracle_v06 import ManifestOracle
from mtg_compiler.version import ENGINE_VERSION

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
ORACLE = ManifestOracle(MANIFEST)


def _card(**extra):
    return {"id": "p", "oracleId": "o-p", "name": "P", "types": ["Artifact"], **extra}


def causes(card, dsl="0.17"):
    return list(ORACLE.check(card, dsl).causes)


@pytest.mark.parametrize("colors,want", [
    (["R"], []), (["W", "U"], []), ([], ["Parameter"]), (["R", "R"], ["Parameter"]),
    (["X"], ["Vocabulary"]), ("R", ["Structure"]), ([1], ["Structure"]),
])
def test_the_colour_indicator(colors, want):
    assert causes(_card(colors=colors)) == want


def test_the_colour_indicator_is_unknown_before_0_17():
    assert causes(_card(colors=["R"]), "0.16") == ["Structure"]


def _spell_mod(amount, direction="reduce"):
    return {"costModifier": {"direction": direction, "amount": amount}}


YOU = json.loads(MANIFEST["v06"]["selector"]["shorthands"]["target"]["you"])
COUNT = {"of": "permanent", "controller": "you", "subtypes": ["Dragon"]}


@pytest.mark.parametrize("amount", [
    {"mana": "{1}", "per": {"of": "permanent", "types": ["Creature"], "controller": "you", "attacking": True}},
    {"totalManaValue": COUNT},
])
def test_a_counted_amount(amount):
    assert causes(_card(**_spell_mod(amount))) == []


@pytest.mark.parametrize("amount,want", [
    ({"totalManaValue": COUNT, "mana": "{1}"}, "Parameter"),
    ({"totalManaValue": COUNT, "per": COUNT}, "Parameter"),
    ({"mana": "{1}", "per": {"of": "card"}}, "Unimplemented"),
    ({"mana": "{1}", "per": {"of": "permanent", "state": "tapped"}}, "Unimplemented"),
])
def test_a_counted_amount_the_engine_does_not_count(amount, want):
    assert want in causes(_card(**_spell_mod(amount)))


def _activated(modifier):
    return _card(abilities=[{"kind": "activated", "costs": [{"cost": "mana", "amount": "{2}"}],
                             "effects": [{"node": "draw", "count": 1,
                                          "target": YOU}],
                             "costModifier": modifier}])


def test_an_activated_abilitys_own_modifier_follows_the_same_rules():
    good = {"direction": "reduce", "amount": {"mana": "{1}", "per": COUNT}}
    base = causes(_activated(good))
    coloured = causes(_activated({"direction": "reduce", "amount": {"mana": "{W}"}}))
    assert base == []
    assert coloured == ["Unimplemented"]


@pytest.mark.parametrize("extra,want", [
    ({"keywordAbility": "equip"}, []),
    ({"targeting": {"self": True}}, []),
])
def test_activated_appliesto_with_keyword_and_targeting(extra, want):
    mod = {"kind": "costModifier", "appliesTo": "activated", "direction": "reduce", "amount": {"mana": "{2}"},
           "affected": {"of": "permanent", "controller": "you"}, **extra}
    assert causes(_card(abilities=[mod])) == want
