"""The text check (ruling COMPILER-2026-12-23-c9a section 4): independent of the compiler, and it bites."""

import ast
import copy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import pytest  # noqa: E402

import text_check  # noqa: E402

SCRY = {"name": "Test Healer", "mana_cost": "{2}{W}", "type_line": "Creature — Human Cleric", "power": "2",
        "toughness": "2", "color_identity": ["W"], "oracle_text": "Flying\nWhen this creature enters, you gain 3 life."}
CARD = {"id": "test_healer", "oracleId": "o", "name": "Test Healer", "manaCost": "{2}{W}", "types": ["Creature"],
        "subtypes": ["Human", "Cleric"], "power": 2, "toughness": 2, "colorIdentity": ["W"], "keywords": ["flying"],
        "abilities": [{"kind": "triggered", "trigger": {"on": "entersBattlefield", "source": {"self": True}},
                       "effects": [{"node": "gainLife", "amount": 3, "target": {"controller": "you", "of": "player"}}]}]}


def result(card=CARD, scry=SCRY):
    return text_check.judge(card, scry)[0]


def test_the_true_card_matches():
    assert result() == "match"


@pytest.mark.parametrize("change", [
    lambda c: c.pop("keywords"),                                                    # a dropped word
    lambda c: c["abilities"][0]["effects"][0].update(amount=2),                     # a changed number
    lambda c: c.pop("abilities"),                                                   # a missing ability
    lambda c: c["abilities"][0]["effects"][0].update(optional=True),                # an added "you may"
], ids=["dropped_word", "changed_number", "missing_ability", "added_may"])
def test_a_wrong_card_is_flagged(change):
    card = copy.deepcopy(CARD)
    change(card)
    assert result(card) == "flag"


def test_a_wording_it_has_no_words_for_is_unread_never_passed():
    card = copy.deepcopy(CARD)
    card["abilities"][0]["effects"][0]["node"] = "somethingNew"
    assert result(card) == "unread"


LIST = ["Artifact", "Enchantment", "Creature"]


@pytest.mark.parametrize("words, target, want", [
    ("artifact, enchantment, or creature with flying", {"anyOf": [
        {"of": "permanent", "types": ["Artifact"]}, {"of": "permanent", "types": ["Enchantment"]},
        {"of": "permanent", "types": ["Creature"], "anyKeywords": ["flying"]}]}, "match"),
    ("artifact, enchantment, or creature", {"anyTypes": LIST}, "match"),
    # flying, or power, asked of all three kinds; and not asked at all
    ("artifact, enchantment, or creature with flying", {"anyTypes": LIST, "anyKeywords": ["flying"]}, "flag"),
    ("artifact, enchantment, or creature without flying", {"anyTypes": LIST, "notKeywords": ["flying"]}, "flag"),
    ("artifact, enchantment, or creature with power 4 or greater", {
        "anyTypes": LIST, "stats": [{"stat": "power", "op": ">=", "value": 4}]}, "flag"),
    ("artifact, enchantment, or creature with flying", {"anyTypes": LIST}, "flag"),
    ("artifact, enchantment, or creature", {"anyOf": [
        {"of": "permanent", "types": ["Artifact"]}, {"of": "permanent", "types": ["Enchantment"]},
        {"of": "permanent", "types": ["Creature"], "anyKeywords": ["flying"]}]}, "flag"),
    ("nonblack creature", {"types": ["Creature"], "notColors": ["B"]}, "match"),
    ("nonblack creature", {"types": ["Creature"], "colors": ["B"]}, "flag"),
    ("nonblack creature", {"types": ["Creature"], "notColors": ["W"]}, "flag"),
    ("nonblack creature", {"types": ["Creature"]}, "flag"),
    ("nonartifact, nonblack creature", {"types": ["Creature"], "notTypes": ["Artifact"], "notColors": ["B"]}, "match"),
    ("nonwhite attacking creature", {"types": ["Creature"], "notColors": ["W"], "state": ["attacking"]}, "match"),
    ("red attacking creature", {"types": ["Creature"], "colors": ["R"], "state": ["attacking"]}, "match"),
    ("red attacking creature", {"types": ["Creature"], "colors": ["R"]}, "flag"),
    ("red attacking creature", {"types": ["Creature"], "colors": ["W"], "state": ["attacking"]}, "flag"),
    # a mana value is every kind's own
    ("artifact, enchantment, or creature with mana value 3 or less", {
        "anyTypes": LIST, "stats": [{"stat": "manaValue", "op": "<=", "value": 3}]}, "match"),
])
def test_a_with_after_a_list_is_the_last_kinds_own(words, target, want):
    card = {"name": "Test Swat", "types": ["Sorcery"], "manaCost": "{2}{G}", "colorIdentity": ["G"], "spell": {
        "targets": "targetPermanent",
        "effects": [{"node": "destroy", "target": {"mode": "target", "of": "permanent", **target}}]}}
    scry = {"name": "Test Swat", "type_line": "Sorcery", "mana_cost": "{2}{G}", "color_identity": ["G"],
            "layout": "normal", "oracle_text": f"Destroy target {words}."}
    assert text_check.judge(card, scry)[0] == want


