"""`activated_extras.unoffered_target`: an activated ability the engine never offers is refused by name (review
COMPILER-2026-12-31-3a82d78). Goes with the refusal when the pin has the engine repair."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import corpus_line as cl  # noqa: E402
from deck_report import judge_card  # noqa: E402
from mtg_compiler.activated_extras import unoffered_target  # noqa: E402

SMALL = {"mode": "target", "of": "permanent", "types": ["Creature"], "stats": [{"stat": "power", "op": "<=", "value": 2}]}
PLAIN = {"mode": "target", "of": "permanent", "types": ["Creature"]}


def activated(target: dict, **more) -> dict:
    return {"kind": "activated", "costs": [{"cost": "tap"}], "effects": [{"node": "tap", "target": target}], **more}


@pytest.fixture(scope="module")
def judged():
    ctx, pool = cl.load_context(), {c["name"]: c for c in cl.read_oracle(cl.ORACLE_FILE)}
    return lambda name: judge_card(name, pool[name], ctx["oracle"], ctx["schema"], cl.ORACLE_STAMP, False, ctx["manifest"])


@pytest.mark.parametrize("name", ["Access Tunnel", "Intrepid Hero", "Kor Line-Slinger", "Mosstodon", "Tawnos's Wand",
                                  "Whalebone Glider"])
def test_an_activated_ability_that_targets_by_power_is_refused_by_name(judged, name):
    rec = judged(name)
    assert rec["card"] and rec["residue"] == [] and rec["compilerVerdict"] == "unsupported"
    assert rec["compilerReason"].startswith("activated_target_stats: ")
    assert "COMPILER-2026-12-31-3a82d78" in rec["compilerReason"]
    assert cl.status_of(name, rec) == "compiler-unsupported"


def test_the_same_target_in_a_trigger_stays_supported(judged):
    rec = judged("Subterranean Scout")
    assert rec["compilerVerdict"] == "supported"
    target = rec["card"]["abilities"][0]["effects"][0]["target"]
    assert target["mode"] == "target" and target["stats"] == [{"stat": "power", "op": "<=", "value": 2}]


@pytest.mark.parametrize("card", [
    {"abilities": [activated(SMALL)]},
    {"abilities": [activated({**PLAIN, "anyOf": [{"stats": SMALL["stats"]}, {"subtypes": ["Wall"]}]})]},
    {"abilities": [{"kind": "activated", "costs": [{"cost": "tap"}], "modes": {"least": 1, "most": 1, "list": [
        {"effects": [{"node": "tap", "target": PLAIN}]}, {"effects": [{"node": "tap", "target": SMALL}]}]}}]},
    {"abilities": [{"kind": "static", "grants": [activated(SMALL)]}]},
    {"layout": "dfc", "faces": [{}, {"abilities": [activated(SMALL)]}]},
])
def test_it_is_found_wherever_a_reader_puts_it(card):
    assert unoffered_target(card).construct == "activated_target_stats"


@pytest.mark.parametrize("card", [
    {"abilities": [activated(PLAIN)]},
    {"abilities": [activated({**SMALL, "mode": "each"})]},                                           # a group, no target
    {"abilities": [activated({**SMALL, "of": "card", "zone": "graveyard"})]},                        # not on the battlefield
    {"abilities": [activated(PLAIN, costs=[{"cost": "sacrifice", "selector": {**SMALL, "mode": "chosen"}}])]},
    {"abilities": [{"kind": "triggered", "effects": [{"node": "tap", "target": SMALL}]}]},
    {"spell": {"effects": [{"node": "tap", "target": SMALL}]}},
])
def test_nothing_else_is_refused(card):
    assert unoffered_target(card) is None
