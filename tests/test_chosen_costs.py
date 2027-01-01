"""`chosen_costs.py`: what you sacrifice, discard or exile to activate (ruling COMPILER-2027-01-01-costs-and-triggers 2).

The expected data is written from the comprehensive rules and the printed text, never copied from the compiler's output."""

import copy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import corpus_line as cl  # noqa: E402
import text_check  # noqa: E402
from deck_report import judge_card  # noqa: E402
from mtg_compiler.patterns import parse_text  # noqa: E402

DSL = "0.49"
TAP = {"cost": "tap"}
SELF = {"self": True}


def mana(amount: str) -> dict:
    return {"cost": "mana", "amount": amount}


def sacrifice(count=None, **fields) -> dict:
    return {"cost": "sacrifice", "selector": {"of": "permanent", "controller": "you", **fields},
            **({"count": count} if count else {})}


def discard(n: int = 1) -> dict:
    return {"cost": "discard", "count": n}


def read(text: str):
    abilities, spell, modes, residue, missing = parse_text(text, DSL)
    return None if residue or missing or spell or modes else abilities


@pytest.fixture(scope="module")
def pool():
    return {cl.nfc(c["name"]): c for c in cl.read_oracle(cl.ORACLE_FILE)}


@pytest.fixture(scope="module")
def judged(pool):
    ctx = cl.load_context()
    return lambda name: judge_card(name, pool[name], ctx["oracle"], ctx["schema"], cl.ORACLE_STAMP, False, ctx["manifest"])


@pytest.mark.parametrize("cost,want", [
    ("Sacrifice a creature", [sacrifice(types=["Creature"])]),
    ("Sacrifice an artifact", [sacrifice(types=["Artifact"])]),
    ("Sacrifice a permanent", [sacrifice()]),
    ("Sacrifice an artifact creature", [sacrifice(types=["Artifact", "Creature"])]),
    ("Sacrifice a Goblin", [sacrifice(subtypes=["Goblin"])]),
    ("Sacrifice three Treasures", [sacrifice(3, subtypes=["Treasure"])]),
    ("Sacrifice two lands", [sacrifice(2, types=["Land"])]),
    ("Discard a card", [discard()]),
    ("Discard three cards", [discard(3)]),
    ("Exile this artifact", [{"cost": "exile", "selector": SELF}]),
    ("{2}{B}, {T}, Sacrifice a Swamp", [mana("{2}{B}"), TAP, sacrifice(subtypes=["Swamp"])]),
    ("Discard a card, Sacrifice this creature", [discard(), {"cost": "sacrifice", "selector": SELF}]),
    ("{T}, Pay 2 life, Discard two cards, Sacrifice a creature",
     [TAP, {"cost": "payLife", "amount": 2}, discard(2), sacrifice(types=["Creature"])]),
    ("Sacrifice a land, {3}", [sacrifice(types=["Land"]), mana("{3}")]),
])
def test_each_cost_in_its_printed_place(cost, want):
    for effect, node in (("You gain 5 life.", "gainLife"), ("Target creature gets -3/-1 until end of turn.", "pump")):
        got = read(f"{cost}: {effect}")
        assert got is not None and len(got) == 1, cost
        assert got[0]["costs"] == want and [e["node"] for e in got[0]["effects"]] == [node]


def test_an_activation_limit_stays_with_a_new_cost():
    assert read("Sacrifice a land: You gain 5 life. Activate only once each turn.")[0]["limit"] == "oncePerTurn"
    assert read("Discard a card: You gain 5 life. Activate only as a sorcery.")[0]["timing"] == "sorcery"


@pytest.mark.parametrize("cost", [
    "Sacrifice another creature", "Sacrifice two other creatures", "Sacrifice a creature or artifact", "Sacrifice a creature token",
    "Sacrifice a nontoken creature", "Sacrifice a red creature", "Sacrifice a tapped creature", "Sacrifice a creature an opponent controls",
    "Sacrifice X lands", "Sacrifice any number of lands", "Sacrifice a card", "Sacrifice a snow land", "Sacrifice a Gizmo",
    "Discard a card at random", "Discard a creature card", "Discard your hand", "Discard X cards", "Discard a card or pay 2 life",
    "Exile this card from your graveyard", "Exile a card from your graveyard", "Exile a creature you control",
    "Sacrifice a land, Sacrifice a creature", "Sacrifice a land, Sacrifice this creature",
])
def test_what_it_refuses(cost):
    assert read(f"{cost}: You gain 5 life.") is None


def test_it_is_the_source_only_when_nothing_else_is_sacrificed():
    source = read("Discard a card, Sacrifice this creature: It deals 4 damage to any target.")
    assert source is not None and source[0]["effects"][0]["amount"] == 4
    assert read("Sacrifice a Goblin: It deals 4 damage to any target.") is None
    assert read("Sacrifice a creature: You gain life equal to its toughness.") is None


@pytest.mark.parametrize("name", ["Phyrexian Altar", "Skirk Prospector", "Krark-Clan Engineers", "Carrion Feeder", "Arcane Spyglass"])
def test_what_only_the_engine_lacks_is_read_and_unsupported(judged, name):
    rec = judged(name)
    assert rec["residue"] == [] and rec["compilerVerdict"] == "unsupported"


@pytest.mark.parametrize("name,ability,cost,wrong", [
    ("Ruthless Knave", 1, 0, {"count": 2}), ("Ruthless Knave", 0, 1, {"selector": {"of": "permanent", "controller": "you"}}),
    ("Siege-Gang Commander", 1, 1, {"selector": {"of": "permanent", "controller": "you", "subtypes": ["Elf"]}}),
    ("Zombie Infestation", 0, 0, {"count": 1}), ("Skirge Familiar", 0, 0, {"count": 2}),
    ("Zuran Orb", 0, 0, {"selector": {"of": "permanent", "controller": "opponent", "types": ["Land"]}}),
    ("Nantuko Husk", 0, 0, {"selector": SELF}), ("Inquisitive Puppet", 1, 0, {"cost": "sacrifice"}),
])
def test_the_text_check_sees_a_changed_cost(pool, judged, name, ability, cost, wrong):
    card = judged(name)["card"]
    assert text_check.judge(card, pool[name])[0] == "match"
    other = copy.deepcopy(card)
    other["abilities"][ability]["costs"][cost].update(wrong)
    assert text_check.judge(other, pool[name])[0] != "match"
