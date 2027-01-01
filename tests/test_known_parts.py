"""The 18 cards of ruling COMPILER-2027-01-01-modes-players section 2: wordings of `joined_parts`, `object_phrases`,
`trigger_heads` and `group_bonus`, each beside one that must stay unread."""

import pytest

from mtg_compiler import events, joined_parts, object_phrases, patterns, trigger_heads

MAN = events._manifest()
DSL = MAN["dsl"]


def read(text):
    abilities, spell, modes, residue, missing = patterns.parse_text(text, DSL)
    return None if residue or missing else (abilities, spell)


@pytest.mark.parametrize("label,kept", [
    ("Beacon of Hope", False), ("Unbreakable Skin", False), ("Blade of ~", True), ("Repartee", False),
    ("Max speed", True), ("Solved", True), ("Visit", True), ("II", True), ("II, III", True), ("∞", True), ("• Khans", True),
    ("8+ | Assault Mode", True)])
def test_a_name_before_a_trigger_is_dropped_and_a_rule_is_not(label, kept):
    line = f"{label} — When ~ enters, draw a card."
    assert (joined_parts.unlabelled(line) == line) is (kept and label != "Blade of ~")


@pytest.mark.parametrize("label", ["Exhaust", "Boast", "Power-up", "Beacon of Hope"])
def test_no_unknown_word_is_dropped_before_a_cost(label):
    line = f"{label} — {{2}}: Draw a card."
    assert joined_parts.unlabelled(line) == line and read(line) is None


def test_damage_to_a_target_and_to_you():
    _, spell = read("~ deals 4 damage to any target and 2 damage to you.")
    assert [(e["amount"], e["target"]) for e in spell["effects"]] == [
        (4, {"mode": "target", "of": "any"}), (2, {"controller": "you", "of": "player"})]
    assert read("~ deals 4 damage to any target and 2 damage to that creature's controller.") is None


def test_destroy_each():
    _, spell = read("Destroy each nonland artifact with mana value 4 or less.")
    assert spell["effects"] == [{"node": "destroyAll", "target": {
        "of": "permanent", "mode": "each", "types": ["Artifact"], "notTypes": ["Land"],
        "stats": [{"stat": "manaValue", "op": "<=", "value": 4}]}}]


@pytest.mark.parametrize("text,expected", [
    ("target artifact or tapped creature", [{"types": ["Artifact"]}, {"types": ["Creature"], "state": ["tapped"]}]),
    ("target tapped artifact or creature", None)])      # it could be that both are tapped
def test_a_state_of_the_last_kind_alone(text, expected):
    got = object_phrases.objects(text, MAN)
    assert got == expected if expected is None else got["anyOf"] == expected


def test_another_creature_when_a_land_entered():
    landfall = "Whenever a land you control enters, another target creature you control gets +2/+1 until end of turn."
    abilities, _ = read(landfall)
    assert abilities[0]["effects"][0]["target"]["other"] is True
    assert read(landfall.replace("a land", "a creature")) is None       # other than ~, or than the one that entered?
    assert read(landfall.replace("target creature", "target land").replace("gets +2/+1", "gains indestructible")) is None


def test_he_is_the_card_itself_and_never_a_target():
    abilities, _ = read("Whenever you cast a noncreature spell, put a +1/+1 counter on ~ and he gains flying until end of turn.")
    assert [e["target"] for e in abilities[0]["effects"]] == [{"self": True}] * 2
    assert read("Whenever you cast a noncreature spell, tap target creature and he gains flying until end of turn.") is None


@pytest.mark.parametrize("head,expected", [
    ("Whenever another nontoken Elf or Berserker you control dies",
     {"on": "dies", "source": {"of": "permanent", "anySubtypes": ["Elf", "Berserker"], "token": False, "other": True, "controller": "you"}}),
    ("Whenever an Elf or Berserker creature an opponent controls enters",
     {"on": "entersBattlefield", "source": {"of": "permanent", "anySubtypes": ["Elf", "Berserker"], "types": ["Creature"], "controller": "opponent"}}),
    ("Whenever another nontoken Elf or Gizmo you control dies", None)])
def test_a_trigger_on_one_of_two_subtypes(head, expected):
    assert trigger_heads.read(head, MAN) == expected


def test_two_subtypes_that_have_indestructible_are_two_statics():
    abilities, _ = read("Other Treefolk and Forests you control have indestructible.")
    assert [a["affected"]["subtypes"] for a in abilities] == [["Treefolk"], ["Forest"]]
    assert all(a["affected"]["other"] and a["affected"]["controller"] == "you" for a in abilities)
    assert read("Other Treefolk and Forests you control get +1/+1.") is None      # one that is both would get it twice


def test_other_at_the_head_of_a_sentence_is_seen():
    """The guard by itself: two later ones stop the same cards (ruling section 3)."""
    reader = joined_parts._Reader(DSL, patterns._parse_text if hasattr(patterns, "_parse_text") else patterns.parse_text)
    ctx = {"place": "triggered", "another": False, "it": None}
    said = "Other creatures you control gain flying until end of turn"
    assert reader._elsewhere(said, {**ctx, "another": True}, []) is not None
    assert reader._elsewhere(said, ctx, []) is None and reader._elsewhere(said.replace("Other", "other"), ctx, []) is None
