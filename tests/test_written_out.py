"""`written_out.py`: cycling, landcycling, prowess and exalted as the ability they stand for (ruling
COMPILER-2026-12-31-auras-cycling-groups). The expected data is written from the comprehensive rules, never copied from the
compiler's output."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import corpus_line as cl  # noqa: E402
import text_check  # noqa: E402
from deck_report import judge_card  # noqa: E402
from mtg_compiler.keywords import extract_keywords  # noqa: E402
from mtg_compiler.patterns import parse_text  # noqa: E402
from mtg_compiler.written_out import asked  # noqa: E402

DSL = "0.53"
YOU = {"controller": "you", "of": "player"}
DISCARD_THIS = {"cost": "discard", "selector": {"self": True}}
PUMP = {"node": "pump", "power": 1, "toughness": 1, "duration": "untilEndOfTurn"}
PROWESS = {"kind": "triggered", "trigger": {"on": "castSpell", "source": {"of": "spell", "controller": "you", "notTypes": ["Creature"]}},
           "effects": [{**PUMP, "target": {"self": True}}]}
EXALTED = {"kind": "triggered", "trigger": {"on": "attacks", "alone": True,
                                            "source": {"of": "permanent", "controller": "you", "types": ["Creature"]}},
           "effects": [{**PUMP, "target": {"of": "permanent", "ref": "triggerObject"}}]}


def cycling(cost: str, effect: dict) -> dict:
    return {"kind": "activated", "zone": "hand", "costs": [{"cost": "mana", "amount": cost}, DISCARD_THIS], "effects": [effect]}


def draw(cost: str) -> dict:
    return cycling(cost, {"node": "draw", "count": 1, "target": YOU})


def land(cost: str, **kind) -> dict:
    return cycling(cost, {"node": "search", "filter": {"of": "card", **kind}, "reveal": True, "destination": "hand", "shuffle": "after"})


def read(text: str):
    abilities, spell, modes, residue, missing = parse_text(text, DSL)
    return None if residue or missing or spell or modes else abilities


@pytest.fixture(scope="module")
def pool():
    return {c["name"]: c for c in cl.read_oracle(cl.ORACLE_FILE)}


@pytest.fixture(scope="module")
def judged(pool):
    ctx = cl.load_context()
    return lambda name, **change: judge_card(name, {**pool[name], **change}, ctx["oracle"], ctx["schema"], cl.ORACLE_STAMP, False,
                                             ctx["manifest"])


@pytest.mark.parametrize("text,want", [
    ("Cycling {3}", [draw("{3}")]),
    ("Cycling {1}{W}", [draw("{1}{W}")]),
    ("Basic landcycling {1}{G}", [land("{1}{G}", types=["Land"], supertypes=["Basic"])]),
    ("Swampcycling {2}", [land("{2}", subtypes=["Swamp"])]),
    ("Halflingcycling {4}", [land("{4}", subtypes=["Halfling"])]),
    ("Islandcycling {2}, swampcycling {1}{B}", [land("{2}", subtypes=["Island"]), land("{1}{B}", subtypes=["Swamp"])]),
    ("Prowess", [PROWESS]),
    ("Exalted", [EXALTED]),
    ("Prowess, prowess", [PROWESS, PROWESS]),                     # 702.108b: each triggers
    ("Exalted\nExalted", [EXALTED, EXALTED]),
])
def test_a_keyword_becomes_its_ability(text, want):
    assert read(text) == want


def test_the_other_keywords_of_its_line_stay_keywords():
    keywords, abilities, rest, missing = extract_keywords(["Flying, vigilance, prowess."], DSL)
    assert (keywords, abilities, rest, missing) == (["flying", "vigilance"], [PROWESS], [], [])


@pytest.mark.parametrize("text", [
    "Cycling—Pay 2 life.", "Cycling {X}", "Cycling {W/P}", "Cycling", "Gizmocycling {2}", "Artifact landcycling {2}",
    "When you cycle this card, draw a card.", "Cycling {2}\nWhen you cycle this card, you gain 2 life.",
    "Equipped creature has prowess.", "Other creatures you control have exalted.", "Enchanted creature has prowess.",
    "{1}: This creature gains prowess until end of turn.", "Create a 1/1 white Monk creature token with prowess."])
def test_what_it_refuses(text):
    assert read(text) is None


def test_nothing_changes_at_an_older_stamp():
    assert parse_text("Cycling {2}", "0.48")[3]


@pytest.mark.parametrize("text", ["Whenever you cycle or discard a card, draw a card.", "Flying\nCreatures with exalted get +1/+1.",
                                  "Prowess\nThis creature gets +1/+0 for each card with cycling in your graveyard."])
def test_a_finished_card_that_asks_is_refused_by_name(text):
    assert asked({"name": "Test Card", "text": text}).construct == "keyword_written_out"


@pytest.mark.parametrize("text", ["Flying, prowess (Whenever you cast a noncreature spell, this creature gets +1/+1 until end of turn.)",
                                  "Cycling {2} ({2}, Discard this card: Draw a card.)", "Motorcycle and recycled words",
                                  "Whenever Prowess of the Fair enters, draw a card."])
def test_a_finished_card_that_only_has_it_is_not(text):
    assert asked({"name": "Prowess of the Fair", "text": text}) is None


def test_no_supported_card_asks(pool):
    """The reason the keywords may be written out. When this fails, the engine needs the real keyword (`DESIGN_NOTE.md`)."""
    status = (ROOT / "output" / "v06" / "card-status.tsv").read_text(encoding="utf-8").splitlines()
    names = [r.split("\t")[0] for r in status if r.split("\t")[1] == "fully-supported"]
    assert len(names) > 5000
    assert [n for n in names if "card_faces" not in pool[n] and asked({"name": n, "text": pool[n]["oracle_text"]})] == []


def test_the_text_check_reads_the_keyword_and_sees_a_wrong_one(pool, judged):
    for name in ("Pale Recluse", "Ash Barrens", "Thor Odinson", "Aven Squire", "Barkhide Mauler"):
        card = judged(name)["card"]
        assert text_check.judge(card, pool[name])[0] == "match", name
        for i in range(len(card["abilities"])):
            less = {**card, "abilities": [a for j, a in enumerate(card["abilities"]) if j != i]}
            assert text_check.judge(less, pool[name])[0] == "flag", (name, i)
    card = judged("Barkhide Mauler")["card"]
    from_play = [{k: v for k, v in a.items() if k != "zone"} for a in card["abilities"]]
    assert text_check.judge({**card, "abilities": from_play}, pool["Barkhide Mauler"])[0] == "unread"
