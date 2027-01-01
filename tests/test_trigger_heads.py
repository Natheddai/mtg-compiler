"""`trigger_heads.py`: combat, end step, cast and damage triggers (ruling COMPILER-2027-01-01-costs-and-triggers 3), and
protection in a keyword line with other keywords (section 4).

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
from mtg_compiler.keywords import extract_keywords  # noqa: E402
from mtg_compiler.patterns import parse_text  # noqa: E402

DSL = "0.49"
YOURS = {"controller": "you", "of": "any"}
ANY = {"of": "any"}
SELF = {"self": True}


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


def group(sub: str, **more) -> dict:
    return {"of": "permanent", "types": ["Creature"], "subtypes": [sub], **more}


@pytest.mark.parametrize("head,want", [
    ("At the beginning of combat on your turn", {"on": "beginningOfCombat", "source": YOURS}),
    ("At the beginning of the end step", {"on": "endStep", "source": ANY}),
    ("At the beginning of each end step", {"on": "endStep", "source": ANY}),
    ("At the beginning of each upkeep", {"on": "upkeep", "source": ANY}),
    ("At the beginning of each player's upkeep", {"on": "upkeep", "source": ANY}),
    ("At the beginning of your first main phase", {"on": "firstMainPhase", "source": YOURS}),
    ("Whenever you cast a spell", {"on": "castSpell", "source": {"of": "spell", "controller": "you"}}),
    ("Whenever a player casts a spell", {"on": "castSpell", "source": {"of": "spell"}}),
    ("Whenever an opponent casts a spell", {"on": "castSpell", "source": {"of": "spell", "controller": "opponent"}}),
    ("Whenever you cast a historic spell", {"on": "castSpell", "source": {"of": "spell", "controller": "you", "historic": True}}),
    ("Whenever a player casts a red spell", {"on": "castSpell", "source": {"of": "spell", "colors": ["R"]}}),
    ("Whenever this creature deals damage to an opponent",
     {"on": "dealsDamage", "source": SELF, "recipient": {"of": "player", "controller": "opponent"}}),
    ("Whenever this creature deals damage to a player", {"on": "dealsDamage", "source": SELF, "recipient": {"of": "player"}}),
    ("Whenever this creature attacks and isn't blocked", {"on": "attacksUnblocked", "source": SELF}),
    ("Whenever a Warrior creature enters", {"on": "entersBattlefield", "source": group("Warrior")}),
    ("Whenever another Human creature dies", {"on": "dies", "source": group("Human", other=True)}),
    ("Whenever another Elf creature you control enters", {"on": "entersBattlefield", "source": group("Elf", other=True, controller="you")}),
])
def test_each_trigger_with_two_effects(head, want):
    for effect, node in (("you gain 5 life.", "gainLife"), ("target creature gets +3/+1 until end of turn.", "pump")):
        got = read(f"{head}, {effect}")
        assert got is not None and len(got) == 1, head
        trigger = got[0]["trigger"]
        # The older readers write some of these with the short words the finished card spells out.
        words = {"self": SELF, "you": YOURS, "eachPlayer": ANY, "each": ANY, "any": ANY, "anyone": ANY}
        assert {**{k: v for k, v in trigger.items() if k != "scope"}, "source": trigger.get("source", words.get(trigger.get("scope")))} == want
        assert [e["node"] for e in got[0]["effects"]] == [node]


def test_the_neighbours_of_older_whole_sentences_are_read_as_printed():
    """Four texts that the readers of one whole sentence rightly leave, and that are read from their parts since this slice."""
    both, either = (read(f"At the beginning of your first main phase, add {x}.")[0] for x in ("{R}{G}", "{R} or {G}"))
    assert [(e["color"], e.get("orColors")) for e in both["effects"]] == [("R", None), ("G", None)]
    assert [(e["color"], e.get("orColors")) for e in either["effects"]] == [("R", ["G"])]
    treasure = read("Whenever you cast a historic spell, create a Treasure token.")[0]
    assert "limit" not in treasure and [e["node"] for e in treasure["effects"]] == ["createToken"]
    counter = read("Whenever an opponent casts a spell, put a +1/+1 counter on target creature.")[0]
    assert counter["effects"] == [{"node": "addCounters", "kind": "p1p1", "count": 1,
                                   "target": {"of": "permanent", "mode": "target", "types": ["Creature"]}}]


@pytest.mark.parametrize("head", [
    "At the beginning of combat on each player's turn", "At the beginning of the next end step", "At the beginning of each opponent's upkeep",
    "At the beginning of enchanted player's upkeep", "At the beginning of each other player's upkeep",
    "Whenever you cast your second spell each turn", "Whenever you cast a spell during an opponent's turn",
    "Whenever you cast a multicolored spell", "Whenever you cast a kicked spell", "Whenever you cast a spell from exile",
    "Whenever this creature deals noncombat damage to a player", "Whenever this creature deals damage to a player or planeswalker",
    "Whenever a source you control deals damage to an opponent", "Whenever a Gizmo creature enters",
    "Whenever another nontoken Elf or Berserker you control dies", "Whenever one or more Goblin creatures enter",
])
def test_what_it_refuses(head):
    assert read(f"{head}, you gain 5 life.") is None


@pytest.mark.parametrize("text", [
    "At the beginning of each player's upkeep, this creature deals 2 damage to that player.",
    "Whenever an opponent casts a spell, that player loses 2 life.",
    "Whenever this creature deals damage to a player, that player discards a card.",
    "At the beginning of combat on your turn, if the moon is full, you gain 5 life.",
    "Whenever you cast a spell, if it's historic, you gain 5 life.",
    "Whenever you cast a spell, you gain 5 life. This ability triggers only once each turn.",
])
def test_that_player_and_unknown_conditions_are_unread(text):
    assert read(text) is None


def test_an_if_clause_is_kept():
    got = read("At the beginning of combat on your turn, if you control a creature with power 4 or greater, you gain 5 life.")[0]
    assert got["trigger"]["on"] == "beginningOfCombat" and got["interveningIf"] == {
        "condition": "controls", "selector": {"of": "permanent", "types": ["Creature"], "stats": [{"stat": "power", "op": ">=", "value": 4}]}}


def test_flavor_words_before_a_trigger():
    plain = read("At the beginning of combat on your turn, you gain 5 life.")
    assert read("Combat Inspiration — At the beginning of combat on your turn, you gain 5 life.") == plain
    assert read("Boast — At the beginning of combat on your turn, you gain 5 life.") is None


# ---------------------------------------------------------------- protection in a line with other keywords
def protection(*colors: str) -> list[dict]:
    return [{"kind": "keyword", "keyword": "protection", "from": {"colors": [c]}} for c in colors]


@pytest.mark.parametrize("line,keywords,abilities", [
    ("Flying, protection from black.", ["flying"], protection("B")),
    ("Double strike, vigilance, protection from red and from green.", ["double_strike", "vigilance"], protection("R", "G")),
])
def test_protection_in_a_keyword_line(line, keywords, abilities):
    assert extract_keywords([line], DSL) == (keywords, abilities, [], [])


@pytest.mark.parametrize("line", ["Flying, protection from Goblins", "Flying, protection from everything", "Flying, protection from the chosen color",
                                  "Flying, protection from red, annihilator 2", "Flying, first strike, swampwalk"])
def test_other_protection_lines_stay_unread(line):
    assert read(line) is None


def test_protection_lines_do_not_change_at_an_older_stamp():
    assert parse_text("Flying, protection from black", "0.48")[3]


# ---------------------------------------------------------------- the text check
@pytest.mark.parametrize("name,ability,wrong", [
    ("Ball Lightning", 0, {"source": YOURS}), ("Ball Lightning", 0, {"on": "upkeep"}),
    ("Luminarch Aspirant", 0, {"source": ANY}), ("Luminarch Aspirant", 0, {"on": "endStep"}),
    ("Managorger Hydra", 0, {"source": {"of": "spell", "controller": "opponent"}}), ("Mogg Sentry", 0, {"source": {"of": "spell"}}),
    ("Jhoira, Weatherlight Captain", 0, {"source": {"of": "spell", "controller": "you"}}),
    ("Thieving Magpie", 0, {"recipient": {"of": "player"}}), ("Thieving Magpie", 0, {"combat": True}),
    ("Village Cannibals", 0, {"source": group("Human")}), ("Village Cannibals", 0, {"on": "leavesBattlefield"}),
])
def test_the_text_check_sees_a_changed_trigger(pool, judged, name, ability, wrong):
    card = judged(name)["card"]
    assert text_check.judge(card, pool[name])[0] == "match"
    other = copy.deepcopy(card)
    other["abilities"][ability]["trigger"].update(wrong)
    assert text_check.judge(other, pool[name])[0] != "match"


def test_the_text_check_sees_a_lost_protection(pool, judged):
    card = judged("Paladin en-Vec")["card"]
    assert text_check.judge(card, pool["Paladin en-Vec"])[0] == "match"
    assert text_check.judge({**card, "abilities": card["abilities"][1:]}, pool["Paladin en-Vec"])[0] != "match"
