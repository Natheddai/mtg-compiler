"""`oracle_composed.py`: two or three effects in one ability (manifest `v06.composedEffects`, 0.51, D132), and the
supertype Snow (`v06.cardSupertypesSince`)."""

import pytest

from test_oracle_described import CREATURE, NONBLACK, ORACLE, SELF, verdict

YOU = {"controller": "you", "of": "player"}
LIFE = {"node": "gainLife", "amount": 3, "target": YOU}
SCRY = {"node": "scry", "count": 2, "target": YOU}
DRAW = {"node": "draw", "count": 1, "target": YOU}
DISCARD = {"node": "discard", "count": 2, "target": YOU}
BLACK_MANA = {"node": "addMana", "color": "B", "target": YOU}
GROUP = {"mode": "each", "of": "permanent", "types": ["Creature"], "controller": "opponent"}
EOT = {"duration": "untilEndOfTurn"}


def fits(kind, *effects, dsl="0.51", **more):
    return verdict(kind, None, dsl, list(effects), **more).supported


@pytest.mark.parametrize("kind", ["activated", "triggered", "spell"])
@pytest.mark.parametrize("effects", [
    [{"node": "destroy", "target": NONBLACK}, LIFE],
    [{"node": "pump", "power": 2, "toughness": 1, "target": NONBLACK, **EOT},
     {"node": "grantKeyword", "keyword": "flying", "target": NONBLACK, **EOT}, DRAW],
    [{"node": "moveZone", "destination": "exile", "target": NONBLACK}, {"node": "loseLife", "amount": 2, "target": YOU}],
], ids=["destroy, gain life", "bonus, keyword, draw", "exile, lose life"])
def test_effects_that_work_alone_work_together_from_0_51_on(kind, effects):
    assert fits(kind, *effects)
    assert not fits(kind, *effects, dsl="0.50")


def test_both_effects_name_the_same_target():
    bonus = {"node": "pump", "power": 2, "toughness": 1, "target": CREATURE, **EOT}
    assert fits("triggered", bonus, {"node": "untap", "target": CREATURE})
    assert not fits("triggered", bonus, {"node": "untap", "target": NONBLACK})
    assert verdict("triggered", None, "0.51", [bonus, {"node": "untap", "target": NONBLACK}]).causes == ("Unimplemented",)


@pytest.mark.parametrize("word", ["cant_block", "cant_attack", "cant_be_blocked"])
def test_a_group_never_takes_these_words_and_one_creature_does(word):
    """611.2c: a creature that arrives later is meant too, which a grant to the creatures there now misses."""
    def can_t(target):
        return {"node": "grantKeyword", "keyword": word, "target": target, **EOT}
    assert not fits("triggered", can_t(GROUP), LIFE)
    assert not fits("triggered", {**can_t(GROUP), "keywords": [word, "menace"]}, LIFE)
    assert fits("triggered", can_t(CREATURE), LIFE)
    assert fits("triggered", {"node": "pump", "power": -1, "toughness": -1, "target": GROUP, **EOT}, LIFE)


def test_mana_in_an_activated_ability_needs_a_draw_beside_it():
    """605.1a: with a draw it uses the stack; without one it would be a mana ability."""
    assert fits("activated", BLACK_MANA, DRAW)
    assert not fits("activated", BLACK_MANA, SCRY)
    assert fits("triggered", BLACK_MANA, SCRY)


def test_discard_in_an_activated_ability_stands_in_a_list_only():
    assert fits("activated", DRAW, DISCARD)
    assert not fits("activated", DISCARD)


def test_what_the_table_does_not_list_stays_refused():
    destroy = {"node": "destroy", "target": NONBLACK}
    assert not fits("triggered", destroy, LIFE, DRAW, {"node": "scry", "count": 1, "target": YOU})              # four
    assert not fits("triggered", destroy, {**LIFE, "optional": True})                                           # "you may"
    assert not fits("triggered", destroy, {**LIFE, "amount": {"kind": "eventAmount"}})
    assert not fits("triggered", destroy, LIFE, delayUntil="endStep")
    assert not fits("triggered", {"node": "moveZone", "destination": "battlefield", "target": NONBLACK}, LIFE)
    assert not fits("triggered", {"node": "addCounters", "kind": "p1p1", "count": 1, "target": {**CREATURE, "zone": "graveyard"}}, LIFE)
    assert fits("spell", DRAW, {"node": "damage", "amount": 2, "target": GROUP}, targets="none")
    assert not fits("spell", DRAW, {"node": "damage", "amount": 2, "target": GROUP}, targets="targetCreature")


def test_an_oracle_keeps_its_findings_apart_from_its_trials():
    """Judging each effect alone leaves nothing behind: the same verdict twice, and no finding of a trial in it."""
    for _ in range(2):
        assert fits("triggered", {"node": "addCounters", "kind": "p1p1", "count": 1, "target": SELF}, LIFE)
        assert verdict("triggered", None, "0.51", [LIFE, {"node": "bogus"}]).cause == "Vocabulary"


def test_a_snow_land_from_0_51_on():
    land = {"id": "s", "oracleId": "s", "name": "S", "types": ["Land"], "supertypes": ["Basic", "Snow"], "subtypes": ["Forest"]}
    assert ORACLE.check(land, "0.51").supported
    assert ORACLE.check(land, "0.50").causes == ("Vocabulary",)
    assert ORACLE.check({**land, "supertypes": ["Basic", "World"]}, "0.51").causes == ("Vocabulary",)
