"""`oracle_grouped.py`: one effect on every permanent a card describes, proliferate and scry in more places (manifest
`v06.describedGroups`, 0.52, D133)."""

import pytest

from test_oracle_described import CREATURE, ORACLE, SELF, verdict

GROUP = {"mode": "each", "of": "permanent", "types": ["Creature"]}
WHITE = {**GROUP, "colors": ["W"]}
ATTACKING = {**GROUP, "state": ["attacking"]}
OTHERS = {**GROUP, "controller": "you", "other": True}
YOU = {"controller": "you", "of": "player"}
EOT = {"duration": "untilEndOfTurn"}
BONUS = {"node": "pump", "power": 2, "toughness": 1, **EOT}
DRAW = {"node": "draw", "count": 1, "target": YOU}
KINDS = ["activated", "triggered", "spell"]


def fits(kind, *effects, dsl="0.52", **more):
    if kind == "spell":
        more = {"targets": "none", **more}
    return verdict(kind, None, dsl, list(effects), **more).supported


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("effect", [
    {"node": "destroy", "target": WHITE}, {"node": "destroyAll", "target": WHITE}, {**BONUS, "target": ATTACKING},
    {"node": "grantKeyword", "keywords": ["flying", "haste"], **EOT, "target": ATTACKING},
    {"node": "damage", "amount": 2, "target": {**GROUP, "anyKeywords": ["flying"]}},
    {"node": "addCounters", "kind": "p1p1", "count": 2, "target": {**GROUP, "controller": "you", "subtypes": ["Zombie"]}},
    {"node": "tap", "target": {**GROUP, "notColors": ["B"]}}, {"node": "untap", "target": ATTACKING},
], ids=lambda e: e["node"])
def test_one_effect_on_a_described_group_from_0_52_on(kind, effect):
    assert fits(kind, effect)
    if effect["node"] not in ("damage", "addCounters"):     # an older table takes some of these
        assert not fits(kind, effect, dsl="0.51")


def test_proliferate_and_scry_in_every_kind_of_ability():
    for kind in KINDS:
        assert fits(kind, {"node": "proliferate"})
        assert fits(kind, {"node": "scry", "count": 2, "target": YOU})
    assert not fits("triggered", {"node": "proliferate"}, dsl="0.51")
    assert not fits("activated", {"node": "scry", "count": 2, "target": YOU}, dsl="0.51")
    assert not fits("activated", {"node": "scry", "count": 2, "target": {"mode": "target", "of": "player"}})


@pytest.mark.parametrize("kind", KINDS)
def test_both_effects_of_a_list_name_the_same_group(kind):
    gains = {"node": "grantKeyword", "keyword": "trample", **EOT}
    bonus, trample = {**BONUS, "target": ATTACKING}, {**gains, "target": ATTACKING}
    assert fits(kind, bonus, trample, DRAW)
    assert not fits(kind, bonus, trample, dsl="0.51")
    assert not fits(kind, bonus, DRAW, trample)                        # the same group again after something else
    assert fits(kind, {"node": "destroy", "target": WHITE}, {"node": "proliferate"})


@pytest.mark.parametrize("word", ["cant_block", "cant_attack", "cant_be_blocked"])
@pytest.mark.parametrize("kind", KINDS)
def test_cant_block_on_a_group_is_taken_alone_and_in_a_list(kind, word):
    """611.2c: it holds for creatures that arrive later too, and the engine sees to that (`readLive`)."""
    effect = {"node": "grantKeyword", "keyword": word, "target": {**GROUP, "controller": "opponent"}, **EOT}
    assert fits(kind, effect) and fits(kind, effect, DRAW)


def test_other_means_other_than_the_source_so_a_spell_and_a_list_with_a_target_refuse_it():
    bonus = {**BONUS, "target": OTHERS}
    assert fits("triggered", bonus) and fits("activated", bonus)
    assert not fits("spell", bonus)
    counter = {"node": "addCounters", "kind": "p1p1", "count": 1}
    assert fits("triggered", {**counter, "target": SELF}, bonus)
    assert not fits("triggered", {**counter, "target": CREATURE}, bonus)


def test_what_the_table_does_not_list_stays_refused():
    destroy = {"node": "destroy", "target": WHITE}
    assert not fits("triggered", {**destroy, "optional": True})
    assert not fits("triggered", destroy, delayUntil="endStep")
    assert not fits("spell", destroy, targets="targetCreature")
    assert not fits("triggered", {"node": "moveZone", "destination": "exile", "target": WHITE})
    assert not fits("triggered", {"node": "destroy", "target": {**WHITE, "zone": "graveyard"}})
    assert not fits("triggered", {"node": "addCounters", "kind": "stun", "count": 1, "target": WHITE})
    assert not fits("triggered", {"node": "damage", "amount": {"kind": "eventAmount"}, "target": WHITE})
    assert not fits("triggered", {"node": "grantKeyword", "keyword": "protection", "target": WHITE, **EOT})
    assert fits("activated", destroy, zone="hand") and not fits("activated", destroy, zone="graveyard")


def test_an_oracle_keeps_its_findings_apart_from_its_trials():
    for _ in range(2):
        assert fits("triggered", {**BONUS, "target": ATTACKING})
    assert not ORACLE.described
