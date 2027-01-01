"""`finished_card.py`: refusals asked of a whole card (rulings COMPILER-2027-01-01-costs-and-triggers section 1)."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import corpus_line as cl  # noqa: E402
from deck_report import judge_card  # noqa: E402


@pytest.fixture(scope="module")
def judged():
    ctx, pool = cl.load_context(), {c["name"]: c for c in cl.read_oracle(cl.ORACLE_FILE)}
    return lambda name: judge_card(name, pool[name], ctx["oracle"], ctx["schema"], cl.ORACLE_STAMP, False, ctx["manifest"])


def test_infernal_scarring_gives_its_creature_the_farewell(judged):
    """Refused by name up to engine 0.3.91, which missed the ability when its bearer left alone (603.10a)."""
    rec = judged("Infernal Scarring")
    assert rec["compilerVerdict"] == "supported", rec["compilerReason"]
    given = next(a["ability"] for a in rec["card"]["abilities"] if a.get("static") == "grantAbility")
    assert given["trigger"] == {"on": "dies", "source": {"self": True}}
    assert [(e["node"], e["count"]) for e in given["effects"]] == [("draw", 1)]


@pytest.mark.parametrize("name", ["Access Tunnel", "Intrepid Hero", "Kor Line-Slinger", "Mosstodon", "Tawnos's Wand",
                                  "Whalebone Glider"])
def test_an_activated_ability_may_target_by_power_again(judged, name):
    rec = judged(name)
    assert rec["compilerVerdict"] == "supported", rec["compilerReason"]
    targets = [e["target"] for a in rec["card"]["abilities"] if a["kind"] == "activated" for e in a["effects"]
               if isinstance(e.get("target"), dict)]
    assert any("stats" in t for t in targets)
