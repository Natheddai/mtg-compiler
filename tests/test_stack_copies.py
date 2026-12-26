"""Copies on the stack and new targets (ruling COMPILER-2026-12-26-strionic-wylls; engine 0.3.79, DSL 0.48):
`mtg_compiler/stack_copies.py`, P220-P222.

Each form is checked for the exact DSL it emits, its refusal by name without the manifest shape that gates it, and no
reading before DSL 0.48. Strionic Resonator and Wyll's Reversal are judged by the real engine checker.
"""

import copy
import gzip
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from mtg_compiler import patterns  # noqa: E402
from mtg_compiler.oracle_v06 import ManifestOracle  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402
from deck_report import judge_card  # noqa: E402
from conftest import require_checker_or_skip  # noqa: E402

ORACLE_FILE = ROOT / "data" / "oracle" / "oracle-cards-20261127.jsonl.gz"

MANIFEST = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))
DSL = MANIFEST["dsl"]
SCHEMA = json.loads((ROOT / "schema" / f"card-dsl.v{DSL}.json").read_text(encoding="utf-8"))

COPY = "Copy target triggered ability you control. You may choose new targets for the copy."
RETARGET = "You may choose new targets for target spell or ability."
ROLL = ("Choose target spell or ability with one or more targets. Roll a d{sides} and add the greatest power among "
        "creatures you control.\n{low}—{high} | You may choose new targets for that spell or ability.\n{top}+ | You "
        "may choose new targets for that spell or ability. Then copy it. You may choose new targets for the copy.")


def parsed(text, dsl=DSL):
    a, sp, _, residue, missing = patterns.parse_text(text, dsl)
    return a, sp, residue, [m["construct"] for m in missing]


def official(name):
    with gzip.open(ORACLE_FILE, "rt", encoding="utf-8") as f:
        return next(c for c in map(json.loads, f) if c["name"] == name)


def test_copying_your_triggered_ability_takes_its_cost_from_the_text():
    a, _, residue, missing = parsed("{5}, {T}: " + COPY)
    assert residue == [] and missing == []
    assert a == [{"kind": "activated", "costs": [{"cost": "mana", "amount": "{5}"}, {"cost": "tap"}], "effects": [
        {"node": "copySpell", "newTargets": "choose",
         "target": {"mode": "target", "of": "ability", "kind": "triggered", "controller": "you"}}]}]


def test_new_targets_for_a_spell_or_ability():
    _, sp, residue, missing = parsed(RETARGET)
    assert residue == [] and missing == []
    assert sp == {"targets": "targetSpellOrAbility", "effects": [
        {"node": "chooseNewTargets", "target": {"mode": "target", "of": "spellOrAbility"}}]}


def test_the_die_and_both_rows_come_from_the_text():
    _, sp, residue, missing = parsed(ROLL.format(sides=12, low=1, high=8, top=9))
    assert residue == [] and missing == []
    assert sp["targets"] == "targetSpellOrAbilityWithTargets"
    roll, = sp["effects"]
    assert roll["sides"] == 12
    assert roll["plus"] == {"kind": "greatest", "stat": "power",
                            "of": {"of": "permanent", "controller": "you", "types": ["Creature"]}}
    low, high = roll["results"]
    hit = {"mode": "target", "of": "spellOrAbility", "withTargets": True}
    assert (low["min"], low["max"], high["min"], "max" in high) == (1, 8, 9, False)
    assert low["effects"] == [{"node": "chooseNewTargets", "target": hit}]
    assert high["effects"] == low["effects"] + [{"node": "copySpell", "newTargets": "choose", "target": hit}]


@pytest.mark.parametrize("low,high,top", [(1, 14, 14), (9, 3, 15), (0, 14, 15)])
def test_rows_out_of_order_are_refused_by_name(low, high, top):
    _, sp, _, missing = parsed(ROLL.format(sides=20, low=low, high=high, top=top))
    assert sp is None and missing == ["dice_result"]


@pytest.mark.parametrize("text", [
    "{2}, {T}: Copy target activated ability you control. You may choose new targets for the copy.",
    "{2}, {T}: Copy target triggered ability. You may choose new targets for the copy.",
    "{2}, {T}: Copy target triggered ability you control.",
    "Change the target of target spell or ability with a single target.",
    "You may choose new targets for target spell.",
    ROLL.format(sides=20, low=1, high=14, top=15).replace("greatest power", "total power"),
    ROLL.format(sides=20, low=1, high=14, top=15).replace("creatures you control", "creatures on the battlefield"),
])
def test_other_wording_stays_unread(text):
    a, sp, residue, missing = parsed(text)
    assert residue or missing
    assert "chooseNewTargets" not in json.dumps([a, sp]) and '"ability"' not in json.dumps([a, sp])


@pytest.mark.parametrize("text,shape", [
    ("{2}, {T}: " + COPY, "copyTriggeredAbility"),
    (RETARGET, "chooseNewTargets"),
    (ROLL.format(sides=20, low=1, high=14, top=15), "rollForNewTargets"),
])
def test_without_the_manifest_shape_it_is_refused_by_name(text, shape, monkeypatch):
    man = copy.deepcopy(MANIFEST)
    man["v06"]["abilityShapes"]["shapes"] = [r for r in man["v06"]["abilityShapes"]["shapes"] if r["name"] != shape]
    from mtg_compiler import batch14, stack_copies
    got = stack_copies.read(" ".join(text.replace("\n", " ").split()), man, DSL, batch14.parse_costs)
    assert type(got).__name__ == "Refused" and shape in str(got)


@pytest.mark.parametrize("text", ["{2}, {T}: " + COPY, RETARGET, ROLL.format(sides=20, low=1, high=14, top=15)])
def test_nothing_is_read_before_dsl_0_48(text):
    a, sp, residue, missing = parsed(text, "0.47")
    assert residue or missing
    assert "chooseNewTargets" not in json.dumps([a, sp]) and '"ability"' not in json.dumps([a, sp])


@pytest.mark.parametrize("name", ["Strionic Resonator", "Wyll's Reversal"])
def test_the_card_passes_the_engine_checker(name):
    require_checker_or_skip()
    judged = judge_card(name, official(name), ManifestOracle(MANIFEST), SCHEMA, DSL, True, MANIFEST)
    assert judged["fullySupported"], judged
