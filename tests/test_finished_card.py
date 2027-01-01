"""`finished_card.py`: refusals asked of a whole card (rulings COMPILER-2027-01-01-costs-and-triggers section 1)."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import corpus_line as cl  # noqa: E402
from deck_report import judge_card  # noqa: E402
from mtg_compiler.finished_card import granted_farewell  # noqa: E402

HOST = {"of": "permanent", "relation": "host"}


def grant(on: str, source=None, **more) -> dict:
    return {"kind": "static", "static": "grantAbility", "affected": HOST, "ability": {
        "kind": "triggered", "trigger": {"on": on, "source": source or {"self": True}, **more}, "effects": []}}


@pytest.fixture(scope="module")
def judged():
    ctx, pool = cl.load_context(), {c["name"]: c for c in cl.read_oracle(cl.ORACLE_FILE)}
    return lambda name: judge_card(name, pool[name], ctx["oracle"], ctx["schema"], cl.ORACLE_STAMP, False, ctx["manifest"])


def test_infernal_scarring_is_refused_by_name(judged):
    rec = judged("Infernal Scarring")
    assert rec["card"] and rec["residue"] == [] and rec["compilerVerdict"] == "unsupported"
    assert rec["compilerReason"].startswith("granted_leaves_trigger: ")


@pytest.mark.parametrize("name", ["Access Tunnel", "Intrepid Hero", "Kor Line-Slinger", "Mosstodon", "Tawnos's Wand",
                                  "Whalebone Glider"])
def test_an_activated_ability_may_target_by_power_again(judged, name):
    rec = judged(name)
    assert rec["compilerVerdict"] == "supported", rec["compilerReason"]
    targets = [e["target"] for a in rec["card"]["abilities"] if a["kind"] == "activated" for e in a["effects"]
               if isinstance(e.get("target"), dict)]
    assert any("stats" in t for t in targets)


@pytest.mark.parametrize("ability", [grant("dies"), grant("leavesBattlefield"), grant("attacks", orOn=["dies"]),
                                     {"kind": "triggered", "effects": [{"node": "grantAbility", "ability": grant("dies")["ability"]}]}])
def test_a_given_ability_about_its_own_bearer_leaving_is_refused(ability):
    assert granted_farewell({"abilities": [ability]}).construct == "granted_leaves_trigger"


@pytest.mark.parametrize("ability", [
    grant("attacks"), grant("entersBattlefield"), grant("dies", {"of": "permanent", "types": ["Creature"]}),
    grant("dies")["ability"],                                                                    # the card's own
    {"kind": "triggered", "trigger": {"on": "dies", "source": HOST}, "effects": []},             # an Aura that watches
])
def test_nothing_else_is_refused(ability):
    assert granted_farewell({"abilities": [ability]}) is None
