"""`finished_card.py`: refusals asked of a whole card (rulings COMPILER-2027-01-01-costs-and-triggers section 1)."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import corpus_line as cl  # noqa: E402
from deck_report import judge_card  # noqa: E402
from mtg_compiler import finished_card  # noqa: E402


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


@pytest.mark.parametrize("name,named", [("Exhilarating Elocution", "the target"), ("In Oketra's Name", "the Zombies")])
def test_other_after_a_named_permanent_is_never_read_as_other_than_the_source(judged, name, named):
    """"Zombies you control get +2/+1. Other creatures you control get +1/+1" means other than the Zombies."""
    rec = judged(name)
    assert rec["residue"] or rec["compilerVerdict"] == "unsupported", named


def test_other_than_named_is_refused_by_name_and_other_than_the_source_is_read(judged):
    group = {"of": "permanent", "mode": "each", "types": ["Creature"], "controller": "you"}
    bonus = {"node": "pump", "power": 2, "toughness": 1, "duration": "untilEndOfTurn"}

    def asked(*targets):
        found = finished_card.refusal({"name": "T", "abilities": [{"kind": "triggered", "effects": [{**bonus, "target": t} for t in targets]}]})
        return found and found.construct
    others, chosen = {**group, "other": True}, {**group, "mode": "target"}
    assert asked(chosen, others) == asked({**group, "subtypes": ["Zombie"]}, others) == "other_than_named"
    assert asked(others) is asked({"self": True}, others) is asked(others, others) is asked(group, group) is None
    for name in ("Rumbleweed", "Tori D'Avenant, Fury Rider"):
        assert judged(name)["compilerVerdict"] == "supported"
