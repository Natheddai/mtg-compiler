"""Effects on every permanent a card describes (ruling COMPILER-2027-01-01-described-groups section 1). The expected data is written from the printed text and the rules."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import corpus_line as cl  # noqa: E402
from deck_report import judge_card  # noqa: E402
from mtg_compiler import events  # noqa: E402

MAN = events._manifest()
CREATURES = {"of": "permanent", "mode": "each", "types": ["Creature"]}
YOURS, THEIRS = {**CREATURES, "controller": "you"}, {**CREATURES, "controller": "opponent"}


@pytest.fixture(scope="module")
def judged():
    ctx, pool = cl.load_context(), {c["name"]: c for c in cl.read_oracle(cl.ORACLE_FILE)}
    return lambda name: judge_card(name, pool[name], ctx["oracle"], ctx["schema"], cl.ORACLE_STAMP, False, ctx["manifest"])


def groups(rec) -> list:
    """The target of each effect on a group, in printed order; `attacking: true` is the state "attacking"."""
    card = rec["card"]
    found = [e["target"] for part in (card.get("spell"), *card.get("abilities", [])) for e in (part or {}).get("effects", [])
             if isinstance(e.get("target"), dict) and e["target"].get("mode") == "each"]
    return [{**{k: v for k, v in t.items() if k != "attacking"}, **({"state": ["attacking"]} if t.get("attacking") else {})}
            for t in found]


@pytest.mark.parametrize("name,expected", [
    ("Virtue's Ruin", [{**CREATURES, "colors": ["W"]}]),
    ("Trumpet Blast", [{**CREATURES, "state": ["attacking"]}]),                                       # everyone's
    ("Steel-Plume Marshal", [{**YOURS, "state": ["attacking"], "other": True, "anyKeywords": ["flying"]}]),
    ("Sandstorm", [{**CREATURES, "state": ["attacking"]}]),                                           # "each attacking creature"
    ("Village Bell-Ringer", [YOURS]),
    ("Subjugator Angel", [THEIRS]),
    ("Thoughtweft Gambit", [THEIRS, YOURS]),
    ("Cosmotronic Wave", [THEIRS, THEIRS]),
    ("Falter", [{**CREATURES, "notKeywords": ["flying"]}]),
    ("Copperhorn Scout", [{**YOURS, "other": True}]),
    ("Thundermare", [{**CREATURES, "other": True}]),                                                  # "all other creatures"
    ("The Howling Commandos", [YOURS, {"of": "permanent", "mode": "each", "controller": "you", "subtypes": ["Soldier"]}]),
])
def test_each_group_is_the_printed_one(judged, name, expected):
    rec = judged(name)
    assert rec["compilerVerdict"] == "supported", rec["compilerReason"]
    assert groups(rec) == expected


@pytest.mark.parametrize("name", ["Dawnfeather Eagle", "Rally the Forces", "Sight of the Scalelords", "Rumbleweed",
                                  "Hajar, Loyal Bodyguard"])
def test_gets_and_gains_in_one_sentence_name_the_same_group_word_for_word(judged, name):
    rec = judged(name)
    bonus, grant = groups(rec)
    assert rec["compilerVerdict"] == "supported" and list(bonus.items()) == list(grant.items())


@pytest.mark.parametrize("name", ["Falter", "Cosmotronic Wave", "Hazardous Blast", "Pyrophobia"])
def test_cant_block_this_turn_is_written_as_a_grant_the_engine_reads_live(judged, name):
    """611.2c: creatures that arrive later are meant; `describedGroups.readLive` names the words the engine keeps so."""
    rec = judged(name)
    last = rec["card"]["spell"]["effects"][-1]
    assert rec["compilerVerdict"] == "supported"
    assert (last["node"], last["duration"]) == ("grantKeyword", "untilEndOfTurn")
    assert last["keyword"] in MAN["v06"]["describedGroups"]["readLive"]