def test_a_reviewed_entry_lapses_when_the_card_or_its_text_changes():
    card = copy.deepcopy(CARD)
    card.pop("keywords")
    cards, scry = {"Test Healer": card}, {"Test Healer": SCRY}
    listed = {"Test Healer": ("read", text_check.card_hash(card, SCRY))}
    assert text_check.run(cards, scry, listed)[1:] == ([], [])
    other = {"Test Healer": {**SCRY, "oracle_text": SCRY["oracle_text"] + " Draw a card."}}
    assert text_check.run(cards, other, listed)[1]
    assert text_check.run({"Test Healer": CARD}, scry, listed)[2] == ["Test Healer"]


def test_the_reviewed_list_reads():
    assert text_check.read_reviewed()


@pytest.mark.parametrize("name", sorted(p.name for p in (ROOT / "tools").glob("render_*.py")) + ["text_check.py"])
def test_it_imports_nothing_from_the_compiler(name):
    tree = ast.parse((ROOT / "tools" / name).read_text(encoding="utf-8"))
    names = [a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names] + \
        [n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
    assert not [n for n in names if n.split(".")[0] in ("mtg_compiler", "deck_report", "corpus_line")]


FOOD = {"node": "createToken", "name": "Food", "types": ["Artifact"], "subtypes": ["Food"], "target": {"controller": "you", "of": "player"},
        "abilities": [{"kind": "activated", "costs": [{"cost": "mana", "amount": "{2}"}, {"cost": "tap"},
                                                      {"cost": "sacrifice", "selector": {"self": True}}],
                       "effects": [{"node": "gainLife", "amount": 3, "target": {"controller": "you", "of": "player"}}]}]}
CLUE = {**FOOD, "name": "Clue", "subtypes": ["Clue"], "abilities": [{
    "kind": "activated", "costs": [FOOD["abilities"][0]["costs"][0], FOOD["abilities"][0]["costs"][2]],
    "effects": [{"node": "draw", "count": 1, "target": {"controller": "you", "of": "player"}}]}]}
FOUR = copy.deepcopy(FOOD)
FOUR["abilities"][0]["effects"][0]["amount"] = 4


@pytest.mark.parametrize("words, effect, want", [
    ("create a Food token", FOOD, "match"), ("create two Food tokens", {**FOOD, "count": 2}, "match"),
    ("investigate", CLUE, "match"), ("create a Clue token", CLUE, "match"),
    ("create a Food token", CLUE, "flag"), ("investigate", FOOD, "flag"), ("investigate", {**CLUE, "count": 2}, "flag"),
    ("create a Food token", FOUR, "flag"),                                              # not the Food of 111.10b
])
def test_a_food_or_clue_token_is_the_one_of_the_rules(words, effect, want):
    card = {**CARD, "abilities": [{**CARD["abilities"][0], "effects": [effect]}]}
    assert result(card, {**SCRY, "oracle_text": f"Flying\nWhen this creature enters, {words}."}) == want
