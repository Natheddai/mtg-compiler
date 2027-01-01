"""D134 (manifest `v06.modes.effectsSince`, 0.53): each mode of a spell is judged as the spell it would be alone."""

import copy

import pytest

from mtg_compiler.oracle_v06 import ManifestOracle
from test_oracle_described import ORACLE

YOU = {"controller": "you", "of": "player"}
ONE = {"of": "permanent", "mode": "target"}
GAIN = {"targets": "none", "effects": [{"node": "gainLife", "amount": 7, "target": YOU}]}
CLUE = {"node": "createToken", "name": "Clue", "types": ["Artifact"], "subtypes": ["Clue"], "target": YOU,
        "abilities": [{"kind": "activated", "costs": [{"cost": "mana", "amount": "{2}"}, {"cost": "sacrifice", "selector": {"self": True}}],
                       "effects": [{"node": "draw", "count": 1, "target": YOU}]}]}
BIG = {"targets": "targetCreature", "effects": [{"node": "moveZone", "destination": "exile", "target": {
    **ONE, "types": ["Creature"], "stats": [{"stat": "power", "op": ">=", "value": 5}]}}]}
GROUP = {"targets": "none", "effects": [{"node": "destroyAll", "target": {"of": "permanent", "mode": "each", "types": ["Creature"], "colors": ["W"]}}]}
NONBLACK = {**ONE, "types": ["Creature"], "notColors": ["B"]}
BOTH = {"targets": "targetCreature", "effects": [
    {"node": "tap", "target": NONBLACK}, {"node": "damage", "amount": 2, "target": NONBLACK}]}
WITH_CLUE = {"targets": "targetPermanent", "effects": [{"node": "destroy", "target": {**ONE, "anyTypes": ["Artifact", "Enchantment"]}}, CLUE]}


def check(*modes, dsl="0.53", oracle=ORACLE):
    card = {"id": "x", "name": "X", "types": ["Instant"], "colorIdentity": [], "manaCost": "{1}", "text": "",
            "spell": {"modes": {"least": 1, "most": 1, "list": list(modes)}}}
    return oracle.check(card, dsl).supported


def without(change):
    manifest = copy.deepcopy(ORACLE.M)
    change(manifest["v06"])
    return ManifestOracle(manifest)


@pytest.mark.parametrize("mode", [BIG, GROUP, BOTH], ids=["one described", "a group", "two effects"])
def test_a_mode_takes_what_a_spell_takes_from_0_53_on(mode):
    assert check(mode, GAIN) and check(GAIN, mode)
    assert not check(mode, GAIN, dsl="0.52")


def test_a_clue_beside_a_described_target_is_a_0_53_slot():
    assert check(WITH_CLUE, GAIN)
    spell = {"id": "x", "name": "X", "types": ["Instant"], "colorIdentity": [], "manaCost": "{1}", "text": "", "spell": WITH_CLUE}
    assert ORACLE.check(spell, "0.53").supported and not ORACLE.check(spell, "0.52").supported


@pytest.mark.parametrize("table,mode", [("describedTargets", BIG), ("describedGroups", GROUP), ("composedEffects", BOTH)])
def test_each_table_is_asked_in_a_mode_only_when_the_manifest_says_so(table, mode):
    """A list of one stands in the third table too (`minEffectsInMode`), so that one goes with the first two."""
    names = {table, "composedEffects"}
    assert not check(mode, GAIN, oracle=without(lambda v: [v["modes"]["effectsSince"].pop(n) for n in names]))
    assert not check(mode, GAIN, oracle=without(lambda v: v["modes"]["effectsSince"].update(dict.fromkeys(names, "0.54"))))
    assert not check(mode, GAIN, oracle=without(lambda v: v["modes"].update(effectsKinds=["triggered"])))


def test_two_different_targets_in_one_mode_stay_refused():
    other = copy.deepcopy(BOTH)
    other["effects"][1]["target"] = {**NONBLACK, "controller": "you"}
    assert not check(other, GAIN)
