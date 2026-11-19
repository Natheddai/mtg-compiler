"""F6 (ruling intake-build, commit 4): engine_check reads trigger effect targets
from the manifest's `triggerShapes`, not from a rule copied out of the README."""

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mtg_compiler.engine_check import check_card  # noqa: E402
from mtg_compiler.version import ENGINE_VERSION  # noqa: E402

CAPS = json.loads((ROOT / f"capabilities-{ENGINE_VERSION}.json").read_text(encoding="utf-8"))


def creature(node, target, **slots):
    eff = {"node": node, "target": target, **slots}
    return {"id": "t", "oracleId": "o-t", "name": "T", "types": ["Creature"], "power": 1, "toughness": 1,
            "abilities": [{"kind": "triggered", "trigger": {"on": "entersBattlefield", "scope": "self"},
                           "effects": [eff]}]}


def shape_reasons(card, caps):
    _, reasons = check_card(card, caps, dsl="0.5")
    return [r for r in reasons if "triggerShapes" in r]


@pytest.mark.parametrize("node,target,slots,ok", [
    ("draw", "you", {"count": 1}, True),
    ("draw", "targetPlayer", {"count": 1}, False),
    ("gainLife", "you", {"amount": 1}, True),
    ("damage", "eachOpponent", {"amount": 1}, True),
    ("damage", "targetCreature", {"amount": 1}, False),
    ("loseLife", "eachPlayer", {"amount": 1}, True),
])
def test_targets_follow_the_manifest(node, target, slots, ok):
    assert (shape_reasons(creature(node, target, **slots), CAPS) == []) is ok


def test_editing_the_manifest_flips_the_verdict():
    card = creature("draw", "targetPlayer", count=1)
    caps = copy.deepcopy(CAPS)
    caps["triggerShapes"]["draw"].append("targetPlayer")
    assert shape_reasons(card, CAPS) and not shape_reasons(card, caps)
    caps = copy.deepcopy(CAPS)
    caps["triggerShapes"]["gainLife"].remove("you")
    assert shape_reasons(creature("gainLife", "you", amount=1), caps)


def test_manifest_without_the_key_skips_the_dimension():
    caps = {k: v for k, v in CAPS.items() if k != "triggerShapes"}
    assert shape_reasons(creature("draw", "targetPlayer", count=1), caps) == []


def test_no_hand_copied_trigger_rule_remains():
    src = (ROOT / "mtg_compiler" / "engine_check.py").read_text(encoding="utf-8")
    assert "README L88-90" not in src and '("draw", "gainLife")' not in src
