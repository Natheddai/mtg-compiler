"""`oracle_described.py`: one effect on any permanent a card describes (manifest `v06.describedTargets`, 0.50, D127)."""

import json
from pathlib import Path

import pytest

from mtg_compiler.oracle_v06 import ManifestOracle
from mtg_compiler.version import ENGINE_VERSION

ROOT = Path(__file__).resolve().parents[1]
MAN = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
ORACLE = ManifestOracle(MAN)
ENTERS = {"on": "entersBattlefield", "source": {"self": True}}
CREATURE = {"mode": "target", "of": "permanent", "types": ["Creature"]}
NONBLACK = {**CREATURE, "notColors": ["B"]}
LAND = {"mode": "target", "of": "permanent", "types": ["Land"], "subtypes": ["Forest"]}
SELF = {"self": True}
OR_FLIER = {"mode": "target", "of": "permanent", "anyOf": [
    {"of": "permanent", "types": ["Artifact"]}, {"of": "permanent", "types": ["Creature"], "anyKeywords": ["flying"]}]}


def verdict(kind, effect, dsl="0.50", effects=None, **more):
    effects = effects or [effect]
    card = {"id": "t", "oracleId": "t", "name": "T", "manaCost": "{2}{W}", "types": ["Creature"], "subtypes": ["Cat"],
            "power": 2, "toughness": 2}
    if kind == "spell":
        card = {**card, "types": ["Sorcery"], "spell": {"targets": "targetCreature", "effects": effects, **more}}
        for f in ("subtypes", "power", "toughness"):
            card.pop(f)
    elif kind == "triggered":
        card["abilities"] = [{"kind": kind, "trigger": ENTERS, "effects": effects, **more}]
    else:
        card["abilities"] = [{"kind": kind, "costs": [{"cost": "tap"}], "effects": effects, **more}]
    return ORACLE.check(card, dsl)


@pytest.mark.parametrize("kind", ["activated", "triggered", "spell"])
@pytest.mark.parametrize("effect", [
    {"node": "destroy", "target": NONBLACK},
    {"node": "untap", "target": {**CREATURE, "state": ["attacking"]}},
    {"node": "moveZone", "target": NONBLACK, "destination": "hand"},
    {"node": "moveZone", "target": {**CREATURE, "token": True}, "destination": "exile"},
    {"node": "addCounters", "target": NONBLACK, "kind": "p1p1", "count": 2},
    {"node": "pump", "target": NONBLACK, "power": 2, "toughness": 1, "duration": "untilEndOfTurn"},
], ids=lambda e: e["node"])
def test_one_effect_on_a_described_permanent_from_0_50_on(kind, effect):
    assert verdict(kind, effect).supported, verdict(kind, effect)
    assert not verdict(kind, effect, "0.49").supported


def test_a_keyword_inside_a_member_is_read_there_and_nowhere_else():
    destroy = {"node": "destroy", "target": OR_FLIER}
    assert verdict("spell", destroy, targets="targetPermanent").supported
    assert verdict("triggered", destroy).supported
    assert not verdict("triggered", None, effects=[destroy, {"node": "draw", "count": 1, "target": {
        "controller": "you", "of": "player"}}]).supported
    power = {**OR_FLIER, "anyOf": [OR_FLIER["anyOf"][0], {"of": "permanent", "types": ["Creature"], "stats": [
        {"stat": "power", "op": ">=", "value": 4}]}]}
    assert not verdict("triggered", {"node": "destroy", "target": power}).supported


def test_a_spells_word_says_no_more_than_the_description():
    effect = {"node": "destroy", "target": {"mode": "target", "of": "permanent", "token": True}}
    assert verdict("spell", effect, targets="targetPermanent").supported
    assert "Constraint" in verdict("spell", effect, targets="targetCreature").causes
    assert "Constraint" in verdict("spell", effect, targets="targetPlayer").causes


@pytest.mark.parametrize("kind, effect, more", [
    ("triggered", {"node": "moveZone", "target": NONBLACK, "destination": "library"}, {}),
    ("triggered", {"node": "addCounters", "target": NONBLACK, "kind": "loyalty", "count": 2}, {}),
    ("triggered", {"node": "pump", "target": NONBLACK, "power": 2, "toughness": 1, "duration": "indefinite"}, {}),
    ("triggered", {"node": "destroy", "target": {**NONBLACK, "state": ["unblocked"]}}, {}),
    ("triggered", {"node": "destroy", "target": {**NONBLACK, "attacking": True}}, {}),
    ("activated", {"node": "destroy", "target": NONBLACK, "optional": True}, {}),
    ("activated", {"node": "moveZone", "target": NONBLACK, "destination": "exile", "until": "sourceLeaves"}, {}),
    ("triggered", {"node": "moveZone", "target": NONBLACK, "destination": "hand", "until": "sourceLeaves"}, {}),
    ("triggered", {"node": "moveZone", "target": SELF, "destination": "exile"}, {}),
    ("activated", {"node": "destroy", "target": NONBLACK}, {"zone": "graveyard"}),
    ("triggered", {"node": "damage", "target": NONBLACK, "amount": {"kind": "eventAmount"}}, {}),
])
def test_what_the_table_does_not_list_stays_refused(kind, effect, more):
    assert not verdict(kind, effect, **more).supported


def test_the_controls_of_the_refusals_above():
    exile = {"node": "moveZone", "target": NONBLACK, "destination": "exile"}
    assert verdict("triggered", {**exile, "until": "sourceLeaves"}).supported
    assert verdict("triggered", {"node": "destroy", "target": NONBLACK, "optional": True}).supported
    assert verdict("activated", {"node": "destroy", "target": NONBLACK}, zone="hand").supported
    assert verdict("triggered", {"node": "addCounters", "target": SELF, "kind": "p1p1", "count": 2}).supported
    assert verdict("activated", {"node": "untap", "target": LAND}).supported


def test_several_keywords_at_once_from_an_activated_ability_need_the_table():
    grant = {"node": "grantKeyword", "target": NONBLACK, "keywords": ["flying", "haste"], "duration": "untilEndOfTurn"}
    assert verdict("activated", grant).supported
    assert not verdict("activated", None, effects=[grant, {"node": "draw", "count": 1, "target": {
        "controller": "you", "of": "player"}}]).supported
    one = {"node": "grantKeyword", "target": NONBLACK, "keyword": "protection", "duration": "untilEndOfTurn"}
    assert not verdict("activated", one).supported


def test_the_verdict_leaves_nothing_behind():
    assert not verdict("triggered", {"node": "destroy", "target": {**NONBLACK, "state": ["unblocked"]}}).supported
    assert verdict("triggered", {"node": "destroy", "target": NONBLACK}).supported
    assert not ORACLE.older and not ORACLE.described


def test_an_older_rule_that_takes_the_shape_still_takes_it(monkeypatch):
    """C# judges by the older rules first; the table is asked only for what they refuse."""
    asked = []
    table = ORACLE._described_effect
    monkeypatch.setattr(ORACLE, "_described_effect", lambda e, kind, owner: (asked.append(e), table(e, kind, owner)))
    plain = {"node": "tap", "target": CREATURE}
    assert verdict("triggered", plain).supported and verdict("triggered", plain, "0.49").supported and asked == []
    assert verdict("triggered", {"node": "destroy", "target": NONBLACK}).supported and len(asked) == 1


@pytest.mark.parametrize("kind", ["activated", "triggered", "spell"])
@pytest.mark.parametrize("state, taken", [("tapped", True), ("attached", False), ("unattached", False)])
def test_a_state_the_selector_knows_but_the_table_does_not_name_is_refused(kind, state, taken):
    """"Attached" is a word of the manifest's selector, and not one of `describedTargets.states`."""
    assert verdict(kind, {"node": "destroy", "target": {**NONBLACK, "state": [state]}}).supported is taken


def test_one_return_in_a_modes_list_is_refused_and_no_crash():
    """Alley Evasion: a mode's list with one zone change."""
    yours, word = {**CREATURE, "controller": "you"}, "targetCreatureYouControl"
    modes = {"least": 1, "most": 1, "list": [
        {"targets": word, "effects": [{"node": "pump", "target": yours, "power": 1, "toughness": 2, "duration": "untilEndOfTurn"}]},
        {"targets": word, "effects": [{"node": "moveZone", "target": yours, "destination": "hand"}]}]}
    card = {"id": "t", "oracleId": "t", "name": "T", "manaCost": "{W}", "types": ["Instant"], "spell": {"modes": modes}}
    assert ORACLE.check(card, "0.50").causes == ("Unimplemented",)
